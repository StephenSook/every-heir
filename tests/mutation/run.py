"""Run the mutation catalog, tests/mutation/mutants.json.

    uv run python tests/mutation/run.py [--only ID ...] [--record]

Each mutant replaces one piece of text in one file, runs its `before` commands if it has any
(law.py's mutants rewrite docs/law.md first, so the content tests read the mutant's page), runs
its tests and puts every touched file back byte for byte. A mutant is KILLED when its tests fail
(pytest exit 1), SURVIVED when they pass, and ERROR for anything else, such as no tests
collected. Before any mutant runs, each test selection must pass on the unchanged code, so a
test that already fails can't count as a kill. Exit 0 only when every mutant is KILLED. An
unknown id, or nothing to run, exits 2 before any test runs. SIGTERM, SIGHUP and SIGINT put the
mutant's file back before the runner stops.
`--record` writes tests/mutation/results.json for the whole catalog.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CATALOG = Path(__file__).with_name("mutants.json")
RESULTS = Path(__file__).with_name("results.json")
FIELDS = {"id", "file", "old", "new", "tests"}
OPTIONAL = {"k", "before", "restore"}


def load(path: Path = CATALOG) -> list[dict[str, Any]]:
    return list(json.loads(path.read_text(encoding="utf-8"))["mutants"])


def verdict(returncode: int) -> str:
    return {0: "SURVIVED", 1: "KILLED"}.get(returncode, "ERROR")


def problems(mutants: list[dict[str, Any]], root: Path = ROOT) -> list[str]:
    """Why any mutant can't run as written: a field missing, an id used twice, old text that
    isn't in its file exactly once, or a test file that isn't there."""
    found: list[str] = []
    seen: set[str] = set()
    for m in mutants:
        mid = str(m.get("id"))
        keys = set(m)
        if not keys >= FIELDS or keys - FIELDS - OPTIONAL:
            found.append(f"{mid}: fields must be {sorted(FIELDS)} plus any of {sorted(OPTIONAL)}")
            continue
        if mid in seen:
            found.append(f"{mid}: id used twice")
        seen.add(mid)
        if m["old"] == m["new"]:
            found.append(f"{mid}: new is the same as old")
        path = root / m["file"]
        count = path.read_text(encoding="utf-8").count(m["old"]) if path.is_file() else 0
        if count != 1:
            found.append(f"{mid}: old text is in {m['file']} {count} times, not once")
        for name in [*m["tests"], *m.get("restore", [])]:
            if not (root / name).is_file():
                found.append(f"{mid}: {name} is not there")
    return found


def _pytest(m: dict[str, Any]) -> list[str]:
    command = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *m["tests"]]
    return [*command, "-k", m["k"]] if m.get("k") else command


ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}


def _stop(signum: int, _frame: object) -> None:
    raise SystemExit(128 + signum)


def guard_signals() -> None:
    """Turn SIGTERM, SIGHUP and SIGINT into SystemExit, so run_one's finally puts every file back
    before the runner exits. Only SIGKILL can still stop it with a mutant in place."""
    for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signum, _stop)


def run_one(m: dict[str, Any], root: Path = ROOT) -> str:
    files = [m["file"], *m.get("restore", [])]
    saved = {name: (root / name).read_bytes() for name in files}
    source = saved[m["file"]].decode("utf-8")
    if source.count(m["old"]) != 1:
        return "ERROR"
    try:
        (root / m["file"]).write_bytes(source.replace(m["old"], m["new"], 1).encode("utf-8"))
        for argv in m.get("before", []):
            step = subprocess.run(
                [sys.executable, *argv], cwd=root, env=ENV, capture_output=True, timeout=300
            )
            if step.returncode != 0:
                return "KILLED"
        test = subprocess.run(_pytest(m), cwd=root, env=ENV, capture_output=True, timeout=900)
        return verdict(test.returncode)
    finally:
        for name, data in saved.items():
            (root / name).write_bytes(data)
        if any((root / name).read_bytes() != data for name, data in saved.items()):
            raise SystemExit(f"{m['id']}: a file was not put back")


def baseline(mutants: list[dict[str, Any]], root: Path = ROOT) -> list[str]:
    """Each distinct test selection, run once on the unchanged code: those that don't pass."""
    failing: list[str] = []
    for key in sorted({json.dumps([m["tests"], m.get("k")]) for m in mutants}):
        tests, k = json.loads(key)
        result = subprocess.run(
            _pytest({"tests": tests, "k": k}), cwd=root, env=ENV, capture_output=True, timeout=900
        )
        if result.returncode != 0:
            failing.append(f"{' '.join(tests)} -k {k!r}: exit {result.returncode}")
    return failing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="run.py")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run just these mutants")
    parser.add_argument("--record", action="store_true", help="write results.json")
    args = parser.parse_args(argv)
    mutants = load()
    if args.record and args.only:
        parser.error("--record runs the whole catalog")
    found = problems(mutants)
    if found:
        print("\n".join(found), file=sys.stderr)
        return 1
    unknown = sorted(set(args.only or []) - {m["id"] for m in mutants})
    if unknown:
        print(f"no mutant with id {', '.join(unknown)}", file=sys.stderr)
        return 2
    chosen = [m for m in mutants if not args.only or m["id"] in args.only]
    if not chosen:
        print("no mutants to run", file=sys.stderr)
        return 2
    guard_signals()
    failing = baseline(chosen)
    if failing:
        print("these tests fail before any mutant runs:", *failing, sep="\n", file=sys.stderr)
        return 1
    results = {}
    for m in chosen:
        results[m["id"]] = run_one(m)
        print(f"{results[m['id']]:8} {m['id']}  {m['file']}", flush=True)
    killed = sum(v == "KILLED" for v in results.values())
    print(f"{killed} of {len(results)} killed")
    if args.record:
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
        )
        record = {
            "catalog_sha256": hashlib.sha256(CATALOG.read_bytes()).hexdigest(),
            "ran_on": head.stdout.strip(),
            "results": results,
        }
        RESULTS.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return 0 if killed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
