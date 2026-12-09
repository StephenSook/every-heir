"""Exercise the coverage command against copies of the shipped rules and engine."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path("scripts/rules_coverage.py")
RULES = Path("rules/georgia.json")
COVERAGE = Path("rules/coverage.json")
ENGINE = Path("src/everyheir/engine.py")
APPLIED = "ga-1863-widow-elects/spouse-alone"
CONTEXT = "ga-1863-widow-elects/code-1867-s2"


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    for path in (SCRIPT, RULES, COVERAGE, ENGINE):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, target)
    return tmp_path


def run(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(root / SCRIPT), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


def read(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8")))


def write(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def test_real_coverage_passes() -> None:
    result = run(ROOT)
    assert result.returncode == 0, result.stderr
    assert " clauses:" in result.stdout


def test_new_clause_needs_an_entry(copy: Path) -> None:
    rules = read(copy / RULES)
    # Put the new quote in the singular-rule collection to check that it is walked too.
    quotes = rules["survivorship"][0]["quotes"]
    quotes.append({**quotes[0], "id": "new-quote"})
    write(copy / RULES, rules)
    result = run(copy)
    assert result.returncode == 1
    assert "ga-ocga-53-10-2/new-quote: missing coverage entry" in result.stderr


def test_applied_entry_needs_its_engine_reference(copy: Path) -> None:
    engine = copy / ENGINE
    source = engine.read_text(encoding="utf-8")
    reference = "return [PlannedShare(spouse.id, Fraction(1), SPOUSE_ALONE)]"
    assert source.count(reference) == 1
    engine.write_text(
        source.replace(
            reference, 'return [PlannedShare(spouse.id, Fraction(1), "")]  # SPOUSE_ALONE'
        ),
        encoding="utf-8",
    )
    result = run(copy)
    assert result.returncode == 1
    assert f"{APPLIED}: no engine reference" in result.stderr
    # Refreshing cannot silently convert lost engine references to written reasons.
    before = (copy / COVERAGE).read_bytes()
    result = run(copy, "--write")
    assert result.returncode == 1
    assert f"{APPLIED}: no engine reference" in result.stderr
    assert (copy / COVERAGE).read_bytes() == before


def test_stale_entry_fails(copy: Path) -> None:
    entries = read(copy / COVERAGE)
    entries["ga-1863-widow-elects/deleted-quote"] = entries[CONTEXT]
    write(copy / COVERAGE, entries)
    result = run(copy)
    assert result.returncode == 1
    assert "ga-1863-widow-elects/deleted-quote: stale coverage entry" in result.stderr


def test_empty_rules_fail_the_floor_with_empty_coverage(copy: Path) -> None:
    write(copy / RULES, {"eras": [], "survivorship": []})
    write(copy / COVERAGE, {})
    result = run(copy)
    assert result.returncode == 1
    assert "walked 0 clauses, below the floor" in result.stderr


def test_duplicate_coverage_entry_fails(copy: Path) -> None:
    path = copy / COVERAGE
    original = path.read_text(encoding="utf-8")
    path.write_text(original.replace("{\n", f'{{\n  "{APPLIED}": {{}},\n', 1), encoding="utf-8")
    result = run(copy)
    assert result.returncode == 1
    assert f"duplicate JSON key: {APPLIED}" in result.stderr


def test_write_restores_applied_entries_and_preserves_reasons(copy: Path) -> None:
    path = copy / COVERAGE
    entries = read(path)
    applied = entries.pop(APPLIED)
    entries[CONTEXT]["reason"] = "Keep this new reason exactly as written."
    write(path, entries)
    result = run(copy, "--write")
    assert result.returncode == 0, result.stderr
    assert read(path) == {**entries, APPLIED: applied}
    assert run(copy).returncode == 0


LIMIT = (
    "- Georgia's 2025 rules on a child born outside a marriage (HB 327, effective July 1, 2025)"
    " aren't applied: each entered child link is treated as able to inherit, and `everyheir"
    " holdings` and the page's worksheet list, for each settled death, every child link its"
    " shares pass through as an assumption. In Georgia, a death before July 1, 1985 that leaves"
    " a husband is refused: the engine's spouse rule for those dates covers widows only, and"
    " Georgia's 1982 rule for a surviving husband is quoted but not applied."
)


def test_the_readme_limit_names_every_clause_not_applied() -> None:
    """The README Limits line is the public face of the not_applied rows: HB 327's three clauses,
    and the 1982 husband rule, which a widow-only spouse rule refuses until July 1, 1985."""
    assert LIMIT in (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
    entries = read(ROOT / COVERAGE)
    assert sorted(key for key, entry in entries.items() if entry["status"] == "not_applied") == [
        "ga-1982-ocga-53-4-2/surviving-husband",
        "ga-ocga-53-2-1-2022/hb327-father-proof",
        "ga-ocga-53-2-1-2022/hb327-father-side",
        "ga-ocga-53-2-1-2022/hb327-mother-side",
    ]
    eras = read(ROOT / RULES)["eras"]
    widow_only = [e for e in eras if (e.get("spouse") or {}).get("applies_to") == "widow"]
    assert len(widow_only) == 3 and max(e["to"] for e in widow_only) == "1985-07-01"
    later = [e for e in eras if e["from"] >= "1985-07-01"]
    assert later and all(e["spouse"]["applies_to"] == "either" for e in later)


def test_a_quote_checked_only_in_dead_code_is_not_applied(copy: Path) -> None:
    engine = copy / ENGINE
    source = engine.read_text(encoding="utf-8")
    check = "    return NEAREST_DEGREE in {q.id for q in era.quotes}"
    assert source.count(check) == 1
    # The same check, moved into a function nothing calls (it calls itself, which doesn't count).
    dead = f"\n\ndef _never_called(era):\n    _never_called(era)\n{check}\n"
    engine.write_text(source.replace(check, "    return False") + dead, encoding="utf-8")
    before = (copy / COVERAGE).read_bytes()
    for args in ((), ("--write",)):
        result = run(copy, *args)
        assert result.returncode == 1
        assert "_never_called: nothing in src/everyheir/engine.py calls it" in result.stderr
    assert (copy / COVERAGE).read_bytes() == before
