"""docs/relate-notes.md: every behaviour it states about Relate 1.5.0 is measured again here, each
error text it quotes is the one Relate prints, the issues it lists are the ones the README
links, and its capability table is what scripts/relate_footprint.py finds."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import subprocess
import sys
from types import ModuleType
from typing import Any

import pytest

from everyheir import store
from everyheir.cypher import query
from everyheir.rules import REPO_ROOT

NOTES = REPO_ROOT / "docs" / "relate-notes.md"
README = REPO_ROOT / "README.md"
ISSUES = (1131, 1132, 1133, 1134, 1194, 1195, 1196)


def notes() -> str:
    return NOTES.read_text(encoding="utf-8")


def error_of(statement: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """What relate-db 1.5.0 raises for a statement on the committed store, opened read-only."""
    monkeypatch.delenv("RELATE_PREVIEW", raising=False)
    import relate

    db: Any = relate.Database(str(store.STORE), read_only=True)
    try:
        db.execute(statement)
    except Exception as error:
        return str(error)
    finally:
        db.close()
    raise AssertionError(f"{statement} ran")


def test_there_is_no_gcd_so_the_reads_run_euclid_in_93_rounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    said = "UnknownFunction: unknown function gcd()"
    assert said in error_of("RETURN gcd(12, 18) AS g", monkeypatch)
    assert f"`{said}`" in notes()
    for name in ("holdings", "sum_shares"):
        assert "range(1, 93)" in query(name), name
    # Lamé: the slowest pair for Euclid below a bound is two consecutive Fibonacci numbers.
    fib = [0, 1]
    while fib[-1] < 2**63:
        fib.append(fib[-1] + fib[-2])
    a, b = fib[-2], fib[-3]
    steps = 0
    while b:
        a, b = b, a % b
        steps += 1
    assert steps == 90 < 93
    assert "takes 90." in notes()


def test_integers_stop_at_64_bits(monkeypatch: pytest.MonkeyPatch) -> None:
    said = "integer out of range"
    assert said in error_of("RETURN 9223372036854775807 + 1 AS n", monkeypatch)
    assert f"`{said}`" in notes()
    engine_test = (REPO_ROOT / "tests" / "test_engine.py").read_text(encoding="utf-8")
    named = "test_a_holding_relate_cannot_hold_is_refused_and_leaves_the_graph"
    assert f"def {named}(" in engine_test and named in notes()


def test_a_read_only_write_is_refused_and_the_bytes_stay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    said = "WriteOnReadOnlyAccessDatabase"
    write = "MATCH (p:Person {id: 'jc-reed'}) SET p.name = 'Someone else' RETURN p.name AS name"
    assert said in error_of(write, monkeypatch)
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before
    assert f"`{said}`" in notes()


def test_safe_mode_refuses_the_holdings_query_and_the_readme_never_asks_for_it() -> None:
    def holdings(mode: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                store.relate_cli(),
                "--database",
                "data/every-heir.rl",
                "--read-only",
                mode,
                "--mode",
                "jsonl",
                "--max-rows",
                "0",
                "--param",
                "tract=reed-premises",
                "--param",
                'as_of="1920-12-31"',
                query("holdings"),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            env={k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"}
            | {"DO_NOT_TRACK": "1"},
            timeout=60,
        )

    safe = holdings("--safe")
    assert safe.returncode == 6
    assert "SafeModeViolation" in safe.stdout + safe.stderr
    assert "unbounded read" in safe.stdout + safe.stderr
    off = holdings("--no-safe")
    assert off.returncode == 0 and len(off.stdout.splitlines()) == 8
    assert "exits 6 with `SafeModeViolation`" in notes()
    assert "--safe" not in README.read_text(encoding="utf-8")


def test_the_issues_listed_are_the_ones_the_readme_links() -> None:
    def linked(text: str) -> list[int]:
        found = re.findall(r"\(https://github\.com/relatedb/relate/issues/(\d+)\)", text)
        return sorted({int(n) for n in found})

    assert linked(notes()) == list(ISSUES)
    assert linked(README.read_text(encoding="utf-8")) == list(ISSUES)


def footprint_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "relate_footprint", REPO_ROOT / "scripts" / "relate_footprint.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def capability_rows(text: str) -> list[tuple[int, str, str]]:
    section = text.split("## What Every Heir uses", 1)[1]
    found = re.findall(r"(?m)^\| (\d+) \| (.+?) \| (yes|no) \|$", section)
    return [(int(n), name, used) for n, name, used in found]


def test_the_capability_table_is_what_the_footprint_finds() -> None:
    module = footprint_module()
    found, walked = module.footprint(REPO_ROOT)
    assert walked > 0
    want = [(f.number, f.name, "yes" if f.number in found else "no") for f in module.FAMILIES]
    assert len(want) == 24
    assert capability_rows(notes()) == want
    used = sum(1 for _, _, u in want if u == "yes")
    assert f"{used} of the 24 are used" in notes()


def test_a_capability_table_that_drifts_is_caught() -> None:
    text = notes()
    planted = text.replace("| 8 | vector search | no |", "| 8 | vector search | yes |", 1)
    assert planted != text
    module = footprint_module()
    found, _ = module.footprint(REPO_ROOT)
    want = [(f.number, f.name, "yes" if f.number in found else "no") for f in module.FAMILIES]
    assert capability_rows(planted) != want
