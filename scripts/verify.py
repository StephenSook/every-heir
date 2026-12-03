"""Re-run every published claim with Python alone, no Node.

Each fact in facts/FACTS.json is worked out again from the repo (the court check, the store,
the rules, the model test records and the timing record, as scripts/make_facts.py does) and
compared with the committed value. Each row of claims/claims.yml is checked against the page it
appears on, the file that must hold its proof, and the test that checks it. It prints one PASS
or FAIL line for each, then "verify: PASS (0 failed)" or the number that failed, and exits 1 if
any failed. It writes nothing.

    uv run python scripts/verify.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FACTS_JSON = "facts/FACTS.json"


def _script(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Its dataclasses look their module up while they're built.
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def fact_lines(
    root: Path, collect: Callable[[Path], dict[str, Any]], committed: dict[str, dict[str, Any]]
) -> list[tuple[bool, str]]:
    """Each fact worked out again, against the value facts/FACTS.json publishes."""
    try:
        fresh = collect(root)
    except Exception as error:  # a fact that can't be worked out is a failed claim
        return [(False, f"facts could not be worked out again: {error}")]
    out: list[tuple[bool, str]] = []
    for key in sorted(set(fresh) | set(committed)):
        if key not in fresh:
            out.append((False, f"fact {key} is in {FACTS_JSON} but no longer worked out"))
            continue
        value = fresh[key].value
        if key not in committed:
            out.append((False, f"fact {key} = {value} is not in {FACTS_JSON}"))
        elif committed[key]["value"] != value:
            published = committed[key]["value"]
            out.append((False, f"fact {key} = {value}, but {FACTS_JSON} says {published}"))
        else:
            out.append((True, f"fact {key} = {value}"))
    return out


def claim_lines(
    root: Path, ledger: Callable[[Path, Path, Path], tuple[list[str], list[str]]]
) -> list[tuple[bool, str]]:
    """Each claims ledger row against its page, its proof file and its test."""
    problems, held = ledger(root, root / "claims" / "claims.yml", root / "README.md")
    rows = [line for line in held if not line.startswith("WIRED rows:")]
    return [(True, f"claim {line}") for line in rows] + [(False, f"claim {p}") for p in problems]


def run(
    root: Path = ROOT,
    *,
    collect: Callable[[Path], dict[str, Any]] | None = None,
    committed: dict[str, dict[str, Any]] | None = None,
    ledger: Callable[[Path, Path, Path], tuple[list[str], list[str]]] | None = None,
) -> int:
    if collect is None:
        collect = _script("make_facts").collect
    if committed is None:
        committed = json.loads((root / FACTS_JSON).read_text(encoding="utf-8"))["facts"]
    if ledger is None:
        ledger = _script("claims_grep").ledger_problems
    results = [*fact_lines(root, collect, committed), *claim_lines(root, ledger)]
    for ok, text in results:
        print(f"{'PASS' if ok else 'FAIL'} {text}")
    failed = sum(not ok for ok, _ in results)
    print(f"verify: {'FAIL' if failed else 'PASS'} ({failed} failed)")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    if argv if argv is not None else sys.argv[1:]:
        print("usage: verify.py (it takes no arguments)", file=sys.stderr)
        return 2
    return run()


if __name__ == "__main__":
    sys.exit(main())
