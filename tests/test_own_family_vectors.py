"""The shared own-family vectors match the rule book and the Python engine.

web/tests/fixtures/own-family-vectors.json holds role-named families with the Python engine's own
settled deaths and owners, and records the SHA-256 of the rules it was made with. The page, the
iPhone and Android all read it, so a rule book or engine change must regenerate it with
web/tests/fixtures/own-family-vectors.py. This runs the generator's own --check.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "web" / "tests" / "fixtures" / "own-family-vectors.py"


def test_the_own_family_vectors_match_the_rule_book_and_the_engine() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout


def test_the_vectors_carry_each_settled_deaths_assumptions_and_a_dower_case() -> None:
    """The worksheets print the engine's assumption lines, so the vectors hold them for every
    settled death, including a widow who took dower."""
    import json

    doc = json.loads((SCRIPT.parent / "own-family-vectors.json").read_text(encoding="utf-8"))
    for name, case in doc["cases"].items():
        settled = [s["person"] for s in case["settled"] if "shares" in s]
        assert sorted(case["assumptions"]) == sorted(settled), name
    dower = doc["cases"]["widows_dower_1950"]
    assert dower["settled"][0]["shares"] == {"c": "1/1"}
    assert (
        "widow took dower, so she has no share of the fee; the land is subject to her dower"
        in dower["assumptions"]["x"]
    )

