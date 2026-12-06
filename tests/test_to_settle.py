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
from everyheir.engine import AFTER_BORN, Graph, Reason, ShareRangeError, refusal_law
from everyheir.rules import REPO_ROOT, load_rules
from everyheir.to_settle import NO_FACT_CODES, catalog, lines, no_fact_settles, to_settle

WIDOW_1940 = (date(1940, 3, 1), date(1940, 3, 1))
LATER = (date(1945, 6, 1), date(1945, 6, 1))
ALIVE = date(1950, 1, 1)
ELECTION = (
    "the record does not say whether the widow took dower or a child's part, and this era's rule"
    " depends on that choice."
)


def holdings_output(capsys: pytest.CaptureFixture[str], family: str, asof: str) -> list[str]:
    assert cli.main(["holdings", "--family", family, "--asof", asof]) == 1
    return capsys.readouterr().out.splitlines()


def test_brittain_names_the_death_its_reason_and_the_whole_tract(
    capsys: pytest.CaptureFixture[str],
) -> None:
    out = holdings_output(capsys, "brittain-bros-v-davis", "1930-01-01")
    assert (
        "To settle the rest, settle the death of J. W. Davis. It is refused for 1 reason: "
        + ELECTION
        + " It holds 1 of 1 owners' shares, the whole of davis-half-interest."
    ) in out


def test_jones_leads_with_why_no_fact_settles_it(capsys: pytest.CaptureFixture[str]) -> None:
    out = holdings_output(capsys, "jones-v-alexander", "1952-02-18")
    assert (
        "No fact you can add settles the death of a daughter of Mollie Nunnally (the wife who"
        " died in 1950): this era's rule covers widows only, and this spouse is not recorded as"
        " one. It holds 1 of 3 owners' shares, 1/3 of polk-county-land."
    ) in out


def test_bell_counts_one_reason_five_times(capsys: pytest.CaptureFixture[str]) -> None:
    out = holdings_output(capsys, "bell-v-carter", "1911-09-07")
    assert (
        "To settle the rest, settle the death of Mary A. Carter. It is refused for 5 reasons:"
        " the record does not show whether someone outlived the person who died (5 times)."
        " It holds 1 of 1 owners' shares, the whole of carter-152-acres."
    ) in out


def test_a_settled_family_prints_no_line(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["holdings", "--family", "reed-v-norman", "--asof", "1923-01-27"]) == 0
    out = capsys.readouterr().out
    assert "To settle the rest" not in out and "No fact you can add" not in out


def test_no_fact_settles_only_what_the_catalog_says_nothing_changes() -> None:
    words = catalog()
    era = next(e for e in load_rules().eras if e.id == "ga-ocga-53-2-1")
    after_born = refusal_law(era, "posthumous_child")
    assert after_born is not None and after_born.quote.id == AFTER_BORN

    def blocks(code: str, law: object = None) -> bool:
        return no_fact_settles(Reason(code, "", law), words)  # type: ignore[arg-type]

    # A fact you can add answers these, though the record may then show another reason.
    for code in ("election_unknown", "survivorship_unclear", "birth_unclear", "era_span"):
        assert not blocks(code), code
    # From 1998 on a relative the record shows survived settles it (the catalog's fix).
    assert not blocks("no_heirs_in_scope")
    # A child born after the death: built under the after-born rule, not before it.
    assert not blocks("posthumous_child", after_born)
    assert blocks("posthumous_child")
    # The catalog says nothing you can add changes these, or that their case isn't built.
    for code in ("shares_count_unsettled", "no_era", "two_spouses", "all_children_predeceased"):
        assert blocks(code), code
    assert blocks("rule_date_disputed")
    assert {"spouse_not_covered"} == NO_FACT_CODES and blocks("spouse_not_covered")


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
            "To settle the rest, settle the death of holder A. It is refused for 1 reason: "
            + ELECTION
            + " It holds 1 of 2 owners' shares, 1/2 of t.",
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


def test_a_blocked_owner_the_replay_never_listed_still_waits() -> None:
    """Waiting comes from the holdings rows (died_unsettled), not from the replay's list."""
    g, raw = two_holders(b_listed=False)
    try:
        results = export.settle_in_order(g, raw)
        assert [p for p, _ in results] == ["a"]
        found = to_settle(g, raw, results, date(1946, 1, 1))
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
    reason = ELECTION[0].upper() + ELECTION[1:]
    assert doc["to_settle"] == {
        "as_of": "1920-02-24",
        "death": "jw-davis",
        "codes": ["election_unknown"],
        "no_fact": False,
        "why_not": None,
        "reasons": [reason],
        "owners": 1,
        "of_owners": 1,
        "holds": [{"tract": "davis-half-interest", "num": "1", "den": "1"}],
        "waiting": [],
        "lines": [
            "To settle the rest, settle the death of J. W. Davis. It is refused for 1 reason: "
            + ELECTION
            + " It holds 1 of 1 owners' shares, the whole of davis-half-interest."
        ],
    }
    jones = json.loads((REPO_ROOT / "data/export/jones-v-alexander.json").read_text())
    assert jones["to_settle"]["no_fact"] is True and jones["to_settle"]["reasons"] == []
    assert (jones["to_settle"]["owners"], jones["to_settle"]["of_owners"]) == (1, 3)
    reed = json.loads((REPO_ROOT / "data/export/reed-v-norman.json").read_text())
    assert "to_settle" not in reed


def test_a_name_ending_in_a_period_gets_no_second_one(capsys: pytest.CaptureFixture[str]) -> None:
    out = holdings_output(capsys, "payton-v-johnson", "1949-12-31")
    assert (
        "To settle the rest, settle the death of James Payton, Sr. It is refused for 1 reason:"
        " the record does not show whether someone outlived the person who died. It holds 1 of"
        " 1 owners' shares, the whole of bibb-county-farm."
    ) in out
    assert not any(".." in line for line in out)
