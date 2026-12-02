"""The model test's records, its summary, and the keyless check of both.

Each run is written to eval/records/<date>/runs.json, and summary.json beside it holds the
counts. `model-test --check` needs no key: it re-scores every recorded answer against
eval/scoring.json and compares the result with summary.json, checks that every record's prompt
hash equals the committed prompt file, and checks by git ancestry that the last change to
eval/prompts/, eval/scoring.json or eval/PREREG.md came before the first record was committed.
"""

from __future__ import annotations

import hashlib
import json
import statistics
import subprocess
from collections import Counter
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path
from typing import Any

from everyheir.modeltest import runner, scoring, tools
from everyheir.modeltest.cases import SCORING, Case, CaseList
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


def prompt_files(root: Path, book: RuleBook) -> dict[str, str]:
    """Every file under eval/prompts: each case's prompt per arm, arm A's answer schema per
    case, and arm B's tools."""
    from everyheir.modeltest.cases import case_list

    listed = case_list(root, book)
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
    path = root / CONFIG
    if not path.is_file() or json.loads(path.read_text(encoding="utf-8")) != config_document():
        return [f"{CONFIG} is not the runner's settings"]
    return []


def _on_disk(root: Path) -> list[Path]:
    folder = root / PROMPTS
    return sorted(folder.iterdir()) if folder.is_dir() else []


def prompt_problems(root: Path, book: RuleBook) -> list[str]:
    """Each prompt file that is missing, differs from what the code sends now, or is not one
    the code sends at all. Empty means the committed prompts are the ones a run sends."""
    expected = prompt_files(root, book)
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
    if _git(root, "merge-base", "--is-ancestor", last, first)[0] != 0:
        return [
            f"the last change to {', '.join(WATCHED)} ({last[:7]}) was not committed before"
            f" the first record ({first[:7]})"
        ]
    return []


def run_json(record: runner.Run) -> dict[str, Any]:
    found = asdict(record)
    found["usd"] = round(found["usd"], 6)
    return found


def _fraction(text: str | None) -> Fraction | None:
    return None if text is None else Fraction(text)


def _block(runs: list[dict[str, Any]], found: tuple[Case, ...]) -> dict[str, Any]:
    """Per arm: the three counts in each run, re-scored from the recorded answers."""
    targets = {t.id: t for case in found for t in case.targets}
    families = {case.family for case in found}
    mine = [r for r in runs if r["family"] in families]
    block: dict[str, Any] = {}
    for arm in sorted({r["arm"] for r in mine}):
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
                    result = scoring.score(
                        targets[answer["target"]],
                        _fraction(answer["share"]),
                        tuple(answer["codes"]),
                        not r.get("fact_differences"),
                    )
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
        made = Counter(r["family"] for r in rows)
        block[arm] = {
            "per_run": per_run,
            "headline": [_headline(row) for row in per_run],
            "right_in_runs": {t: right[t] for t in targets},
            "runs_of": {t: made[target.family] for t, target in targets.items()},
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
    then each arm's right answers as "right in r of R runs"."""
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
            right, runs = found_arm["right_in_runs"][target.id], found_arm["runs_of"][target.id]
            parts.append(f"arm {arm} right in {right} of {runs} runs")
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


def recompute(runs: list[dict[str, Any]], listed: CaseList) -> dict[str, Any]:
    return {
        "held_out": _block(runs, listed.held_out),
        "development": _block(runs, listed.development),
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
        **recompute([run_json(r) for r in runs], listed),
        "left_out": [{"family": f, "reason": r} for f, r in listed.left_out],
        "note": (
            "Held-out and development counts are never added together. A run that hit a"
            " ceiling is an infrastructure error and is not scored."
        ),
    }


def write(root: Path, label: str, batch: runner.Batch, listed: CaseList) -> Path:
    out = root / RECORDS / label
    out.mkdir(parents=True, exist_ok=True)
    runs = [run_json(r) for r in batch.runs]
    doc = summary(batch.runs, listed, batch)
    scoring_file = root / SCORING
    if scoring_file.is_file():
        doc["scoring_sha256"] = sha256_file(scoring_file)
    if (root / CONFIG).is_file():
        doc["config_sha256"] = sha256_file(root / CONFIG)
    (out / "runs.json").write_text(_pretty(runs), encoding="utf-8")
    (out / "summary.json").write_text(_pretty(doc), encoding="utf-8")
    return out


def check(root: Path, listed: CaseList, book: RuleBook) -> tuple[list[str], list[str]]:
    """(problems, lines): re-score every record and compare with its summary, compare every
    prompt hash with the committed prompt files, and check the commit order. No key."""
    problems = order_problems(root) + prompt_problems(root, book) + config_problems(root)
    lines: list[str] = []
    committed = {
        name: hashlib.sha256(text.encode("utf-8")).hexdigest()
        for name, text in prompt_files(root, book).items()
    }
    folders = sorted(p for p in (root / RECORDS).glob("*") if (p / "runs.json").is_file())
    if not folders:
        lines.append("No model-test run is recorded yet.")
    for folder in folders:
        runs = json.loads((folder / "runs.json").read_text(encoding="utf-8"))
        doc = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        name = folder.relative_to(root).as_posix()
        for r in runs:
            expected = committed.get(f"{PROMPTS}/{r['family']}.{r['arm']}.txt")
            if r["prompt_sha256"] != expected:
                problems.append(f"{name}: {r['family']} arm {r['arm']} run {r['run']} used"
                                " a prompt that is not committed")  # fmt: skip
        if doc.get("scoring_sha256") != sha256_file(root / SCORING):
            problems.append(f"{name}: scored against another {SCORING}")
        if doc.get("config_sha256") != sha256_file(root / CONFIG):
            problems.append(f"{name}: run with another {CONFIG}")
        again = recompute(runs, listed)
        if {k: doc.get(k) for k in again} != again:
            problems.append(f"{name}: summary.json does not match its re-scored records")
        lines.append(f"{name} ({doc.get('model')}, {len(runs)} runs):")
        for block, found_cases in (
            ("held_out", listed.held_out),
            ("development", listed.development),
        ):
            for arm, found in again[block].items():
                for row, text in zip(found["per_run"], found["headline"], strict=True):
                    lines.append(f"  {block} arm {arm} run {row['run']}: {text}")
            lines += [f"    {line}" for line in target_lines(found_cases, again[block])]
    return problems, lines


def write_registered(root: Path, book: RuleBook) -> None:
    """Write eval/prompts/ and eval/config.json from the code (python -m
    everyheir.modeltest.records). eval/scoring.json is written by everyheir.modeltest.cases."""
    write_prompts(root, book)
    (root / CONFIG).write_text(_pretty(config_document()), encoding="utf-8")


if __name__ == "__main__":
    from everyheir.rules import REPO_ROOT, load_rules

    write_registered(REPO_ROOT, load_rules())
