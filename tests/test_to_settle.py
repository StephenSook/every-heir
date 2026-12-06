"""What would settle the rest when a death is refused (everyheir.to_settle): the first refused
death, why it is refused in the refusal catalog's words or why no fact you can add settles it,
and the owners' shares it holds on the date, read from cypher/holdings.cypher's rows. Every
owner whose death is over and unsettled on the date waits on it."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from everyheir import cli, export
from everyheir.engine import Graph, Refusal, ShareRangeError
from everyheir.refusals import table
from everyheir.rules import REPO_ROOT, load_rules
from everyheir.to_settle import (
    ELECTION_FIX,
    IF_WIDOW_FIX,
    NO_ELECTION_FIX,
    catalog,
    fixes,
    lines,
    to_settle,
)
from test_engine_election import widow_family

WIDOW_1940 = (date(1940, 3, 1), date(1940, 3, 1))
LATER = (date(1945, 6, 1), date(1945, 6, 1))
ALIVE = date(1950, 1, 1)


def holdings_output(capsys: pytest.CaptureFixture[str], family: str, asof: str) -> list[str]:
    assert cli.main(["holdings", "--family", family, "--asof", asof]) == 1
    return capsys.readouterr().out.splitlines()


def test_brittain_names_the_death_its_code_and_the_whole_tract(
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = holdings_output(capsys, "brittain-bros-v-davis", "1930-01-01")
    line = (
        "To settle the rest, settle the death of J. W. Davis. It is refused for 1 reason,"
        " given above. It holds 1 of 1 owners' shares, the whole of davis-half-interest."
    )
    assert line in out
    # The engine's own message for that code, naming the widow, is printed above it.
    message = (
        "    election_unknown: the record does not say whether the widow of J. W. Davis took"
        " dower or a child's part"
    )
    assert out.index(message) < out.index(line)


def test_jones_names_both_codes_and_its_third_of_the_land(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The line restates no catalog sentence: Jones's spouse is a husband, so "the widow took
    dower" would be false. The engine's messages above name him."""
    out = holdings_output(capsys, "jones-v-alexander", "1952-02-18")
    assert (
        "To settle the rest, settle the death of a daughter of Mollie Nunnally (the wife who"
        " died in 1950). It is refused for 2 reasons, given above. It"
        " holds 1 of 3 owners' shares, 1/3 of polk-county-land."
    ) in out
    assert not any("No fact you can add" in line or "the widow took" in line for line in out)


def test_bell_counts_one_code_five_times(capsys: pytest.CaptureFixture[str]) -> None:
    out = holdings_output(capsys, "bell-v-carter", "1911-09-07")
    assert (
        "To settle the rest, settle the death of Mary A. Carter. It is refused for 5 reasons,"
        " given above. It holds 1 of 1 owners' shares, the whole of carter-152-acres."
    ) in out


def test_a_settled_family_prints_no_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["holdings", "--family", "reed-v-norman", "--asof", "1923-01-27"]) == 0
    out = capsys.readouterr().out
    assert "To settle the rest" not in out and "No fact you can add" not in out


def two_holders(
    b_died: tuple[date, date] = LATER, *, b_listed: bool = True
) -> tuple[Graph, dict[str, Any]]:
    """Two first holders of half a tract each. The first death listed is a 1940 widow's estate
    whose election the record doesn't give, so it refuses; B's death is never replayed."""
    g = Graph.new()
    g.add_person("a", "holder A", died=WIDOW_1940, sex="M")
    g.add_person("s", "spouse of A", alive_on=ALIVE, sex="F")
    g.add_marriage("a", "s")
    for i in (1, 2):
        g.add_person(f"c{i}", f"child {i} of A", alive_on=ALIVE)
        g.add_child(f"c{i}", "a")
    g.add_person("b", "holder B", died=b_died, sex="F")
    g.add_person("d", "child of B", alive_on=ALIVE)
    g.add_child("d", "b")
    g.add_holding("a", "t", "the tract", 1, 2)
    g.add_holding("b", "t", "the tract", 1, 2)
    raw = {
        "people": [
            {"id": "a", "name": "holder A", "died": ["1940-03-01", "1940-03-01"]},
            {"id": "b", "name": "holder B", "died": [d.isoformat() for d in b_died]},
        ],
        "holdings": [{"person": "a", "tract": "t"}, {"person": "b", "tract": "t"}],
        "deaths": ["a", "b"] if b_listed else ["a"],
    }
    return g, raw


def test_a_later_holder_waits_on_the_refused_death() -> None:
    g, raw = two_holders()
    try:
        results = export.settle_in_order(g, raw)
        assert [(p, r is None) for p, r in results] == [("a", False), ("b", True)]
        found = to_settle(g, raw, results, date(1946, 1, 1))
        assert found is not None
        assert (found.death.person, found.owners, found.of_owners) == ("a", 1, 2)
        assert lines(found) == [
            "To settle the rest, settle the death of holder A. It is refused for 1 reason,"
            " given above. It holds 1 of 2 owners' shares, 1/2 of t.",
            "Waiting on the death of holder A: the estate of holder B, 1/2 of t.",
        ]
        # Before B's death, B is an owner like any other, not one waiting.
        early = to_settle(g, raw, results, date(1941, 1, 1))
        assert early is not None and early.waiting == ()
        assert (early.owners, early.of_owners) == (1, 2)
        # Before A's death nothing is refused yet.
        assert to_settle(g, raw, results, date(1939, 1, 1)) is None
    finally:
        g.close()


def test_an_owner_whose_death_range_has_begun_but_not_ended_is_not_waiting() -> None:
    g, raw = two_holders((date(1945, 1, 1), date(1947, 12, 31)))
    try:
        results = export.settle_in_order(g, raw)
        found = to_settle(g, raw, results, date(1946, 1, 1))
        assert found is not None and found.waiting == ()
        after = to_settle(g, raw, results, date(1948, 1, 1))
        assert after is not None and [w.person for w in after.waiting] == ["b"]
    finally:
        g.close()


def test_an_owner_whose_death_the_family_never_lists_is_not_waiting() -> None:
    """A death the file doesn't list is never replayed, so it doesn't wait on the refused one.
    It still counts among the owner rows."""
    g, raw = two_holders(b_listed=False)
    try:
        results = export.settle_in_order(g, raw)
        assert [p for p, _ in results] == ["a"]
        found = to_settle(g, raw, results, date(1946, 1, 1))
        assert found is not None and found.waiting == ()
        assert (found.owners, found.of_owners) == (1, 2)
    finally:
        g.close()


def test_a_listed_death_the_replay_deferred_still_waits() -> None:
    """Waiting comes from the holdings rows (died_unsettled) for every listed death, not only
    those the replay returned as not reached."""
    g, raw = two_holders()
    try:
        results = export.settle_in_order(g, raw)
        dropped = [(p, r) for p, r in results if p != "b"]
        found = to_settle(g, raw, dropped, date(1946, 1, 1))
        assert found is not None and [w.person for w in found.waiting] == ["b"]
    finally:
        g.close()


def test_a_refused_death_that_holds_nothing_yet_gives_no_line() -> None:
    """The refused heir's death range began before the share reached them: no line, not
    "0 of 1 owners' shares"."""
    g, raw = two_holders()
    try:
        results = export.settle_in_order(g, raw)
        found = to_settle(g, raw, results, date(1946, 1, 1))
        assert found is not None
        # The same refusal, named for someone holding nothing on the date.
        stranger = [("nobody", results[0][1])]
        raw["people"].append(
            {"id": "nobody", "name": "nobody", "died": ["1930-01-01", "1930-01-01"]}
        )
        assert to_settle(g, raw, stranger, date(1946, 1, 1)) is None
    finally:
        g.close()


def test_a_share_too_large_to_read_gives_no_line_and_keeps_the_refusal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def too_large(self: Graph, tract: str, as_of: date) -> object:
        raise ShareRangeError(f"a share of {tract} on {as_of} does not fit in 64 bits")

    monkeypatch.setattr(Graph, "holdings", too_large)
    out = holdings_output(capsys, "brittain-bros-v-davis", "1930-01-01")
    assert not any(line.startswith("To settle the rest") for line in out)
    assert "no owners on 1930-01-01: the death of jw-davis is not settled" in out


def test_the_export_carries_what_would_settle_the_rest() -> None:
    doc = json.loads((REPO_ROOT / "data/export/brittain-bros-v-davis.json").read_text())
    assert doc["to_settle"] == {
        "as_of": "1920-02-24",
        "death": "jw-davis",
        "codes": ["election_unknown"],
        "messages": [
            "the record does not say whether the widow of J. W. Davis took dower or a child's part"
        ],
        "fixes": ["Add the widow's election if the record states it."],
        "owners": 1,
        "of_owners": 1,
        "holds": [{"tract": "davis-half-interest", "num": "1", "den": "1"}],
        "waiting": [],
        "lines": [
            "To settle the rest, settle the death of J. W. Davis. It is refused for 1 reason,"
            " given above. It holds 1 of 1 owners' shares, the whole of davis-half-interest."
        ],
    }
    jones = json.loads((REPO_ROOT / "data/export/jones-v-alexander.json").read_text())
    assert jones["to_settle"]["codes"] == ["spouse_not_covered", "election_unknown"]
    assert jones["to_settle"]["messages"][1] == (
        "only a widow chooses dower or a child's part under this rule era, and the husband of"
        " that daughter (grantor to B. M. Jones) is not recorded as one"
    )
    assert (jones["to_settle"]["owners"], jones["to_settle"]["of_owners"]) == (1, 3)
    reed = json.loads((REPO_ROOT / "data/export/reed-v-norman.json").read_text())
    assert "to_settle" not in reed


def test_a_name_ending_in_a_period_gets_no_second_one(capsys: pytest.CaptureFixture[str]) -> None:
    out = holdings_output(capsys, "payton-v-johnson", "1949-12-31")
    assert (
        "To settle the rest, settle the death of James Payton, Sr. It is refused for 1 reason,"
        " given above. It holds 1 of 1 owners' shares, the whole of bibb-county-farm."
    ) in out
    assert not any(".." in line for line in out)


@pytest.mark.parametrize(
    ("family", "asof"),
    [
        ("bell-v-carter", "1911-09-07"),
        ("brittain-bros-v-davis", "1930-01-01"),
        ("hughes-v-heard", "1955-02-01"),
        ("jones-v-alexander", "1952-02-18"),
        ("payton-v-johnson", "1949-12-31"),
    ],
)
def test_the_lines_name_no_refusal_code(
    capsys: pytest.CaptureFixture[str], family: str, asof: str
) -> None:
    """A judge reads plain words in the settle-the-rest lines: no code identifier."""
    codes = {row["code"] for row in table(book=load_rules())}
    out = holdings_output(capsys, family, asof)
    ours = [line for line in out if line.startswith(("To settle the rest", "Waiting on"))]
    assert ours, family
    assert not [code for code in codes for line in ours if code in line]


def test_an_unknown_election_fix_names_the_spouse_the_record_gives(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The catalog's fix names a widow, which is true for J. W. Davis's widow. Jones v.
    Alexander's 1950 rule era covers widows only and the spouse is a husband, who has no
    election under it, so the fix says no election applies instead of asking for one."""
    catalog_fix = catalog()["election_unknown"][1]
    assert catalog_fix == ELECTION_FIX.format(role="widow's")
    brittain = holdings_output(capsys, "brittain-bros-v-davis", "1930-01-01")
    assert "      fix: " + catalog_fix in brittain
    jones = holdings_output(capsys, "jones-v-alexander", "1952-02-18")
    fixes_shown = [line for line in jones if line.startswith("      fix: ")]
    assert "      fix: " + NO_ELECTION_FIX in fixes_shown
    assert not any("election if the record states it" in line for line in fixes_shown)
    doc = json.loads((REPO_ROOT / "data/export/jones-v-alexander.json").read_text())
    assert doc["to_settle"]["fixes"] == [catalog()["spouse_not_covered"][1], NO_ELECTION_FIX]


def test_a_spouse_with_no_recorded_sex_is_asked_for_an_election_only_if_a_widow() -> None:
    """Under a widow-only rule, a spouse with no recorded sex may still be a widow, whose
    election would count, so the fix asks for it only on that condition."""
    g = widow_family(3, election=None, spouse_sex=None)
    try:
        refusal = g.settle("x")
        assert isinstance(refusal, Refusal)
        assert [r.code for r in refusal.reasons] == ["spouse_not_covered", "election_unknown"]
        assert fixes(g, "x", refusal)[1] == IF_WIDOW_FIX
    finally:
        g.close()


def test_a_husband_under_a_widow_only_rule_is_told_no_election_applies() -> None:
    g = widow_family(3, election=None, spouse_sex="M")
    try:
        refusal = g.settle("x")
        assert isinstance(refusal, Refusal)
        assert [r.code for r in refusal.reasons] == ["spouse_not_covered", "election_unknown"]
        assert fixes(g, "x", refusal)[1] == NO_ELECTION_FIX
        assert "took dower" not in refusal.reasons[1].message
    finally:
        g.close()
