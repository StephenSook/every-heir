"""`everyheir model-test`: the with-graph and without-graph model test (plan 6.3).

    everyheir model-test --check              re-score the records, no key needed
    everyheir model-test --smoke              one run per arm on role-named test fixtures
    everyheir model-test --runs 5 --max-usd 75

A keyed run needs ANTHROPIC_API_KEY (from the shell, or from .env, which is read for that key
and ANTHROPIC_MODEL only), the pinned model, a clean tree and a dollar cap of at most $75. A
held-out run also needs eval/PREREG.md committed and the committed prompts and scoring file to
be the ones the code sends.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import time
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from everyheir.modeltest import cases, client, records, runner, smoke
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

ENV_KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL")
HARD_CAP_USD = runner.HARD_CAP_USD
DEFAULT_USD = runner.DEFAULT_USD
SMOKE = "eval/smoke"


def load_env(root: Path) -> None:
    """Read the two model-test keys from root/.env. A value already in the shell wins."""
    path = root / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.strip().partition("=")
        if sep and name in ENV_KEYS and not os.environ.get(name):
            os.environ[name] = value.strip().strip("'\"")


def tree_problem(root: Path) -> str | None:
    try:
        run = subprocess.run(
            ["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, timeout=60
        )
    except (FileNotFoundError, NotADirectoryError):
        return f"{root} is not a git repository"
    if run.returncode != 0:
        return f"{root} is not a git repository"
    if run.stdout.strip():
        return "the tree has uncommitted changes: commit them, so the run names one commit"
    return None


def preflight(root: Path, book: RuleBook) -> list[str]:
    """What must hold before any held-out case is sent to a model."""
    found = records.config_problems(root)
    exists = subprocess.run(
        ["git", "cat-file", "-e", f"HEAD:{records.PREREG}"], cwd=root, capture_output=True
    )
    if exists.returncode != 0:
        found.append(f"{records.PREREG} is not committed: pre-register before the run")
        return found
    found += records.prompt_problems(root, book)
    scoring_file = root / cases.SCORING
    expected = cases.scoring_document(root)
    if (
        not scoring_file.is_file()
        or json.loads(scoring_file.read_text(encoding="utf-8")) != expected
    ):
        found.append(f"{cases.SCORING} is not the scoring the cases give")
    return found


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="everyheir model-test")
    parser.add_argument("--check", action="store_true", help="re-score the records, no key")
    parser.add_argument("--smoke", action="store_true", help="time one run per arm on fixtures")
    parser.add_argument(
        "--runs", type=int, default=runner.RUNS_FULL, help="runs per family and arm"
    )
    parser.add_argument(
        "--max-usd", type=float, default=DEFAULT_USD, help="stop before passing this many dollars"
    )
    parser.add_argument("--concurrency", type=int, default=1, help="runs at once")
    parser.add_argument("--label", default=date.today().isoformat(), help="records folder name")
    return parser


def limits(listed: cases.CaseList, runs: int, label: str) -> list[str]:
    """The honest limits printed with every result (plan 6.3)."""
    targets = sum(len(c.targets) for c in listed.held_out)
    unverified = [f for f, r in listed.left_out if r.startswith("era not verified")]
    no_figure = [f for f, r in listed.left_out if r == cases.NO_FIGURE]
    return [
        f"One model ({runner.MODEL}), one run date ({label}), {runs} runs per case and arm.",
        "Arm B adds a tool loop as well as the graph, so the gap between the arms is not the"
        " graph alone.",
        f"The cases are few ({targets} held-out targets in {len(listed.held_out)} families), so"
        " these are counts, never a significance claim.",
        "Where the recorded facts decide a figure, the right answer is the court's figure. Where"
        " they don't, it's a refusal with an accepted reason.",
        "The case list is every encoded held-out family in a verified era, whatever the court"
        " check said about it.",
        f"Left out because an era is not verified: {len(unverified)} ({', '.join(unverified)}).",
        f"Left out with no court figure to score: {len(no_figure)} ({', '.join(no_figure)}).",
        "Reed v. Norman was used while the engine was built, so it is a separate development"
        " block and is never added to the held-out counts.",
    ]


def _leak_problem(paths: list[Path]) -> str | None:
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    for path in paths:
        if key and key in path.read_text(encoding="utf-8"):
            return f"{path} holds the API key: delete it, do not commit it"
    return None


def main(argv: Sequence[str] | None, root: Path = REPO_ROOT) -> int:
    args = _parser().parse_args(argv)
    book = load_rules()
    if args.check:
        problems, lines = records.check(root, cases.case_list(root, book), book)
        print("\n".join(lines))
        for problem in problems:
            print(f"PROBLEM: {problem}")
        return 1 if problems else 0
    load_env(root)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set (in the shell or in .env).")
        return 2
    model = os.environ.get("ANTHROPIC_MODEL") or runner.MODEL
    if model != runner.MODEL:
        print(f"ANTHROPIC_MODEL is {model!r}; this test is pinned to {runner.MODEL}.")
        return 2
    if not 0 < args.max_usd <= HARD_CAP_USD:
        print(f"--max-usd must be more than 0 and at most {HARD_CAP_USD:.0f}.")
        return 2
    if args.runs < 1 or args.concurrency < 1:
        print("--runs and --concurrency must be at least 1.")
        return 2
    dirty = tree_problem(root)
    if dirty:
        print(dirty)
        return 2
    unregistered, commit, hashes = records.registration(root)
    if unregistered:
        print("\n".join(unregistered))
        return 2
    if args.smoke:
        return _smoke(root, book, args, (commit, hashes))
    problems = preflight(root, book)
    if problems:
        print("\n".join(problems))
        return 2
    out = root / records.RECORDS / args.label
    if out.exists():
        print(f"{out.relative_to(root)} already exists: pick another --label")
        return 2
    listed = cases.case_list(root, book)
    started = time.monotonic()
    batch = runner.run_batch(
        [*listed.held_out, *listed.development],
        args.runs,
        book,
        client.make_client(),
        args.max_usd,
        client.retryable,
        args.concurrency,
    )
    out = records.write(root, args.label, batch, listed, (commit, hashes))
    leak = _leak_problem([out / "runs.json", out / "summary.json"])
    if leak:
        print(leak)
        return 1
    again = records.recompute([records.run_json(r) for r in batch.runs], listed)
    print(
        f"{out.relative_to(root)}: {len(batch.runs)} runs, ${batch.spent:.2f} of"
        f" ${batch.max_usd:.2f}, {time.monotonic() - started:.0f} s"
    )
    for block in ("held_out", "development"):
        for arm, found in again[block].items():
            for row, text in zip(found["per_run"], found["headline"], strict=True):
                print(f"  {block} arm {arm} run {row['run']}: {text}")
                if row["by_court_check"]:
                    print("\n".join(f"      {line}" for line in records.table_lines(row)))
    for block, found_cases in (("held_out", listed.held_out), ("development", listed.development)):
        print(f"  {block}, per target (court, equal split and graph need no key):")
        print("\n".join(f"    {line}" for line in records.target_lines(found_cases, again[block])))
    for family, reason in listed.left_out:
        print(f"  not run: {family} ({reason})")
    for family, arm, n in batch.not_made:
        print(f"  not made (the next call could pass --max-usd): {family} arm {arm} run {n}")
    print("Limits:")
    print("\n".join(f"  - {line}" for line in limits(listed, args.runs, args.label)))
    return 0


def _smoke(
    root: Path, book: RuleBook, args: argparse.Namespace, registered: tuple[str, dict[str, str]]
) -> int:
    out = root / SMOKE / args.label
    if out.exists():
        print(f"{out.relative_to(root)} already exists: pick another --label")
        return 2
    found = smoke.cases(book)
    started = time.monotonic()
    batch = runner.run_batch(
        found, 1, book, client.make_client(), args.max_usd, client.retryable, args.concurrency
    )
    took = time.monotonic() - started
    out.mkdir(parents=True)
    commit, hashes = registered
    runs = [records.run_json(r) | {"registered_commit": commit} for r in batch.runs]
    (out / "runs.json").write_text(records._pretty(runs), encoding="utf-8")
    doc = {
        "label": smoke.LABEL,
        "batch_seconds": round(took, 3),
        "spent_usd": batch.spent,
        "registered": {"commit": commit, "hashes": hashes},
    }
    (out / "summary.json").write_text(records._pretty(doc), encoding="utf-8")
    leak = _leak_problem([out / "runs.json", out / "summary.json"])
    if leak:
        print(leak)
        return 1
    print(f"{out.relative_to(root)} ({smoke.LABEL}): batch time {took:.0f} s, ${batch.spent:.2f}")
    for arm in ("A", "B"):
        mine = [r for r in batch.runs if r.arm == arm]
        seconds = [r.seconds for r in mine]
        right = sum(s["right"] for r in mine for s in r.scored)
        total = sum(len(c.targets) for c in found)
        tokens = sum(r.tokens["input"] + r.tokens["output"] for r in mine)
        median = statistics.median(seconds) if seconds else 0.0
        print(
            f"  arm {arm}: seconds per run p50 {median:.0f}, max {max(seconds, default=0):.0f};"
            f" tokens {tokens}; right {right} of {total}; infra errors"
            f" {sum(r.status != 'scored' for r in mine)}"
        )
    failed = [r for r in batch.runs if r.status != "scored"]
    if failed or batch.not_made:
        for error in sorted({str(r.error) for r in failed}):
            print(f"  {error}")
        print(
            f"{len(failed) + len(batch.not_made)} of {len(found) * 2} runs got no usable reply:"
            " this smoke is not usable to set the ceilings."
        )
        return 1
    return 0
