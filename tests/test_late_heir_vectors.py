"""vectors/late-heirs.json: an example late heir added under each dead person in each court
export, through Graph.edit, for the page's parity test. Test fixtures, not evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from everyheir import late_heir_vectors as lv
from everyheir.engine import EditResult
from everyheir.rules import REPO_ROOT, load_rules


@pytest.fixture(scope="module")
def text() -> str:
    return lv.render(load_rules())


@pytest.fixture(scope="module")
def doc(text: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(text)
    return loaded


def person(pid: str, **dates: str | None) -> dict[str, Any]:
    keys = ("born_from", "born_to", "died_from", "died_to", "alive_on")
    return {"id": pid, **{k: dates.get(k) for k in keys}}


FACTS = {
    "people": [
        person("p", born_from="1900-01-01", born_to="1900-12-31", died_from="1960-02-29",
               died_to="1960-02-29"),
        person("q", born_to="1959-06-01", died_from="1960-03-01", died_to="1960-03-01"),
        person("r", born_to="1959-03-01", died_from="1960-03-01", died_to="1960-03-01"),
        person("s", alive_on="1975-05-05"),
        person("t"),
    ]
}  # fmt: skip


def test_the_child_is_born_a_year_before_the_death_and_feb_29_becomes_feb_28() -> None:
    assert lv.year_before("1960-07-04") == "1959-07-04"
    assert lv.year_before("1960-02-29") == "1959-02-28"
    assert lv.year_before("1001-01-01") == "1000-01-01"


def test_the_changes_add_the_child_and_link_it_with_a_yes() -> None:
    assert lv.changes(FACTS, "p") == [
        {
            "kind": "add_person",
            "id": "late-heir-p",
            "name": "Late heir (example)",
            "born": ["1959-02-28", "1959-02-28"],
            "alive_on": "1975-05-05",
        },
        {"kind": "add_child", "child": "late-heir-p", "parent": "p", "eligible": "yes"},
    ]


def test_alive_on_is_the_latest_end_date_in_the_record() -> None:
    u = person("u", died_from="1980-01-01", died_to="1981-01-01")
    assert lv.latest({"people": [*FACTS["people"], u]}) == "1981-01-01"
    # born_from and died_from never count: only the end of each range and alive_on.
    early = {"people": [person("p", died_from="1990-01-01", died_to="1990-01-01"),
                        person("v", born_from="1995-01-01", born_to="1994-01-01")]}  # fmt: skip
    assert lv.latest(early) == "1994-01-01"


def test_no_child_when_the_parent_is_born_too_late_is_alive_or_already_has_one() -> None:
    # Born up to 1959-06-01, the child would be born 1959-03-01: before the parent might be.
    assert lv.changes(FACTS, "q") is None
    # Born up to the child's own birth day is fine.
    assert lv.changes(FACTS, "r") is not None
    # No death date, or not in the record.
    assert lv.changes(FACTS, "s") is None
    assert lv.changes(FACTS, "nobody") is None
    taken = {"people": [*FACTS["people"], person("late-heir-p")]}
    assert lv.changes(taken, "p") is None


def test_the_unlinked_child_must_leave_every_settled_share_as_it_was() -> None:
    record = {"a": {"b": "1/1"}}
    with pytest.raises(lv.VectorError, match="refused"):
        lv.check_unlinked(EditResult(False, ("duplicate_person",)), record)
    with pytest.raises(lv.VectorError, match="changed"):
        lv.check_unlinked(EditResult(True), record)
    lv.check_unlinked(EditResult(True), {})


def test_the_committed_file_is_current(text: str) -> None:
    assert lv.OUT.read_text(encoding="utf-8") == text


def test_one_vector_per_dead_person_in_every_court_export(doc: dict[str, Any]) -> None:
    exports = sorted(
        p
        for p in (REPO_ROOT / "data" / "export").glob("*.json")
        if p.stem not in ("rules-only", "schema")
    )
    assert len(exports) == 9
    want = []
    for path in exports:
        facts = json.loads(path.read_text(encoding="utf-8"))["facts"]
        for p in facts["people"]:
            if p["died_from"]:
                want.append((path.stem, p["id"], lv.changes(facts, p["id"])))
    got = [(v["family"], v["parent"], v["changes"]) for v in doc["vectors"]]
    assert got == want
    assert len(got) == 15 and all(changes for _, _, changes in got)
    assert all(v["id"] == f"late-heir-{v['parent']}" for v in doc["vectors"])


def test_both_outcomes_and_their_fields(doc: dict[str, Any]) -> None:
    expects = {v["id"]: v["expect"] for v in doc["vectors"]}
    refused = {k: e for k, e in expects.items() if not e["committed"]}
    assert refused == {
        "late-heir-gigger-decedent": {
            "committed": False,
            "codes": ["shares_count_unsettled"],
            "death": "gigger-decedent",
        }
    }
    for e in expects.values():
        if e["committed"]:
            assert set(e) == {"committed", "settled", "unsettled", "holdings", "unclear"}
            assert e["holdings"], "a committed case lists owners"


def test_six_cases_change_who_owns_the_land(doc: dict[str, Any]) -> None:
    """The owners on alive_on differ from the record's for these parents and no others. A
    control: the vectors would say nothing if the late heir never reached a share."""
    changed = sorted(
        v["parent"]
        for v in doc["vectors"]
        if v["expect"]["committed"] and v["expect"]["holdings"] != v["record_holdings"]
    )
    assert changed == [
        "elizabeth-norman-reed",
        "frady-decedent",
        "jj-reed",
        "mollie-nunnally",
        "rachel-norman-reed",
        "roach-decedent",
    ]
    for v in doc["vectors"]:
        if v["parent"] in changed:
            owners = {h["owner"] for h in v["expect"]["holdings"]}
            assert v["id"] in owners or any(v["id"] in heirs for heirs in
                                           v["expect"]["settled"].values())  # fmt: skip


def test_check_reports_a_stale_file_and_writes_nothing(
    text: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(lv, "render", lambda book: text)
    out = tmp_path / "late-heirs.json"
    out.write_text(text.replace("Late heir", "Late hier", 1), encoding="utf-8")
    assert lv.main(["--out", str(out), "--check"]) == 1
    assert "Late hier" in out.read_text(encoding="utf-8")
    assert lv.main(["--out", str(out)]) == 0
    assert lv.main(["--out", str(out), "--check"]) == 0
