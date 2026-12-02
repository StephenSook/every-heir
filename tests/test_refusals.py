"""docs/refusals.json lists every refusal code the engine can raise, with one plain reason and
one fix each, so the page and both phones show the same words."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys

import pytest

from everyheir import engine, refusals
from everyheir.rules import REPO_ROOT, load_rules

COMMITTED = REPO_ROOT / "docs" / "refusals.json"


def raised_in_engine() -> set[str]:
    """Independent of refusals.py: every code engine.py hands Reason, Refused or refuse."""
    tree = ast.parse((REPO_ROOT / "src" / "everyheir" / "engine.py").read_text(encoding="utf-8"))
    codes: set[str] = set()
    for call in ast.walk(tree):
        if not (isinstance(call, ast.Call) and call.args):
            continue
        fn = getattr(call.func, "id", getattr(call.func, "attr", ""))
        if fn not in ("Reason", "Refused", "refuse"):
            continue
        arg = call.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            codes.add(arg.value)
        elif isinstance(arg, ast.Name) and isinstance(getattr(engine, arg.id, None), str):
            codes.add(getattr(engine, arg.id))
    return codes


def test_the_list_holds_exactly_the_codes_the_engine_can_raise() -> None:
    gaps = {e.gap_code for e in load_rules().eras if e.gap_code}
    want = raised_in_engine() | gaps | {"earlier_death_refused", "inheritance_unconfirmed"}
    assert len(want) >= 38 and "share_arithmetic_out_of_range" in want and gaps
    assert {row["code"] for row in refusals.table()} == want


def test_the_committed_list_equals_a_fresh_build() -> None:
    assert json.loads(COMMITTED.read_text(encoding="utf-8")) == refusals.document()


def test_every_row_has_a_reason_a_fix_and_when_it_happens() -> None:
    rows = refusals.table()
    assert [r["code"] for r in rows] == sorted(r["code"] for r in rows)
    for row in rows:
        assert set(row) == {"code", "when", "reason", "fix"}, row
        assert row["reason"].strip() and row["fix"].strip(), row["code"]
        assert set(row["when"]) <= {"entry", "settle", "court_check"} and row["when"], row
        for text in (row["reason"], row["fix"]):
            assert chr(0x2014) not in text and chr(0x2013) not in text, row["code"]
    when = {r["code"]: r["when"] for r in rows}
    assert when["cycle"] == ["entry"] and when["era_span"] == ["settle"]
    assert when["earlier_death_refused"] == ["court_check"]


def test_a_code_without_wording_stops_the_build() -> None:
    wording = dict(refusals.WORDING)
    wording.pop("cycle")
    with pytest.raises(refusals.WordingError, match="cycle"):
        refusals.table(wording)
    wording = {**refusals.WORDING, "not_a_code": ("a reason", "a fix")}
    with pytest.raises(refusals.WordingError, match="not_a_code"):
        refusals.table(wording)


def test_the_writer_checks_the_committed_file() -> None:
    run = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "write_refusals.py"), "--check"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr


WHENS = {"entry", "settle", "court_check"}


def when_problems(rows: list[dict[str, object]]) -> list[str]:
    """Each `when` must be a flat, sorted, non-empty list of distinct known strings."""
    problems = []
    for row in rows:
        when = row["when"]
        if not (
            isinstance(when, list)
            and when
            and all(isinstance(w, str) and w in WHENS for w in when)
            and when == sorted(set(when))
        ):
            problems.append(f"{row['code']}: {when!r}")
    return problems


def test_when_is_a_flat_list_of_strings_in_the_committed_file() -> None:
    rows = json.loads(COMMITTED.read_text(encoding="utf-8"))["refusals"]
    assert len(rows) >= 38 and when_problems(rows) == []
    planted: list[dict[str, object]] = [
        {"code": "x", "when": [["settle"]]},
        {"code": "y", "when": "settle"},
    ]
    planted += [{"code": "z", "when": ["settle", "entry"]}, {"code": "w", "when": []}]
    assert len(when_problems(planted)) == 4


# Wording the orchestrator set for screens people type into (2026-12-02).
ALIVE_FIX = "Add a date when they were known to be alive, if the record shows one."
SET_WORDING = {
    "survivorship_unclear": (None, ALIVE_FIX),
    "no_living_descendants": (None, ALIVE_FIX),
    "bad_value": (None, "Check this entry's format."),
    "unverified_era": (
        "This rule isn't verified yet. Its quotes don't check against their source, or its"
        " statute wording hasn't been read.",
        "Nothing you can add changes this. The rule has to check first.",
    ),
    "already_settled": (
        "This death's shares are already worked out.",
        "To change a fact, make it as an edit; every worked-out death is then replayed.",
    ),
    "facts_frozen": (
        "Shares are already worked out, so this needs to be an edit.",
        "An edit replays every worked-out death.",
    ),
    "rule_date_disputed": (
        "The start date of this rule is disputed: the 1968 act has no effective date, and"
        " Seymour v. Presley (1977) applies the old rule to deaths before July 1, 1969.",
        None,
    ),
}  # fmt: skip


def test_the_set_wording_is_used() -> None:
    rows = {r["code"]: r for r in refusals.table()}
    for code, (reason, fix) in SET_WORDING.items():
        if reason is not None:
            assert rows[code]["reason"] == reason, code
        if fix is not None:
            assert rows[code]["fix"] == fix, code
    assert rows["rule_date_disputed"]["fix"] == refusals.GAP_FIX
    assert refusals.NO_FAMILY_FIX == "Nothing you can add changes this."
    assert sum(r["fix"].startswith(refusals.NO_FAMILY_FIX) for r in rows.values()) >= 10


def test_no_screen_text_names_a_field_or_a_file() -> None:
    for row in refusals.table():
        for text in (row["reason"], row["fix"]):
            assert "family file" not in text, row["code"]
            assert not re.search(r"\b[a-z]+_[a-z_]+\b|docs/|\.md\b|\.json\b", text), (
                row["code"],
                text,
            )


def test_gap_wording_for_a_code_that_is_not_a_gap_stops_the_build() -> None:
    with pytest.raises(refusals.WordingError, match="not_a_gap"):
        refusals.table(gap_reasons={"not_a_gap": "a reason"})
