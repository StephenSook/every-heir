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


def test_the_court_example_keeps_each_heirs_death_range() -> None:
    """The court-example preset must enter Rachel Norman Reed's death as the 1920 range the
    record gives, not its first day: a date inside the range is unclear, and the shares show
    after it."""
    import json

    doc = json.loads((SCRIPT.parent / "own-family-vectors.json").read_text(encoding="utf-8"))
    case = doc["cases"]["court_example_reed"]
    rachel = next(e["args"] for e in case["entries"] if e["args"].get("id") == "rachel-norman-reed")
    assert rachel["died"] == ["1920-01-01", "1920-12-31"]
    assert case["unclear"] == {"1920-06-01": ["rachel-norman-reed"]}
    assert "1920-06-01" not in case["owners"]
    assert case["owners"]["1921-01-01"] == {"jc-reed": "1/2", "rachel-norman-reed": "1/2"}


def test_a_child_whose_death_range_starts_first_settles_after_the_parent() -> None:
    """The child comes first in date order holding nothing, waits, and settles once the
    parent's death gives the child a share. The share ends with the grandchild."""
    import json

    doc = json.loads((SCRIPT.parent / "own-family-vectors.json").read_text(encoding="utf-8"))
    case = doc["cases"]["child_range_starts_first"]
    assert [s["person"] for s in case["settled"]] == ["x", "c"]
    assert case["settled"][1]["shares"] == {"g": "1/1"}
    assert case["owners"]["2013-01-01"] == {"g": "1/1"}
    assert case["unclear"] == {"2011-06-01": ["c"]}


def test_a_spouse_born_after_the_death_is_refused_in_the_vectors() -> None:
    """The page and both phones replay this case and must refuse the death the same way."""
    import json

    doc = json.loads((SCRIPT.parent / "own-family-vectors.json").read_text(encoding="utf-8"))
    case = doc["cases"]["spouse_born_after"]
    spouse = next(e["args"] for e in case["entries"] if e["args"].get("id") == "s")
    assert spouse["born"] == ["2011-01-01", "2011-01-01"]
    first, second = case["settled"]
    assert (first["person"], first["shares"]) == ("x", {"a": "1/1"})
    assert second == {"person": "a", "refused_codes": ["spouse_born_after"]}
    assert case["owners"] == {"2005-01-01": {"a": "1/1"}}


SPOUSE_CASES = ("holders_widow", "heirs_widow", "both_widows", "heir_no_spouse_entered")


def test_the_vectors_hold_a_marriage_to_an_heir_and_an_heir_with_no_spouse() -> None:
    """The page marries each spouse to the person picked under "Married to", so the vectors
    carry an heir's widow, the first holder's widow, both, and an heir with no spouse entered,
    each in the same shape as every other case."""
    import json

    doc = json.loads((SCRIPT.parent / "own-family-vectors.json").read_text(encoding="utf-8"))
    shape = set(doc["cases"]["three_generations"])
    for name in SPOUSE_CASES:
        case = doc["cases"][name]
        assert {"entries", "settled", "owners", "quotes", "assumptions"} <= set(case) <= shape, name
        assert {e["call"] for e in case["entries"]} <= {
            "add_person",
            "add_holding",
            "add_child",
            "add_marriage",
        }
    heirs = doc["cases"]["heirs_widow"]
    assert {"call": "add_marriage", "args": {"a": "b", "b": "bw"}} in heirs["entries"]
    assert heirs["owners"]["2005-06-01"] == {"b1": "1/2", "bw": "1/2"}
    assert doc["cases"]["both_widows"]["owners"]["2005-06-01"] == {
        "b1": "1/4",
        "bw": "1/4",
        "w": "1/2",
    }
