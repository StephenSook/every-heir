"""docs/fact-sheet.md is what scripts/write_fact_sheet.py builds from FACTS.json, claims.yml and
the code, and each count's proof command gives the same number."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "write_fact_sheet.py"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("write_fact_sheet", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["write_fact_sheet"] = module
    spec.loader.exec_module(module)
    return module


def test_the_committed_fact_sheet_is_current() -> None:
    run = subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stderr


def test_every_readme_claims_literal_has_a_primitive_row() -> None:
    sheet = load()
    found = {literal for literal, _, _, _ in sheet.primitives(ROOT)}
    claims = sheet._script("claims_grep").read_claims(ROOT / "README.md")
    assert found == set(claims)


def test_a_count_whose_command_disagrees_stops_the_build() -> None:
    sheet = load()
    rows = [("Refusal codes", "1", "`grep -c '\"code\":' docs/refusals.json`")]
    with pytest.raises(ValueError, match="gives"):
        sheet.check_counts(ROOT, rows)


def test_a_fact_key_that_is_not_in_the_sheet_stops_the_build() -> None:
    sheet = load()
    with pytest.raises(ValueError, match=r"is not in facts/FACTS\.json"):
        sheet._fill("{court.no_such_fact}", {})
