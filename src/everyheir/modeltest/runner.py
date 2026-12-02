"""One run of one arm on one family, with its ceilings, and a batch of runs under a dollar cap.

The client is passed in, so the offline tests use a fake and only `client.py` imports the SDK.
Every request names the pinned model and no fallback, sets effort "high", sends no temperature
and leaves thinking at its default. A run that hits a ceiling (the request timeout, the retries,
the turn cap, the wall clock, the per-run cost, a reply from another model, max_tokens) is an
infrastructure error: it is recorded and never scored as a wrong answer.

Every attempt reserves the most its whole request could cost before it is sent, and the
reservation is checked against the run's ceiling and the command's cap. A failed attempt keeps
its reservation, since its charge is unknown. Each attempt gets the time the run has left, and a
reply that lands after the wall clock, costs more than its reservation or fills the context
window is an infrastructure error.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from everyheir.modeltest import facts, scoring, tools
from everyheir.modeltest.cases import Case
from everyheir.rules import RuleBook

MODEL = "claude-opus-5-5"
EFFORT = "high"
MAX_TOKENS = 16_000
REQUEST_TIMEOUT_S = 300.0
RETRIES = 2
MAX_TOOL_TURNS = 40
RUN_SECONDS = 15 * 60
RUN_USD = 1.50
# Per command: the default --max-usd, and the most it may be set to.
DEFAULT_USD = 25.0
HARD_CAP_USD = 75.0
# Runs per case and arm: the pilot (Dec 5) and the full run (Dec 6).
RUNS_PILOT = 1
RUNS_FULL = 5
# USD per million tokens for claude-opus-5-5 (claude-api skill table, cached 2026-11-03):
# input, output, cache write (1.25 x input), cache read.
PRICE = {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20}


class Ceiling(Exception):
    """A run hit a ceiling: an infrastructure error, never a wrong answer."""


class OverBudget(Exception):
    """The next call could pass the command's --max-usd."""


def usd(usage: dict[str, int]) -> float:
    return (
        usage.get("input", 0) * PRICE["input"]
        + usage.get("output", 0) * PRICE["output"]
        + usage.get("cache_write", 0) * PRICE["cache_write"]
        + usage.get("cache_read", 0) * PRICE["cache_read"]
    ) / 1_000_000


# Tokens the API adds to a request beyond its own bytes (the tool-use system prompt, message
# framing), counted generously.
OVERHEAD_TOKENS = 4_000


def _plain(value: Any) -> Any:
    return value.model_dump(mode="json") if hasattr(value, "model_dump") else str(value)


def request_bound(body: dict[str, Any]) -> float:
    """The most one request can cost: one token per byte of the whole request as sent (a token
    is never shorter than a byte), plus the overhead, all of it written to the cache, and every
    output token allowed."""
    size = len(json.dumps(body, default=_plain).encode("utf-8"))
    return (
        (size + OVERHEAD_TOKENS) * PRICE["cache_write"] + MAX_TOKENS * PRICE["output"]
    ) / 1_000_000


class Budget:
    """The command's dollar cap, shared by every run. An attempt reserves its bound first and
    is not made if the bound could pass the cap. `unknown` holds the reservations of attempts
    whose charge is unknown: they count against the cap as if spent."""

    def __init__(self, max_usd: float) -> None:
        self.max_usd = max_usd
        self.spent = 0.0
        self.reserved = 0.0
        self.unknown = 0.0
        self.lock = threading.Lock()

    def reserve(self, bound: float) -> None:
        with self.lock:
            if self.spent + self.unknown + self.reserved + bound > self.max_usd:
                raise OverBudget(f"the next call could pass --max-usd {self.max_usd:.2f}")
            self.reserved += bound

    def settle(self, bound: float, cost: float) -> None:
        with self.lock:
            self.reserved -= bound
            self.spent += cost

    def keep(self, bound: float) -> None:
        """An attempt failed and its charge is unknown: its reservation stays counted."""
        with self.lock:
            self.reserved -= bound
            self.unknown += bound


def request(case: Case, arm: str, book: RuleBook, model: str = MODEL) -> dict[str, Any]:
    """The first request of a run. Later arm B requests add turns to `messages` only."""
    prompt = facts.arm_a_prompt(case, book) if arm == "A" else facts.arm_b_prompt(case, book)
    body: dict[str, Any] = {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": prompt.system,
        "messages": [{"role": "user", "content": prompt.user}],
        "output_config": {"effort": EFFORT},
    }
    if arm == "A":
        body["output_config"]["format"] = {
            "type": "json_schema",
            "schema": scoring.arm_a_schema(case, book),
        }
    else:
        body["tools"] = tools.TOOLS
        body["tool_choice"] = {"type": "auto"}
        body["cache_control"] = {"type": "ephemeral"}
    return body


# The shape of an Anthropic key, so one never reaches a record even when it isn't ours.
KEY_SHAPE = re.compile(r"sk-ant-[A-Za-z0-9_-]{8,}")


def redact(text: str) -> str:
    """The text with the API key in the environment, and anything shaped like a key, removed."""
    key = os.environ.get("ANTHROPIC_API_KEY") or ""
    if key:
        text = text.replace(key, "[redacted]")
    return KEY_SHAPE.sub("[redacted]", text)


def describe(error: Exception) -> str:
    """An error's class and, for a reply from the API, its status and the API's own message,
    redacted and cut to 300 characters. A bare class name can't say why every call was
    refused."""
    text = type(error).__name__
    status = getattr(error, "status_code", None)
    if isinstance(status, int):
        text += f" {status}: {redact(str(getattr(error, 'message', '') or ''))[:300]}"
    return text


def sha256_json(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _get(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def _usage(response: Any) -> dict[str, int]:
    found = _get(response, "usage")
    return {
        "input": _get(found, "input_tokens", 0) or 0,
        "output": _get(found, "output_tokens", 0) or 0,
        "cache_write": _get(found, "cache_creation_input_tokens", 0) or 0,
        "cache_read": _get(found, "cache_read_input_tokens", 0) or 0,
    }


def _dump(block: Any) -> Any:
    if hasattr(block, "model_dump"):
        return block.model_dump(mode="json")
    return block


@dataclass
class Run:
    arm: str
    family: str
    set: str
    run: int
    model: str
    prompt_sha256: str
    facts_sha256: str
    spec_sha256: str
    status: str = "scored"
    error: str | None = None
    stop_reasons: list[str] = field(default_factory=list)
    tokens: dict[str, int] = field(
        default_factory=lambda: {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0}
    )
    usd: float = 0.0
    # The reservations of attempts that failed with their charge unknown.
    usd_unknown: float = 0.0
    seconds: float = 0.0
    tool_turns: int = 0
    recovered: int = 0
    # Arm B: how the entered facts differ from the registered ones. Empty means as recorded.
    fact_differences: list[str] = field(default_factory=list)
    answers: list[dict[str, Any]] = field(default_factory=list)
    scored: list[dict[str, Any]] = field(default_factory=list)
    output: Any = None
    # Arm A: the reply's text exactly as it came, which --check parses again.
    reply_text: str | None = None


@dataclass
class Caller:
    """Makes one API call with retries, ceilings and budget accounting."""

    client: Any
    budget: Budget
    record: Run
    retryable: Callable[[Exception], bool]
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    started: float = 0.0
    attempts: int = 0

    def _left(self) -> float:
        left = RUN_SECONDS - (self.clock() - self.started)
        if left <= 0:
            raise Ceiling(f"the run passed its {RUN_SECONDS // 60}-minute wall clock")
        return left

    def _attempt(self, body: dict[str, Any], bound: float) -> Any:
        """One send under its own reservation and the time the run has left."""
        left = self._left()
        if self.record.usd + self.record.usd_unknown + bound > RUN_USD:
            raise Ceiling(f"the next call could pass the run's ${RUN_USD:.2f} ceiling")
        self.budget.reserve(bound)
        self.attempts += 1
        try:
            response = self.client.messages.create(**body, timeout=min(REQUEST_TIMEOUT_S, left))
        except BaseException:
            self.budget.keep(bound)
            self.record.usd_unknown += bound
            raise
        used = _usage(response)
        cost = usd(used)
        self.budget.settle(bound, cost)
        for key, value in used.items():
            self.record.tokens[key] += value
        self.record.usd += cost
        if cost > bound:
            raise Ceiling(f"a reply cost ${cost:.4f}, more than the ${bound:.4f} reserved for it")
        return response

    def __call__(self, body: dict[str, Any]) -> Any:
        bound = request_bound(body)
        for attempt in range(RETRIES + 1):
            try:
                response = self._attempt(body, bound)
                break
            except (Ceiling, OverBudget):
                raise
            except Exception as error:
                if not self.retryable(error) or attempt == RETRIES:
                    raise Ceiling(f"the API call failed: {describe(error)}") from error
                self.sleep(random.uniform(1.0, 2.0) * 2**attempt)
        self._left()
        stop = _get(response, "stop_reason")
        self.record.stop_reasons.append(stop)
        if _get(response, "model") != body["model"]:
            raise Ceiling(f"the reply came from {_get(response, 'model')!r}, not the pinned model")
        if stop == "max_tokens":
            raise Ceiling(f"a reply reached max_tokens ({MAX_TOKENS})")
        if stop == "model_context_window_exceeded":
            raise Ceiling("the request filled the model's context window")
        return response


def _text(response: Any) -> str:
    return "".join(
        _get(b, "text", "") for b in _get(response, "content", []) if _get(b, "type") == "text"
    )


def parse_reply(text: str) -> Any:
    """Arm A's reply as JSON, or the text itself when it isn't JSON."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _fraction(value: Fraction | None) -> str | None:
    return None if value is None else f"{value.numerator}/{value.denominator}"


def answer_rows(
    case: Case, found: list[scoring.Answer], stated: list[tuple[Fraction, ...]] | None = None
) -> list[dict[str, Any]]:
    """Each target's recorded answer: the share, the codes, and every share stated."""
    shares = stated or [() for _ in case.targets]
    return [
        {
            "target": t.id,
            "share": _fraction(share),
            "codes": list(codes),
            "stated": [_fraction(s) for s in (more or ((share,) if share is not None else ()))],
        }
        for t, (share, codes), more in zip(case.targets, found, shares, strict=True)
    ]


def _score(
    record: Run,
    case: Case,
    found: list[scoring.Answer],
    stated: list[tuple[Fraction, ...]] | None = None,
) -> None:
    rows = answer_rows(case, found, stated)
    for target, (share, codes), row in zip(case.targets, found, rows, strict=True):
        given = tuple(Fraction(s) for s in row["stated"])
        result = scoring.score(target, share, codes, not record.fact_differences, given)
        difference = None
        if share is not None and target.truth_share is not None:
            difference = _fraction(share - target.truth_share)
        record.answers.append(row)
        record.scored.append(
            {
                "target": target.id,
                "outcome": result.outcome,
                "right": result.right,
                "court_figure": result.court_figure,
                "difference": difference,
            }
        )


def _failed(record: Run, error: str) -> None:
    """An infrastructure error: kept with its spend and log, never scored."""
    record.status = "infra_error"
    record.error = error
    record.answers, record.scored = [], []


def run_once(
    case: Case,
    arm: str,
    number: int,
    book: RuleBook,
    client: Any,
    budget: Budget,
    retryable: Callable[[Exception], bool],
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    model: str = MODEL,
) -> Run:
    body = request(case, arm, book, model)
    prompt = body["system"] + "\n" + body["messages"][0]["content"]
    spec = body["output_config"].get("format") if arm == "A" else body["tools"]
    record = Run(
        arm=arm,
        family=case.family,
        set=case.set,
        run=number,
        model=model,
        prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        facts_sha256=facts.sha256(facts.shared_text(case, book)),
        spec_sha256=sha256_json(spec),
    )
    call = Caller(client, budget, record, retryable, clock, sleep, started=clock())
    session = tools.Session(book) if arm == "B" else None
    try:
        if arm == "A":
            response = call(body)
            record.reply_text = _text(response)
            if _get(response, "stop_reason") == "refusal":
                record.output = None
                _score(record, case, [scoring.NO_ANSWER] * len(case.targets))
            else:
                record.output = parse_reply(record.reply_text)
                found = scoring.read_arm_a(case, record.output)
                _score(record, case, found, scoring.stated_shares(case, record.output))
        else:
            assert session is not None
            messages = body["messages"]
            while True:
                response = call(body)
                content = _get(response, "content", [])
                messages.append({"role": "assistant", "content": content})
                uses = [b for b in content if _get(b, "type") == "tool_use"]
                if _get(response, "stop_reason") != "tool_use" or not uses:
                    break
                if record.tool_turns >= MAX_TOOL_TURNS:
                    raise Ceiling(f"the run passed {MAX_TOOL_TURNS} tool turns")
                record.tool_turns += 1
                results = []
                for use in uses:
                    reply = session.call(_get(use, "name"), _get(use, "input") or {})
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": _get(use, "id"),
                            "content": json.dumps(reply),
                            "is_error": "refused" in reply,
                        }
                    )
                messages.append({"role": "user", "content": results})
            record.fact_differences = session.differences(facts.presented(case))
            _score(record, case, [session.answer(t) for t in facts.presented_targets(case)])
    except Ceiling as ceiling:
        _failed(record, str(ceiling))
    except OverBudget as over:
        if call.attempts == 0:
            raise
        _failed(record, f"stopped: {over}")
    except Exception as error:
        _failed(record, f"unexpected {redact(f'{type(error).__name__}: {error}')[:300]}")
    finally:
        if session is not None:
            # Arm B's tool log and recovered count are kept, whatever ended the run.
            record.recovered = session.recovered
            record.output = session.log
            session.close()
        record.seconds = round(clock() - call.started, 3)
    return record


@dataclass
class Batch:
    runs: list[Run]
    not_made: list[tuple[str, str, int]]
    spent: float
    max_usd: float
    # What was scheduled: every case, in these arms, this many times.
    runs_per_case: int = 1
    arms: tuple[str, ...] = ("A", "B")


def run_batch(
    found: list[Case],
    runs: int,
    book: RuleBook,
    client: Any,
    max_usd: float,
    retryable: Callable[[Exception], bool],
    concurrency: int = 1,
    arms: tuple[str, ...] = ("A", "B"),
    model: str = MODEL,
) -> Batch:
    """Every case x arm x run, stopping before any call that could pass max_usd. A run stopped
    before its first call is listed as not made. A run stopped later is kept, with what it
    spent and logged, as an infrastructure error."""
    budget = Budget(max_usd)
    jobs = [(case, arm, n) for n in range(1, runs + 1) for case in found for arm in arms]
    made: list[Run] = []
    not_made: list[tuple[str, str, int]] = []
    lock = threading.Lock()

    def one(job: tuple[Case, str, int]) -> None:
        case, arm, n = job
        try:
            record = run_once(case, arm, n, book, client, budget, retryable, model=model)
        except OverBudget:
            with lock:
                not_made.append((case.family, arm, n))
            return
        with lock:
            made.append(record)

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        list(pool.map(one, jobs))
    order = {(c.family, a, n): i for i, (c, a, n) in enumerate(jobs)}
    made.sort(key=lambda r: order[(r.family, r.arm, r.run)])
    not_made.sort(key=lambda j: order[j])
    return Batch(made, not_made, round(budget.spent, 6), max_usd, runs, arms)
