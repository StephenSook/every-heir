"""The model test's records, its summary, and the keyless check of both.

Each run is written to eval/records/<date>/runs.json, and summary.json beside it holds the
counts. `model-test --check` needs no key: it rebuilds every answer from the run's own reply
(arm A's reply text parsed again, arm B's tool calls replayed through a fresh graph), checks one
row for each scheduled case, arm and run, and each run's model, schema and facts, re-scores
every answer against eval/scoring.json and compares the result with summary.json, checks that
every record's prompt
hash equals the committed prompt file, checks that PREREG's hash table pins every registered
file (even before any record exists), and checks by git ancestry that the last change to
eval/prompts/, eval/scoring.json, eval/config.json or eval/PREREG.md came strictly before the
first record was committed. Every record names the commit and the hashes it ran under.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

from everyheir.modeltest import facts, runner, scoring, tools
from everyheir.modeltest.cases import SCORING, Case, CaseList, Target
from everyheir.rules import RuleBook

PROMPTS = "eval/prompts"
PREREG = "eval/PREREG.md"
RECORDS = "eval/records"
CONFIG = "eval/config.json"
WATCHED = (PROMPTS, SCORING, PREREG, CONFIG)
GROUPS = ("matched", "mismatched", "refused")


def prompt_text(case: Case, arm: str, book: RuleBook) -> str:
    """The exact prompt a run sends, as runner.run_once hashes it."""
    body = runner.request(case, arm, book)
    text: str = body["system"] + "\n" + body["messages"][0]["content"]
    return text


def prompt_files(root: Path, book: RuleBook, cases_root: Path | None = None) -> dict[str, str]:
    """Every file under eval/prompts: each case's prompt per arm, arm A's answer schema per
    case, and arm B's tools. The cases come from cases_root when given (a registration tree)."""
    from everyheir.modeltest.cases import case_list

    listed = case_list(cases_root or root, book)
    found: dict[str, str] = {}
    for case in [*listed.held_out, *listed.development]:
        for arm in ("A", "B"):
            found[f"{PROMPTS}/{case.family}.{arm}.txt"] = prompt_text(case, arm, book)
        schema = scoring.arm_a_schema(case, book)
        found[f"{PROMPTS}/{case.family}.A.schema.json"] = _pretty(schema)
    found[f"{PROMPTS}/arm-b-tools.json"] = _pretty(tools.TOOLS)
    return dict(sorted(found.items()))


def _pretty(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def write_prompts(root: Path, book: RuleBook) -> list[Path]:
    written = []
    for name, text in prompt_files(root, book).items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def config_document() -> dict[str, Any]:
    """eval/config.json: the runner's settings, as the code holds them."""
    return {
        "model": runner.MODEL,
        "fallback_models": [],
        "request": {
            "effort": runner.EFFORT,
            "max_tokens": runner.MAX_TOKENS,
            "thinking": "not sent: the model's default",
            "temperature": "not sent",
            "arm_a": "structured output (output_config.format json_schema)",
            "arm_b": "strict tools, tool_choice auto",
        },
        "ceilings": {
            "request_timeout_s": runner.REQUEST_TIMEOUT_S,
            "request_timeout": "the lesser of request_timeout_s and the run's time left,"
            " recomputed before each attempt",
            "reservation": "each attempt reserves one token per byte of its request as sent,"
            " plus overhead_tokens, at the cache-write price, plus max_tokens at the output"
            " price; a failed attempt keeps its reservation, since its charge is unknown",
            "overhead_tokens": runner.OVERHEAD_TOKENS,
            "retries": runner.RETRIES,
            "retry_on": "request timeouts and 5xx replies only",
            "max_tool_turns": runner.MAX_TOOL_TURNS,
            "run_seconds": runner.RUN_SECONDS,
            "run_usd": runner.RUN_USD,
            "default_max_usd": runner.DEFAULT_USD,
            "hard_cap_usd": runner.HARD_CAP_USD,
        },
        "price_usd_per_million_tokens": runner.PRICE,
        "runs": {"pilot": runner.RUNS_PILOT, "full": runner.RUNS_FULL},
    }


def config_problems(root: Path) -> list[str]:
    return _config_problems(root, config_document())


def _config_problems(root: Path, document: dict[str, Any]) -> list[str]:
    path = root / CONFIG
    if not path.is_file() or json.loads(path.read_text(encoding="utf-8")) != document:
        return [f"{CONFIG} is not the runner's settings"]
    return []


def _on_disk(root: Path) -> list[Path]:
    folder = root / PROMPTS
    return sorted(folder.iterdir()) if folder.is_dir() else []


def prompt_problems(root: Path, book: RuleBook, cases_root: Path | None = None) -> list[str]:
    """Each prompt file that is missing, differs from what the code sends now, or is not one
    the code sends at all. Empty means the committed prompts are the ones a run sends."""
    return _prompt_problems(root, prompt_files(root, book, cases_root))


def _prompt_problems(root: Path, expected: dict[str, str]) -> list[str]:
    found = [
        f"{name} is not the prompt the code sends"
        for name, text in expected.items()
        if not (root / name).is_file() or (root / name).read_text(encoding="utf-8") != text
    ]
    for path in _on_disk(root):
        name = path.relative_to(root).as_posix()
        if name not in expected:
            found.append(f"{name} is not a prompt the code sends")
    return found


def _git(root: Path, *args: str) -> tuple[int, str]:
    run = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=60)
    return run.returncode, run.stdout.strip()


def order_problems(root: Path) -> list[str]:
    """Empty when no record is committed yet, or when the last change to the prompts, the
    scoring file and the pre-registration is an ancestor of the first commit adding a record."""
    _, added = _git(root, "log", "--diff-filter=A", "--format=%H", "--reverse", "--", RECORDS)
    first = added.splitlines()[0] if added else ""
    if not first:
        return []
    _, last = _git(root, "log", "-1", "--format=%H", "--", *WATCHED)
    if not last:
        return [f"records were committed in {first[:7]} with no {PREREG} before them"]
    if _git(root, "cat-file", "-e", f"{first}:{PREREG}")[0] != 0:
        return [f"{PREREG} was not committed before the first record ({first[:7]})"]
    if last == first or _git(root, "merge-base", "--is-ancestor", last, first)[0] != 0:
        return [
            f"the last change to {', '.join(WATCHED)} ({last[:7]}) was not committed strictly"
            f" before the first record ({first[:7]})"
        ]
    return []


TABLE_ROW = re.compile(r"^\| (eval/\S+) \| ([0-9a-f]{64}) \|$")


def _table(lines: list[str]) -> dict[str, str]:
    found = (TABLE_ROW.match(line) for line in lines)
    return {m.group(1): m.group(2) for m in found if m}


def table_problems(root: Path) -> list[str]:
    """Empty when PREREG's hash table names every registered file, and nothing else, with the
    SHA-256 each file has now."""
    path = root / PREREG
    if not path.is_file():
        return [f"{PREREG} is missing: pre-register before any keyed run"]
    pinned = _table(path.read_text(encoding="utf-8").splitlines())
    if not pinned:
        return [f"{PREREG} has no hash table"]
    actual = _table(prereg_hash_rows(root))
    found = []
    for name in sorted(set(pinned) | set(actual)):
        if name not in actual:
            found.append(f"{PREREG} pins {name}, which is not a registered file now")
        elif name not in pinned:
            found.append(f"{PREREG} does not pin {name}")
        elif pinned[name] != actual[name]:
            found.append(f"{name} has changed since {PREREG} pinned it")
    return found


def registered_commit(root: Path) -> str:
    """The last commit that changed a registered file or PREREG ("" if none did)."""
    return _git(root, "log", "-1", "--format=%H", "--", *WATCHED)[1]


def history_problems(root: Path) -> list[str]:
    """Empty when git holds the full history. In a shallow clone the registration commit can be
    the graft root and the commits that changed a record set can be cut off."""
    rc, shallow = _git(root, "rev-parse", "--is-shallow-repository")
    if rc != 0 or shallow not in ("true", "false"):
        return ["--check could not ask git whether this clone has its full history"]
    if shallow == "true":
        return [
            "--check needs the full git history, and this clone is shallow: run"
            " git fetch --unshallow"
        ]
    return []


def registration(root: Path) -> tuple[list[str], str, dict[str, str]]:
    """(problems, commit, hashes) for a keyed run: the hash table must pin every registered
    file, and the commit that registered them must be pushed. The tree is clean when this is
    called, so the files are the ones that commit holds."""
    problems = table_problems(root)
    commit = registered_commit(root)
    if not commit:
        problems.append(f"{PREREG} is not committed: pre-register before any keyed run")
    elif not _git(root, "branch", "-r", "--contains", commit)[1]:
        problems.append(
            f"the registration commit {commit[:12]} is not pushed: push it before any keyed run"
        )
    hashes = (
        _table((root / PREREG).read_text(encoding="utf-8").splitlines())
        if (root / PREREG).is_file()
        else {}
    )
    return problems, commit, hashes


def registered_record_problems(
    name: str, runs: list[dict[str, Any]], doc: dict[str, Any], commit: str, hashes: dict[str, str]
) -> list[str]:
    """A record must name the registration commit and hashes in force, in its summary and in
    every run."""
    found = []
    registered = doc.get("registered") or {}
    if registered.get("commit") != commit:
        found.append(f"{name}: ran under {str(registered.get('commit'))[:12]}, not {commit[:12]}")
    if registered.get("hashes") != hashes:
        found.append(f"{name}: ran under other registered hashes than {PREREG} pins")
    if any(r.get("registered_commit") != registered.get("commit") for r in runs):
        found.append(f"{name}: a run names another registration commit than its summary")
    return found


class Leaked(Exception):
    """A record about to be written holds an API key."""


def save(out: Path, texts: dict[str, str]) -> None:
    """Write each file into out, after scanning every one of them for the API key in the
    environment and for anything shaped like a key. A hit writes nothing."""
    key = os.environ.get("ANTHROPIC_API_KEY") or ""
    for name, text in texts.items():
        if (key and key in text) or runner.KEY_SHAPE.search(text):
            raise Leaked(f"{name} would hold an API key: nothing was written")
    out.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (out / name).write_text(text, encoding="utf-8")


def rebuilt(r: dict[str, Any], case: Case, book: RuleBook) -> tuple[dict[str, Any], list[str]]:
    """What a run's own reply gives, and any tool call that replays otherwise. Arm A: the reply
    text parsed again (a safety refusal answers nothing). Arm B: the logged tool calls entered
    into a fresh graph, then its answers, its fact differences and its recovered count."""
    if r["arm"] == "A":
        if r["stop_reasons"] and r["stop_reasons"][-1] == "refusal":
            nothing = [scoring.NO_ANSWER] * len(case.targets)
            return {"answers": runner.answer_rows(case, nothing)}, []
        output = runner.parse_reply(r.get("reply_text") or "")
        found = scoring.read_arm_a(case, output)
        stated = scoring.stated_shares(case, output)
        again = {"answers": runner.answer_rows(case, found, stated), "output": output}
        return again, []
    session = tools.Session(book)
    odd = []
    try:
        for n, entry in enumerate(r.get("output") or [], start=1):
            reply = session.call(entry["tool"], entry["input"])
            if json.loads(json.dumps(reply)) != entry["reply"]:
                odd.append(f"tool call {n} replied otherwise when replayed")
        again = {
            "answers": runner.answer_rows(
                case, [session.answer(t) for t in facts.presented_targets(case)]
            ),
            "fact_differences": session.differences(facts.presented(case)),
            "recovered": session.recovered,
        }
        return again, odd
    finally:
        session.close()


def _spec(case: Case, arm: str, book: RuleBook) -> str:
    body = runner.request(case, arm, book)
    return runner.sha256_json(body["output_config"].get("format") if arm == "A" else body["tools"])


def run_problems(r: dict[str, Any], case: Case, book: RuleBook, spec: str) -> list[str]:
    """How one recorded run differs from what its own reply, model, schema and facts give."""
    found = []
    if r.get("model") != runner.MODEL:
        found.append(f"ran on {r.get('model')!r}, not {runner.MODEL}")
    if r.get("spec_sha256") != spec:
        found.append("ran with another output schema or tool list")
    if r.get("facts_sha256") != facts.sha256(facts.shared_text(case, book)):
        found.append("was given other facts")
    if r["status"] != "scored":
        if r.get("answers") or r.get("scored"):
            found.append("has answers but no scored reply")
        return found
    try:
        again, odd = rebuilt(r, case, book)
    except Exception as error:
        return [*found, f"its reply can't be rebuilt ({type(error).__name__})"]
    found += odd
    if r.get("answers") != again["answers"]:
        found.append("its answers are not the ones its reply gives")
    if "output" in again and r.get("output") != again["output"]:
        found.append("its output is not its reply text parsed")
    if "fact_differences" in again and r.get("fact_differences") != again["fact_differences"]:
        found.append("its fact differences are not the ones its tool calls give")
    if "recovered" in again and r.get("recovered") != again["recovered"]:
        found.append("its recovered count is not the one its tool calls give")
    return found


def schedule_problems(name: str, runs: list[dict[str, Any]], doc: dict[str, Any],
                      listed: CaseList) -> list[str]:  # fmt: skip
    """One row, made or not made, for each case, arm and run the summary says was scheduled."""
    per, arms = doc.get("runs_per_case"), doc.get("arms")
    if not isinstance(per, int) or per < 1 or not arms or not set(arms) <= {"A", "B"}:
        return [f"{name}: summary.json does not say which arms ran how many times"]
    found_cases = (*listed.held_out, *listed.development)
    expected = {(c.family, a, n) for c in found_cases for a in arms for n in range(1, per + 1)}
    seen = Counter((r["family"], r["arm"], r["run"]) for r in runs)
    seen.update(tuple(job) for job in doc.get("not_made") or [])
    found = []
    for key in sorted(expected | set(seen)):
        label = f"{name}: {key[0]} arm {key[1]} run {key[2]}"
        if key not in expected:
            found.append(f"{label} was not scheduled")
        elif seen[key] != 1:
            found.append(f"{label} has {seen[key] or 'no'} row{'s' if seen[key] != 1 else ''}")
    return found


# The two run commands eval/PREREG.md registers, each written out in backticks.
RUN_COMMAND = re.compile(
    r"`uv run --extra model-test everyheir model-test --runs (\d+) --max-usd (\d+(?:\.\d+)?)`"
)


def registered_commands(root: Path) -> tuple[tuple[int, float], ...]:
    """(runs per case, dollar cap) of each run command eval/PREREG.md registers, in order."""
    path = root / PREREG
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    return tuple(dict.fromkeys((int(n), float(usd)) for n, usd in RUN_COMMAND.findall(text)))


def _command(per: object, usd: object) -> str:
    cap = f"{usd:g}" if isinstance(usd, float | int) else str(usd)
    return f"--runs {per} --max-usd {cap}"


def command_problems(
    docs: dict[str, dict[str, Any]], commands: tuple[tuple[int, float], ...]
) -> list[str]:
    """Each record set must have run both arms under one of the registered run commands, and
    no command may have two record sets."""
    found: list[str] = []
    used: set[tuple[int, float]] = set()
    for name, doc in docs.items():
        arms = doc.get("arms")
        if arms != ["A", "B"]:
            found.append(f"{name}: ran arms {arms}, not ['A', 'B']")
            continue
        per, usd = doc.get("runs_per_case"), doc.get("max_usd")
        ran = _command(per, usd)
        matched = next((c for c in commands if (per, usd) == c), None)
        if matched is None:
            found.append(
                f"{name}: ran {ran}, which is not one of the run commands {PREREG} registers"
            )
        elif matched in used:
            found.append(f"{name}: a second record set for {ran}")
        else:
            used.add(matched)
    return found


# Everything a run reads besides the registered files, found by tracing a run
# (tests/trace/run_reads.py): the package, the Cypher, the ontology, the rules and the sources
# their quotes are checked against, the family files, the sealed held-out record, and the
# lockfiles uv installs the packages from.
RUN_INPUTS = (
    "src",
    "cypher",
    "ontology",
    "rules",
    "sources",
    "families",
    "results/held-out-sealed.json",
    "pyproject.toml",
    "uv.lock",
)
# The files every record set holds.
RECORD_FILES = ("runs.json", "summary.json")


class RecordsGitError(RuntimeError):
    """Git could not list the record sets."""


def _git_paths(root: Path, *args: str) -> list[str] | None:
    """The paths a git listing prints, read NUL-separated and unquoted. None if git fails."""
    command, *rest = args
    run = subprocess.run(
        ["git", "-c", "core.quotepath=false", command, "-z", *rest], cwd=root,
        capture_output=True, text=True, timeout=60,
    )  # fmt: skip
    return [p for p in run.stdout.split("\0") if p] if run.returncode == 0 else None


def _in_repo(root: Path, path: Path | str) -> str | None:
    """A path relative to the repository, or None when it lies outside it."""
    try:
        return (root / path).resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def _head_files(root: Path, under: Path | str) -> list[str] | None:
    """The files HEAD holds under a path, relative to the repository: [] when there is no commit
    yet or the path lies outside the repository. None if git fails."""
    inside = _in_repo(root, under)
    if inside is None or _git(root, "rev-parse", "--verify", "-q", "HEAD")[0] != 0:
        return []
    return _git_paths(root, "ls-tree", "-r", "--name-only", "HEAD", "--", inside)


def record_folders(root: Path) -> list[Path]:
    """Every record set: each folder under eval/records that HEAD holds a file in, and each one in
    the working tree with a runs.json. A folder whose runs.json was deleted is still listed."""
    tracked = _head_files(root, RECORDS)
    if tracked is None:
        raise RecordsGitError(f"could not list {RECORDS} in the last commit")
    base = f"{_in_repo(root, RECORDS)}/"
    inner = (p.removeprefix(base) for p in tracked if p.startswith(base))
    names = {p.split("/", 1)[0] for p in inner if "/" in p}
    names |= {p.name for p in (root / RECORDS).glob("*") if (p / "runs.json").is_file()}
    return [root / RECORDS / name for name in sorted(names)]


def _carried(root: Path, sha: str, folder: Path) -> bool | None:
    """True when a merge leaves the record folder exactly as one of its parents had it: the
    merge only carries that parent's records, and that parent's own commits are walked. None if
    git fails."""
    rc, line = _git(root, "rev-list", "--parents", "-n", "1", sha)
    if rc:
        return None
    for parent in line.split()[1:]:
        same = _git(root, "diff", "--quiet", parent, sha, "--", str(folder))[0]
        if same not in (0, 1):
            return None
        if same == 0:
            return True
    return False


def _record_commits(root: Path, folder: Path) -> list[str] | None:
    """Every commit that changed a file in a record folder, oldest first, on every branch git
    merged in (`--full-history`, so no side branch is dropped), following each committed file
    back through renames. A merge that only carries one parent's records is left out. None if
    git fails."""
    rc, out = _git(root, "log", "--full-history", "--format=%H", "--", str(folder))
    tracked = _git_paths(root, "ls-files", "--", str(folder))
    if rc or tracked is None:
        return None
    found = set(out.splitlines())
    for path in tracked:
        rc, followed = _git(root, "log", "--follow", "--full-history", "--format=%H", "--", path)
        if rc:
            return None
        found.update(followed.splitlines())
    rc, merges = _git(root, "rev-list", "--merges", "HEAD")
    if rc:
        return None
    for sha in found & set(merges.splitlines()):
        carried = _carried(root, sha, folder)
        if carried is None:
            return None
        if carried:
            found.discard(sha)
    rc, order = _git(root, "rev-list", "--reverse", "--topo-order", "HEAD")
    if rc:
        return None
    return [sha for sha in order.splitlines() if sha in found]


def _uncommitted(root: Path, folder: Path) -> list[str] | None:
    """Files in a record folder that differ from HEAD: edited, staged, deleted or untracked.
    None if git fails."""
    changed = _git_paths(root, "diff", "--name-only", "HEAD", "--", str(folder))
    untracked = _git_paths(root, "ls-files", "--others", "--exclude-standard", "--", str(folder))
    if changed is None or untracked is None:
        return None
    prefix = f"{_in_repo(root, folder)}/"
    return sorted(p.removeprefix(prefix) for p in {*changed, *untracked})


def input_problems(root: Path, commit: str) -> list[str]:
    """Every commit that added, rewrote, deleted, re-added or moved a file in a record set's
    folder must have the registration commit's run inputs, and the folder must match HEAD.

    This binds the inputs git holds at those commits, not what ran in memory. A run made on code
    that was edited and reverted before the commit, or never committed, leaves nothing in git."""
    found: list[str] = []
    for folder in record_folders(root):
        name = f"{RECORDS}/{folder.name}"
        commits = _record_commits(root, folder)
        if commits is None:
            found.append(f"{name}: could not read the commits that changed it from git")
            continue
        if not commits:
            found.append(f"{name}: no commit records it yet, so its run inputs can't be compared")
            continue
        for sha in commits:
            rc, changed = _git(root, "diff", "--name-only", commit, sha, "--", *RUN_INPUTS)
            if rc != 0:
                found.append(
                    f"{name}: could not compare its run inputs with the registration commit"
                    f" {commit[:12]}"
                )
                break
            if changed:
                tops = sorted({line.split("/", 1)[0] for line in changed.splitlines()})
                found.append(
                    f"{name}: its run inputs at {sha[:12]}, a commit that changed its files,"
                    f" differ from the registration commit's ({', '.join(tops)})"
                )
        dirty = _uncommitted(root, folder)
        if dirty is None:
            found.append(f"{name}: could not compare its files with the last commit")
        elif dirty:
            found.append(
                f"{name}: its files differ from the last commit ({', '.join(dirty)}), so what"
                " --check reads isn't what git recorded"
            )
        held, inside = _head_files(root, folder), _in_repo(root, folder)
        if held is None:
            found.append(f"{name}: could not list its files in the last commit")
        elif inside is not None:
            found += [
                f"{name}: the last commit holds no {file}"
                for file in RECORD_FILES
                if f"{inside}/{file}" not in held
            ]
    return found


def run_json(record: runner.Run) -> dict[str, Any]:
    found = asdict(record)
    found["usd"] = round(found["usd"], 6)
    return found


def _fraction(text: str | None) -> Fraction | None:
    return None if text is None else Fraction(text)


def _score_answer(
    run: dict[str, Any], answer: dict[str, Any], targets: dict[str, Any]
) -> scoring.Scored:
    return scoring.score(
        targets[answer["target"]],
        _fraction(answer["share"]),
        tuple(answer["codes"]),
        not run.get("fact_differences"),
        tuple(Fraction(s) for s in answer.get("stated") or []),
    )


def outcomes(runs: list[dict[str, Any]], listed: CaseList) -> dict[str, dict[str, Counter[str]]]:
    """Count each outcome by block and arm with this checkout's scorer."""
    out: dict[str, dict[str, Counter[str]]] = {}
    for block, found in (("held_out", listed.held_out), ("development", listed.development)):
        targets = {t.id: t for case in found for t in case.targets}
        families = {case.family for case in found}
        arms: dict[str, Counter[str]] = {}
        for r in runs:
            if r["family"] in families and r["status"] == "scored":
                for answer in r["answers"]:
                    arms.setdefault(r["arm"], Counter())[
                        _score_answer(r, answer, targets).outcome
                    ] += 1
        out[block] = arms
    return out


def _block(
    runs: list[dict[str, Any]], found: tuple[Case, ...], not_made: list[Any]
) -> dict[str, Any]:
    """Per arm: the three counts in each run, re-scored from the recorded answers."""
    targets = {t.id: t for case in found for t in case.targets}
    families = {case.family for case in found}
    mine = [r for r in runs if r["family"] in families]
    unmade = [tuple(job) for job in not_made if job[0] in families]
    block: dict[str, Any] = {}
    for arm in sorted({r["arm"] for r in mine} | {job[1] for job in unmade}):
        rows = [r for r in mine if r["arm"] == arm]
        per_run, right = [], Counter[str]()
        grouped = any(t.court_check for t in targets.values())
        for number in sorted({r["run"] for r in rows}):
            scored: list[scoring.Scored] = []
            groups = {g: {"targets": 0, "right": 0} for g in GROUPS} if grouped else {}
            errors = []
            for r in (r for r in rows if r["run"] == number):
                if r["status"] != "scored":
                    errors.append(r["family"])
                    continue
                for answer in r["answers"]:
                    result = _score_answer(r, answer, targets)
                    scored.append(result)
                    right[result.target] += result.right
                    group = targets[answer["target"]].court_check
                    if group:
                        groups[group]["targets"] += 1
                        groups[group]["right"] += result.right
            counts = asdict(scoring.count(scored))
            per_run.append(
                {"run": number, **counts, "by_court_check": groups, "infra_errors": errors}
            )
        seconds = [r["seconds"] for r in rows if r["status"] == "scored"]
        made = Counter(r["family"] for r in rows if r["status"] == "scored")
        failed = Counter(r["family"] for r in rows if r["status"] != "scored")
        unstarted = Counter(job[0] for job in unmade if job[1] == arm)
        block[arm] = {
            "per_run": per_run,
            "headline": [_headline(row) for row in per_run],
            "right_in_runs": {t: right[t] for t in targets},
            "scored_runs_of": {t: made[target.family] for t, target in targets.items()},
            "infra_errors_of": {t: failed[target.family] for t, target in targets.items()},
            "not_started_of": {t: unstarted[target.family] for t, target in targets.items()},
            "not_started": sum(unstarted.values()),
            "runs": len(rows),
            "infra_errors": sum(r["status"] != "scored" for r in rows),
            "safety_refusals": sum(s == "refusal" for r in rows for s in r["stop_reasons"]),
            "recovered": sum(r["recovered"] for r in rows),
            "seconds_p50": statistics.median(seconds) if seconds else None,
            "seconds_max": max(seconds) if seconds else None,
            "usd": round(sum(r["usd"] for r in rows), 6),
            "tokens": {
                k: sum(r["tokens"][k] for r in rows)
                for k in ("input", "output", "cache_write", "cache_read")
            },
        }
    return block


def table_lines(row: dict[str, Any]) -> list[str]:
    """One run's right answers by the court check's result, the three groups apart, then the
    total."""
    groups = row["by_court_check"]
    lines = [
        f"court check {g}: {v['right']} of {v['targets']} right" if v["targets"] else
        f"court check {g}: none"
        for g, v in groups.items()
    ]  # fmt: skip
    right = sum(v["right"] for v in groups.values())
    total = sum(v["targets"] for v in groups.values())
    return [*lines, f"total: {right} of {total} right"]


def _share(value: Fraction | None) -> str:
    return "-" if value is None else f"{value.numerator}/{value.denominator}"


def target_lines(found: tuple[Case, ...], block: dict[str, Any]) -> list[str]:
    """One line per target: the court's figure, the equal split and the graph (all keyless),
    then each arm's right answers over its scored runs, with its infrastructure failures and
    runs not started counted beside them."""
    lines = []
    for target in (t for case in found for t in case.targets):
        graph = (
            _share(target.graph)
            if target.graph is not None
            else f"refused ({', '.join(target.graph_codes)})"
        )
        parts = [
            f"{target.id} ({target.label}): court {_share(target.court)}",
            f"equal split {_share(target.equal_split)}",
            f"graph {graph}",
        ]
        for arm, found_arm in block.items():
            right = found_arm["right_in_runs"][target.id]
            scored = found_arm["scored_runs_of"][target.id]
            failed = found_arm["infra_errors_of"][target.id]
            unstarted = found_arm["not_started_of"][target.id]
            parts.append(
                f"arm {arm} right in {right} of {scored} scored runs ({failed} infrastructure"
                f" failure{'' if failed == 1 else 's'}, {unstarted} not started)"
            )
        lines.append("; ".join(parts))
    return lines


def _headline(row: dict[str, Any]) -> str:
    return (
        f"{row['matched']} of {row['decided']} court figures the facts decide: matched;"
        f" {row['refused_accepted']} of {row['undecided']} the recorded facts don't decide:"
        f" refused with an accepted reason; {row['other']} other. Stated the court's figure"
        f" where the recorded facts don't decide: {row['court_figure_stated']}. Facts not"
        f" entered as recorded: {row['entry_errors']}."
    )


def recompute(
    runs: list[dict[str, Any]], listed: CaseList, not_made: list[Any] | tuple[Any, ...] = ()
) -> dict[str, Any]:
    jobs = list(not_made)
    return {
        "held_out": _block(runs, listed.held_out, jobs),
        "development": _block(runs, listed.development, jobs),
    }


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prereg_hash_rows(root: Path) -> list[str]:
    """The hash table eval/PREREG.md pins: eval/scoring.json, eval/config.json, then every file
    under eval/prompts, one Markdown row each with its SHA-256."""
    names = [SCORING, CONFIG, *(f"{PROMPTS}/{path.name}" for path in _on_disk(root))]
    return [f"| {name} | {sha256_file(root / name)} |" for name in names]


def summary(runs: list[runner.Run], listed: CaseList, batch: runner.Batch) -> dict[str, Any]:
    return {
        "model": runner.MODEL,
        "max_usd": batch.max_usd,
        "spent_usd": batch.spent,
        "not_made": [list(job) for job in batch.not_made],
        "runs_per_case": batch.runs_per_case,
        "arms": list(batch.arms),
        **recompute([run_json(r) for r in runs], listed, batch.not_made),
        "left_out": [{"family": f, "reason": r} for f, r in listed.left_out],
        "note": (
            "Held-out and development counts are never added together. A run that hit a"
            " ceiling is an infrastructure error and is not scored."
        ),
    }


def write(
    root: Path,
    label: str,
    batch: runner.Batch,
    listed: CaseList,
    registered: tuple[str, dict[str, str]],
) -> Path:
    out = root / RECORDS / label
    commit, hashes = registered
    runs = [run_json(r) | {"registered_commit": commit} for r in batch.runs]
    doc = summary(batch.runs, listed, batch)
    doc["registered"] = {"commit": commit, "hashes": hashes}
    scoring_file = root / SCORING
    if scoring_file.is_file():
        doc["scoring_sha256"] = sha256_file(scoring_file)
    if (root / CONFIG).is_file():
        doc["config_sha256"] = sha256_file(root / CONFIG)
    save(out, {"runs.json": _pretty(runs), "summary.json": _pretty(doc)})
    return out


def check(
    root: Path, listed: CaseList, book: RuleBook, cases_root: Path | None = None
) -> tuple[list[str], list[str]]:
    """(problems, lines): re-score every record and compare with its summary, compare every
    prompt hash with the committed prompt files, and check the commit order. No key. The
    replays, the prompts and the re-scores come from this checkout's code."""
    from everyheir.modeltest import recheck

    def here(loaded: dict[str, dict[str, Any]]) -> tuple[CaseList, dict[str, Any]]:
        module = sys.modules[__name__]
        return listed, recheck.values(module, cases_root or root, listed, book, loaded)

    return _check(root, here)


Produce = Callable[[dict[str, dict[str, Any]]], tuple[CaseList, dict[str, Any]]]


def _check(root: Path, produce: Produce) -> tuple[list[str], list[str]]:
    """The check, with the case list, the prompts, the settings, each run's problems and each
    record set's re-score taken from produce (recheck.values on some code's modules). The
    git checks and the comparisons here are this checkout's."""
    history = history_problems(root)
    if history:
        return history, []
    try:
        folders: list[Path] | None = record_folders(root)
        failed = ""
    except RecordsGitError as error:
        folders, failed = None, str(error)
    loaded: dict[str, dict[str, Any]] = {}
    docs: dict[str, dict[str, Any]] = {}
    for folder in folders or []:
        name = f"{RECORDS}/{folder.name}"
        if all((folder / f).is_file() for f in RECORD_FILES):
            runs = json.loads((folder / "runs.json").read_text(encoding="utf-8"))
            docs[name] = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
            loaded[name] = {"runs": runs, "not_made": docs[name].get("not_made") or []}
    listed, code = produce(loaded)
    problems = (
        order_problems(root)
        + _prompt_problems(root, code["prompts"])
        + _config_problems(root, code["config"])
    )
    problems += table_problems(root)
    lines: list[str] = []
    if folders is None:
        return [*problems, failed], lines
    commit = registered_commit(root)
    pinned = (
        _table((root / PREREG).read_text(encoding="utf-8").splitlines())
        if (root / PREREG).is_file()
        else {}
    )
    committed = {
        name: hashlib.sha256(text.encode("utf-8")).hexdigest()
        for name, text in code["prompts"].items()
    }
    if not folders:
        lines.append("No model-test run is recorded yet.")
    listed_families = {case.family for case in (*listed.held_out, *listed.development)}
    for folder in folders:
        name = f"{RECORDS}/{folder.name}"
        if name not in loaded:
            absent = [f for f in RECORD_FILES if not (folder / f).is_file()]
            problems.append(f"{name}: has no {' or '.join(absent)} to check")
            continue
        runs, doc = loaded[name]["runs"], docs[name]
        problems += registered_record_problems(name, runs, doc, commit, pinned)
        problems += schedule_problems(name, runs, doc, listed)
        for r, found in zip(runs, code["runs"][name], strict=True):
            label = f"{name}: {r['family']} arm {r['arm']} run {r['run']}"
            if found is not None:
                problems += [f"{label}: {p}" for p in found]
            elif r["family"] in listed_families:
                problems.append(f"{label}: the registration commit's code skipped this run")
            expected = committed.get(f"{PROMPTS}/{r['family']}.{r['arm']}.txt")
            if r["prompt_sha256"] != expected:
                problems.append(f"{name}: {r['family']} arm {r['arm']} run {r['run']} used"
                                " a prompt that is not committed")  # fmt: skip
        if doc.get("scoring_sha256") != sha256_file(root / SCORING):
            problems.append(f"{name}: scored against another {SCORING}")
        if doc.get("config_sha256") != sha256_file(root / CONFIG):
            problems.append(f"{name}: run with another {CONFIG}")
        again = code["rescored"][name]
        blocks = (("held_out", listed.held_out), ("development", listed.development))
        # Every arm that ran in a block needs its re-scored totals, or the compare below has
        # nothing to compare for that block.
        short = [
            block
            for block, found_cases in blocks
            if (arms := {r["arm"] for r in runs if r["family"] in {c.family for c in found_cases}})
            and not (isinstance(again.get(block), dict) and set(again[block]) == arms)
        ]
        if short:
            problems.append(
                f"{name}: the re-score has no totals for every arm in {', '.join(short)}"
            )
            continue
        if {k: doc.get(k) for k in again} != again:
            problems.append(f"{name}: summary.json does not match its re-scored records")
        lines.append(f"{name} ({doc.get('model')}, {len(runs)} runs):")
        for block, found_cases in (
            ("held_out", listed.held_out),
            ("development", listed.development),
        ):
            for arm, found_arm in again[block].items():
                for row, text in zip(found_arm["per_run"], found_arm["headline"], strict=True):
                    lines.append(f"  {block} arm {arm} run {row['run']}: {text}")
            lines += [f"    {line}" for line in target_lines(found_cases, again[block])]
    problems += command_problems(docs, registered_commands(root))
    if folders:
        problems += input_problems(root, commit)
    return problems, lines


class RegistrationTreeError(RuntimeError):
    """The registration commit's tree could not be read."""


@contextmanager
def registered_tree(root: Path, commit: str) -> Iterator[Path]:
    """The whole tree of the registration commit, unpacked into a temporary folder."""
    try:
        run = subprocess.run(
            ["git", "archive", "--format=tar", commit], cwd=root, capture_output=True, timeout=120
        )
    except subprocess.TimeoutExpired as error:
        raise RegistrationTreeError(
            f"reading the registration commit {commit[:12]} timed out"
        ) from error
    if run.returncode != 0 or not run.stdout:
        raise RegistrationTreeError(
            f"could not read the registration commit {commit[:12]}: "
            + run.stderr.decode("utf-8", "replace").strip()
        )
    with tempfile.TemporaryDirectory(prefix="every-heir-registered-") as folder:
        with tarfile.open(fileobj=io.BytesIO(run.stdout)) as archive:
            archive.extractall(folder, filter="data")
        yield Path(folder)


# Run in a fresh interpreter with the registration tree's own src first on the path, so the case
# list, the prompts, the settings, the replays and the re-scores all come from the code, Cypher,
# ontology, rules and families the runs were registered under, not this checkout's. It reads the
# record sets from stdin, runs this checkout's recheck.values (argv[2]) on the tree's modules,
# and prints the result as JSON, the case list with its fractions and dates tagged.
_REGISTERED_SCRIPT = """
import dataclasses, datetime, fractions, importlib.util, json, sys
from pathlib import Path
tree = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(tree / "src"))
import everyheir
if not Path(everyheir.__file__).resolve().is_relative_to(tree):
    raise SystemExit(f"imported everyheir from {everyheir.__file__}, not the registration tree")
from everyheir.modeltest import records
from everyheir.modeltest.cases import case_list
from everyheir.rules import load_rules
spec = importlib.util.spec_from_file_location("every_heir_recheck", sys.argv[2])
recheck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recheck)
def plain(value):
    if dataclasses.is_dataclass(value):
        return {f.name: plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, fractions.Fraction):
        return {"fraction": [value.numerator, value.denominator]}
    if isinstance(value, datetime.date):
        return {"date": value.isoformat()}
    if isinstance(value, (tuple, list)):
        return [plain(item) for item in value]
    return value
loaded = json.load(sys.stdin)
book = load_rules(tree)
listed = case_list(tree, book)
code = recheck.values(records, tree, listed, book, loaded)
print(json.dumps({"listed": plain(listed), **code}))
"""
RECHECK = Path(__file__).with_name("recheck.py")


def _unplain(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {"fraction"}:
            return Fraction(*value["fraction"])
        if set(value) == {"date"}:
            return date.fromisoformat(value["date"])
        return {key: _unplain(item) for key, item in value.items()}
    if isinstance(value, list):
        return tuple(_unplain(item) for item in value)
    return value


def _registered_list(raw: Any) -> CaseList:
    def case(found: dict[str, Any]) -> Case:
        return Case(**{**found, "targets": tuple(Target(**t) for t in found["targets"])})

    doc = _unplain(raw)
    try:
        return CaseList(
            tuple(case(c) for c in doc["held_out"]),
            tuple(case(c) for c in doc["development"]),
            doc["left_out"],
        )
    except (KeyError, TypeError) as error:
        raise RegistrationTreeError(
            f"this code can't read the registration commit's case list: {error}"
        ) from error


def registered_values(
    tree: Path, loaded: dict[str, dict[str, Any]] | None = None
) -> tuple[CaseList, dict[str, Any]]:
    """The case list and recheck.values, computed by the registration commit's own code in a
    fresh interpreter. Anything that stops it, or an answer of the wrong shape, is an error."""
    loaded = loaded or {}
    try:
        run = subprocess.run(
            [sys.executable, "-I", "-c", _REGISTERED_SCRIPT, str(tree), str(RECHECK)],
            input=json.dumps(loaded), cwd=tree, capture_output=True, text=True, timeout=1800,
        )  # fmt: skip
    except subprocess.TimeoutExpired as error:
        raise RegistrationTreeError("the registration commit's code timed out") from error
    if run.returncode != 0:
        tail = (run.stderr.strip().splitlines() or ["no output"])[-1]
        raise RegistrationTreeError(f"the registration commit's code could not run: {tail}")
    try:
        doc = json.loads(run.stdout.strip().splitlines()[-1])
        if not isinstance(doc, dict):
            raise RegistrationTreeError("the registration commit's code did not return an object")
        code = {key: doc[key] for key in ("prompts", "config", "runs", "rescored")}
    except (IndexError, KeyError, json.JSONDecodeError) as error:
        raise RegistrationTreeError(
            f"the registration commit's code gave no answer this code can read: {error!r}"
        ) from error
    runs = code["runs"]
    if not isinstance(runs, dict) or not all(isinstance(rows, list) for rows in runs.values()):
        raise RegistrationTreeError("the registration commit's code gave invalid run lists")
    for name, rows in runs.items():
        for verdict in rows:
            if verdict is not None and not (
                isinstance(verdict, list) and all(isinstance(p, str) for p in verdict)
            ):
                raise RegistrationTreeError(
                    f"the registration commit's code gave an invalid run verdict in {name}"
                )
    rescored = code["rescored"]
    if not isinstance(rescored, dict) or not all(isinstance(t, dict) for t in rescored.values()):
        raise RegistrationTreeError("the registration commit's code gave invalid re-scored totals")
    for name, data in loaded.items():
        if len(code["runs"].get(name) or []) != len(data["runs"]) or name not in code["rescored"]:
            raise RegistrationTreeError(
                f"the registration commit's code did not check every run in {name}"
            )
    return _registered_list(doc.get("listed")), code


def registered_case_list(tree: Path) -> CaseList:
    """The case list the registration commit's own code builds from its own files."""
    return registered_values(tree)[0]


def check_at_registration(root: Path) -> tuple[list[str], list[str]]:
    """`check`, run against the registration commit's tree: the case list, the prompts, the
    settings, each run's replay and each record set's re-score come from that tree's own code,
    Cypher, rules, family files and sealed record (registered_values). A rule era encoded later,
    a reworded refusal or a removed Cypher file then can't fail the registered runs. The git
    checks and the comparisons are this checkout's. Code that can't run is a problem."""
    from everyheir.modeltest.cases import case_list
    from everyheir.rules import load_rules

    history = history_problems(root)
    if history:
        return history, []
    commit = registered_commit(root)
    if not commit:
        book = load_rules(root)
        return check(root, case_list(root, book), book)
    try:
        with registered_tree(root, commit) as tree:
            return _check(root, lambda loaded: registered_values(tree, loaded))
    except RegistrationTreeError as error:
        return [str(error)], []


def write_registered(root: Path, book: RuleBook) -> None:
    """Write eval/prompts/ and eval/config.json from the code (python -m
    everyheir.modeltest.records). eval/scoring.json is written by everyheir.modeltest.cases."""
    write_prompts(root, book)
    (root / CONFIG).write_text(_pretty(config_document()), encoding="utf-8")


if __name__ == "__main__":
    from everyheir.rules import REPO_ROOT, load_rules

    write_registered(REPO_ROOT, load_rules())
