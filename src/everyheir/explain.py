"""Show Relate's PROFILE plan for the holdings query."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

_QUERY = Path("cypher/holdings.cypher")
_STORE = Path("data/every-heir.rl")
_TIMEOUT_SECONDS = 30
_COLUMNS = "{:<28} {:>5} {:>8} {:>10}  {}"


def _walk(plan: dict[str, Any], depth: int = 0) -> Iterator[tuple[int, dict[str, Any]]]:
    yield depth, plan
    for child in plan.get("children", ()):
        yield from _walk(child, depth + 1)


def _render(profile: dict[str, Any], tract: str, as_of: date) -> str:
    plan = profile["plan"]
    args = plan["args"]
    count = len(profile["data"])
    row_label = "row" if count == 1 else "rows"
    lines = [
        f"Relate's own PROFILE plan for {_QUERY.as_posix()}, read-only on {_STORE.as_posix()}",
        f"{count} {row_label} for {tract} on {as_of}",
        f"planner {args['planner']} {args['planner-version']}, "
        f"runtime {args['runtime']} {args['runtime-version']}",
        _COLUMNS.format("Operator", "Rows", "DB hits", "Time (ms)", "Details"),
    ]
    total_hits = 0
    for depth, node in _walk(plan):
        args = node["args"]
        operator = "  " * depth + node["operatorType"]
        details = args.get("Details", "")
        if "FusedInto" in args:
            values = ("-", "-", "-")
            details = f"fused into {args['FusedInto']}. {details}"
        else:
            hits = args["DbHits"]
            values = (str(args["Rows"]), str(hits), f"{args['TimeNs'] / 1_000_000:.3f}")
            total_hits += hits
        lines.append(_COLUMNS.format(operator, *values, details).rstrip())
    elapsed = profile["timings"]["elapsed_ms"]
    lines.append(f"Total DB hits {total_hits}, elapsed {elapsed:.3f} ms")
    return "\n".join(lines)


def explain(tract: str, as_of: date, root: Path) -> int:
    from everyheir.store import missing

    if not (root / _STORE).is_file():
        print(missing(root / _STORE, root), file=sys.stderr)
        return 1
    cli = shutil.which("relate")
    if cli is None:
        print(
            "relate CLI is not on PATH. Run bash scripts/install-relate.sh "
            "(see README section 'Install the relate CLI').",
            file=sys.stderr,
        )
        return 2

    try:
        # An unknown tract would profile a query that finds nothing and print a plan as if it
        # had answered, so name it first.
        listed = subprocess.run(
            [
                cli,
                "--database",
                str(root / _STORE),
                "--read-only",
                "--mode",
                "jsonl",
                "MATCH (t:Tract) RETURN t.id AS tract ORDER BY tract",
            ],
            capture_output=True,
            text=True,
            env={**os.environ, "DO_NOT_TRACK": "1"},
            timeout=_TIMEOUT_SECONDS,
        )
        if listed.returncode != 0:
            sys.stderr.write(listed.stderr)
            return 1
        tracts = [json.loads(line)["tract"] for line in listed.stdout.splitlines() if line]
        if tract not in tracts:
            print(
                f"no tract {tract} in {_STORE}. Its tracts are: {', '.join(tracts)}",
                file=sys.stderr,
            )
            return 2
        query = (root / _QUERY).read_text(encoding="utf-8")
        run = subprocess.run(
            [
                cli,
                "--database",
                str(root / _STORE),
                "--read-only",
                "--mode",
                "json",
                "--max-rows",
                "0",
                "--param",
                f"tract={json.dumps(tract)}",
                "--param",
                f"as_of={json.dumps(as_of.isoformat())}",
                f"PROFILE {query}",
            ],
            capture_output=True,
            text=True,
            env={**os.environ, "DO_NOT_TRACK": "1"},
            timeout=_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        print(f"Relate took longer than {_TIMEOUT_SECONDS} seconds.", file=sys.stderr)
        return 1
    except OSError as error:
        print(error, file=sys.stderr)
        return 1
    if run.returncode != 0:
        sys.stderr.write(run.stderr)
        return 1

    try:
        report = _render(json.loads(run.stdout), tract, as_of)
    except (KeyError, TypeError, ValueError) as error:
        print(f"Could not read Relate's PROFILE plan. {error}", file=sys.stderr)
        return 1
    print(report)
    return 0
