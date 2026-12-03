"""scripts/verify.py re-runs every published claim with Python alone (no Node).

Each fact in facts/FACTS.json is worked out again and compared, and each claims/claims.yml row
is checked against its surface, proof file and test. One PASS or FAIL line each, then
"verify: PASS (0 failed)" or the count that failed.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify.py"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("verify", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_verify_passes_on_the_repo_and_prints_a_line_per_claim() -> None:
    run = subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT)], cwd=ROOT, capture_output=True, text=True
    )
    lines = run.stdout.splitlines()
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    assert lines[-1] == "verify: PASS (0 failed)"
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    for key in facts:
        assert any(line.startswith(f"PASS fact {key} = ") for line in lines), key
    claims = [line for line in lines if line.startswith("PASS claim ")]
    assert len(claims) >= 100
    assert not [line for line in lines[:-1] if not line.startswith("PASS ")]


def test_a_stale_fact_or_a_broken_claim_fails_with_its_count(
    capsys: pytest.CaptureFixture[str],
) -> None:
    verify = load()
    committed = {"a": {"value": 1}, "b": {"value": "x"}}

    class Fact:
        def __init__(self, value: object) -> None:
            self.value = value

    def collect(_root: Path) -> dict[str, Any]:
        return {"a": Fact(2), "b": Fact("x"), "c": Fact(3)}

    def ledger(_root: Path, _ledger: Path, _readme: Path) -> tuple[list[str], list[str]]:
        return ["row-x: README.md does not say 'something'"], ["row-y: WIRED, p in f, tested by t"]

    code = verify.run(ROOT, collect=collect, committed=committed, ledger=ledger)
    lines = capsys.readouterr().out.splitlines()
    assert code == 1
    assert "FAIL fact a = 2, but facts/FACTS.json says 1" in lines
    assert "PASS fact b = x" in lines
    assert "FAIL fact c = 3 is not in facts/FACTS.json" in lines
    assert "FAIL claim row-x: README.md does not say 'something'" in lines
    assert "PASS claim row-y: WIRED, p in f, tested by t" in lines
    assert lines[-1] == "verify: FAIL (3 failed)"
