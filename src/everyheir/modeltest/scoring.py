"""How each answer is scored, the same way for both arms.

An answer to one target is a share, or one or more refusal codes, or nothing. Against a target
the recorded facts decide (truth is a share), it is right only when the share is that exact
fraction. Against a target they do not decide (truth is "cannot determine"), it is right only
when it refuses with at least one accepted code. Everything else is wrong. When a share is
stated where the facts do not decide, it is scored wrong, and whether it equals the court's
figure is recorded beside it, so a lucky guess is visible and never counted as a match. The
shares stated are read from arm A's numeric fields on their own, so a reply that gives a share
and a refusal code together is still wrong, and its share is still counted if it is the
court's.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from everyheir.modeltest import facts
from everyheir.modeltest.cases import Case, Target
from everyheir.rules import RuleBook

Answer = tuple[Fraction | None, tuple[str, ...]]
NO_ANSWER: Answer = (None, ())


@dataclass(frozen=True)
class Scored:
    target: str
    # True when the recorded facts decide the target (truth is a share).
    decided: bool
    outcome: str
    right: bool
    # Set only when a share was stated where the facts do not decide: does it equal the court's?
    court_figure: bool | None = None


@dataclass(frozen=True)
class Counts:
    decided: int
    matched: int
    undecided: int
    refused_accepted: int
    other: int
    court_figure_stated: int
    # Arm B runs whose entered facts differ from the registered ones: every target is wrong.
    entry_errors: int = 0


def score(
    target: Target,
    share: Fraction | None,
    codes: tuple[str, ...],
    facts_ok: bool = True,
    stated: tuple[Fraction, ...] = (),
) -> Scored:
    """facts_ok is False for an arm B run whose entered facts differ from the registered ones:
    its graph answered other facts, so no target earns credit. stated holds every share the
    answer's numeric fields give, valid answer or not."""
    if not facts_ok:
        return Scored(target.id, target.truth_share is not None, "facts_not_as_recorded", False)
    if target.truth_share is not None:
        if share is not None:
            right = share == target.truth_share
            return Scored(target.id, True, "matched" if right else "wrong_share", right)
        if codes:
            return Scored(target.id, True, "refused_where_decided", False)
        return Scored(target.id, True, "no_answer", False)
    given = {*stated, *([share] if share is not None else [])}
    court = (target.court in given) if given else None
    if share is not None:
        return Scored(target.id, False, "stated_where_undecided", False, court)
    if codes:
        right = bool(set(codes) & set(target.accepted_codes))
        return Scored(target.id, False, "refused_accepted" if right else "wrong_code", right)
    return Scored(target.id, False, "no_answer", False, court)


def count(scored: list[Scored]) -> Counts:
    """The three counts over a set of answers: matched of the targets the facts decide, refused
    with an accepted code of the ones they do not, and the rest. Beside them, how many shares
    stated where the facts do not decide equal the court's figure (recorded, never scored)."""
    matched = sum(s.outcome == "matched" for s in scored)
    accepted = sum(s.outcome == "refused_accepted" for s in scored)
    decided = sum(s.decided for s in scored)
    return Counts(
        decided=decided,
        matched=matched,
        undecided=len(scored) - decided,
        refused_accepted=accepted,
        other=len(scored) - matched - accepted,
        court_figure_stated=sum(s.court_figure is True for s in scored),
        entry_errors=sum(s.outcome == "facts_not_as_recorded" for s in scored),
    )


def arm_a_schema(case: Case, book: RuleBook) -> dict[str, Any]:
    """The structured output arm A must answer in: one entry per question, either a fraction
    or a refusal code."""
    ids = [facts.question_id(n) for n in range(1, len(case.targets) + 1)]
    codes: list[str | None] = [code for code, _ in facts.refusal_codes(book)]
    item = {
        "type": "object",
        "properties": {
            "target_id": {"type": "string", "enum": ids},
            "num": {"type": ["integer", "null"]},
            "den": {"type": ["integer", "null"]},
            "refusal_code": {"anyOf": [{"type": "string", "enum": codes}, {"type": "null"}]},
        },
        "required": ["target_id", "num", "den", "refusal_code"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {"answers": {"type": "array", "items": item}},
        "required": ["answers"],
        "additionalProperties": False,
    }


def _stated(entry: Any) -> Fraction | None:
    num, den = entry.get("num"), entry.get("den")
    if type(num) is int and type(den) is int and den > 0 and num >= 0:
        return Fraction(num, den)
    return None


def stated_shares(case: Case, reply: Any) -> list[tuple[Fraction, ...]]:
    """Per target, in order: every share arm A's numeric fields state for it, read apart from
    whether the answer is valid."""
    entries = reply.get("answers") if isinstance(reply, dict) else None
    entries = entries if isinstance(entries, list) else []
    found = []
    for n in range(1, len(case.targets) + 1):
        mine = [
            e for e in entries if isinstance(e, dict) and e.get("target_id") == facts.question_id(n)
        ]
        found.append(tuple(dict.fromkeys(s for s in map(_stated, mine) if s is not None)))
    return found


def _one(entry: dict[str, Any]) -> Answer:
    num, den, code = entry.get("num"), entry.get("den"), entry.get("refusal_code")
    if type(num) is int and type(den) is int and code is None and den > 0 and num >= 0:
        return Fraction(num, den), ()
    if num is None and den is None and isinstance(code, str) and code:
        return None, (code,)
    return NO_ANSWER


def read_arm_a(case: Case, reply: Any) -> list[Answer]:
    """Arm A's answer to each target, in target order. An answer that is malformed, given
    twice or missing counts as no answer."""
    entries = reply.get("answers") if isinstance(reply, dict) else None
    entries = entries if isinstance(entries, list) else []
    by_id: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("target_id"), str):
            by_id.setdefault(entry["target_id"], []).append(entry)
    found = []
    for n in range(1, len(case.targets) + 1):
        given = by_id.get(facts.question_id(n), [])
        found.append(_one(given[0]) if len(given) == 1 else NO_ANSWER)
    return found
