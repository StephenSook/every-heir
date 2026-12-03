"""Family files load only when every fact is quoted from the opinion and every rule holds."""

from __future__ import annotations

import copy
import json
import re
from datetime import date
from fractions import Fraction
from typing import Any

import pytest

from everyheir import families as fam
from everyheir.engine import ELECTIONS, Refusal
from everyheir.rules import REPO_ROOT, load_rules

REED = REPO_ROOT / "families" / "reed-v-norman.json"


def reed() -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(REED.read_text(encoding="utf-8"))
    return raw


def problems(raw: dict[str, Any]) -> list[str]:
    return fam.check_family(raw, REPO_ROOT, f"{raw['id']}.json")


def test_every_committed_family_loads() -> None:
    paths = fam.family_paths()
    assert paths, "no family files found"
    for path in paths:
        fam.load_family(path)


def person(raw: dict[str, Any], pid: str) -> dict[str, Any]:
    return next(p for p in raw["people"] if p["id"] == pid)


def test_a_quote_that_is_not_in_the_opinion_fails() -> None:
    raw = reed()
    raw["children"][0]["quote"] = "He left surviving him only his widow and three sons."
    assert any("not found verbatim" in p for p in problems(raw))


def test_a_real_name_needs_a_long_dead_record() -> None:
    raw = reed()
    person(raw, "dj-norman")["named"] = True
    assert any("dj-norman.named" in p for p in problems(raw))


def test_a_fact_without_a_quote_fails() -> None:
    raw = reed()
    del person(raw, "jc-reed")["evidence"]["born"]
    assert any("jc-reed.born: needs at least one quote" in p for p in problems(raw))


def test_unknown_keys_fail_so_a_typo_cannot_drop_a_fact() -> None:
    raw = reed()
    person(raw, "jc-reed")["alive_onn"] = "1923-01-27"
    assert any("unknown keys ['alive_onn']" in p for p in problems(raw))


def test_a_held_out_family_carries_no_figures_and_was_not_seen() -> None:
    raw = reed()
    raw["set"] = "held-out"
    found = problems(raw)
    assert any("a held-out family carries no figures" in p for p in found)
    assert any("must not have been seen" in p for p in found)


def test_deaths_must_run_earliest_first() -> None:
    raw = reed()
    raw["deaths"].reverse()
    assert any("listed before an earlier death" in p for p in problems(raw))


def test_links_must_name_entered_people() -> None:
    raw = reed()
    raw["children"][0]["parent"] = "nobody"
    assert any("'nobody' is not in people" in p for p in problems(raw))


def test_an_unknown_election_value_fails() -> None:
    raw = reed()
    person(raw, "rachel-norman-reed")["spouse_election"] = "probably"
    assert any("spouse_election" in p for p in problems(raw))


def test_a_left_open_figure_names_a_death_and_no_share() -> None:
    raw = reed()
    raw["expected"].append(
        {"figure_kind": "left_open", "share": [1, 2], "quote": raw["expected"][0]["quote"]}
    )
    found = problems(raw)
    assert any("left_open figure names a death" in p for p in found)
    assert any("no share or owners" in p for p in found)


def test_the_family_enters_into_a_graph_holding_the_whole_tract() -> None:
    graph = fam.build_graph(reed(), load_rules(), development=True)
    held = graph.holdings("reed-premises", date(1897, 1, 1))
    assert [(h.owner, Fraction(h.num, h.den)) for h in held.owners] == [("jj-reed", Fraction(1))]


def test_the_expected_figures_of_reed_add_up() -> None:
    figures = fam.expected_figures(reed()["expected"])
    singles = [f for f in figures if len(f.owners) == 1]
    total = sum((f.share for f in singles if f.share is not None), Fraction(0))
    assert total == 1
    court = next(f for f in figures if f.figure_kind == "court")
    plaintiffs = [f.share for f in singles if f.owners[0] != "jc-reed" and f.share is not None]
    assert court.share == sum(plaintiffs, Fraction(0)) == Fraction(3, 8)


def test_the_format_page_names_every_key_and_value_the_loader_accepts() -> None:
    page = (REPO_ROOT / "docs" / "family-format.md").read_text(encoding="utf-8")
    named = set(re.findall(r"`([a-z0-9_]+)`", page))
    everything = (
        fam.FAMILY_KEYS
        | fam.OPINION_KEYS
        | fam.PERSON_KEYS
        | fam.CHILD_KEYS
        | fam.MARRIAGE_KEYS
        | fam.HOLDING_KEYS
        | fam.SIMULTANEOUS_KEYS
        | fam.EXPECTED_KEYS
        | fam.FIGURE_KINDS
        | fam.BOUND_KEYS
        | set(fam.EVIDENCED_FACTS)
        | ELECTIONS
        | {s.replace("-", "_") for s in fam.SETS}
    )
    missing = sorted(everything - named - {"held_out"})
    assert not missing, f"docs/family-format.md does not name {missing}"
    assert "`held-out`" in page


@pytest.mark.parametrize("bad", [[0, 1], [3, 2], [1], ["1", "2"], [True, 1]])
def test_shares_must_be_proper_fractions(bad: list[Any]) -> None:
    raw = copy.deepcopy(reed())
    raw["holdings"][0]["share"] = bad
    assert any("holdings[0].share" in p for p in problems(raw))


def test_the_election_goes_on_the_husband_whose_estate_is_settled() -> None:
    raw = reed()
    person(raw, "jc-reed")["spouse_election"] = "child_part"
    person(raw, "jc-reed")["evidence"]["spouse_election"] = person(raw, "jj-reed")["evidence"][
        "spouse_election"
    ]
    assert any("jc-reed.spouse_election: goes on the husband" in p for p in problems(raw))


def test_reed_replays_to_the_heirs_claims_and_the_courts_total_in_development() -> None:
    raw = reed()
    graph = fam.build_graph(raw, load_rules(), development=True)
    for death in raw["deaths"]:
        assert not hasattr(graph.settle(death), "reasons")
    held = graph.holdings("reed-premises", date(1923, 1, 27))
    got = {h.owner: Fraction(h.num, h.den) for h in held.owners}
    for figure in fam.expected_figures(raw["expected"]):
        assert sum((got[o] for o in figure.owners), Fraction(0)) == figure.share, figure


def test_a_holding_entered_twice_is_refused() -> None:
    raw = reed()
    raw["holdings"].append(copy.deepcopy(raw["holdings"][0]))
    found = problems(raw)
    assert any("jj-reed" in p and "reed-premises" in p and "twice" in p for p in found)


def test_holdings_of_one_tract_that_add_up_to_more_than_one_are_refused() -> None:
    raw = reed()
    extra = copy.deepcopy(raw["holdings"][0])
    extra["person"] = "jc-reed"
    raw["holdings"].append(extra)
    found = problems(raw)
    assert any("reed-premises" in p and "2/1" in p for p in found)


def test_a_holding_whose_person_is_not_a_string_is_a_problem_not_a_crash() -> None:
    raw = reed()
    raw["holdings"][0]["person"] = ["jj-reed"]
    assert any("holdings[0].person" in p for p in problems(raw))


def with_simultaneous_pair(raw: dict[str, Any], a: str, b: str) -> dict[str, Any]:
    raw["simultaneous_deaths"] = [{"people": [a, b], "quote": raw["holdings"][0]["quote"]}]
    return raw


def test_a_simultaneous_death_pair_loads_and_reaches_the_graph() -> None:
    raw = reed()
    person(raw, "elizabeth-norman-reed")["died"] = ["1920-01-01", "1920-12-31"]
    with_simultaneous_pair(raw, "rachel-norman-reed", "elizabeth-norman-reed")
    assert problems(raw) == []
    graph = fam.build_graph(raw, load_rules(), development=True)
    found = graph.query("MATCH (:Person)-[e:DIED_WITH]->(:Person) RETURN count(e) AS n")
    assert found[0]["n"] == 1


def test_a_simultaneous_death_pair_needs_two_known_people_who_died() -> None:
    found = problems(with_simultaneous_pair(reed(), "jj-reed", "nobody"))
    assert any("simultaneous_deaths[0]" in p and "nobody" in p for p in found)
    found = problems(with_simultaneous_pair(reed(), "jj-reed", "jc-reed"))
    assert any("simultaneous_deaths[0]" in p and "date of death" in p for p in found)


def test_a_simultaneous_death_pair_whose_dates_show_an_order_is_refused() -> None:
    found = problems(with_simultaneous_pair(reed(), "jj-reed", "rachel-norman-reed"))
    assert any("simultaneous_deaths[0]" in p and "died first" in p for p in found)


# Date bounds: a fact's date can be a day, a month, a year, a range, or bounded by a quoted
# event the person died (or was born) before or after.


@pytest.mark.parametrize(
    ("value", "want"),
    [
        ("1923-01-27", (date(1923, 1, 27), date(1923, 1, 27))),
        ("1924-02", (date(1924, 2, 1), date(1924, 2, 29))),
        ("1920", (date(1920, 1, 1), date(1920, 12, 31))),
        (["1898", "1899"], (date(1898, 1, 1), date(1899, 12, 31))),
        (["1898-06", "1899-02-03"], (date(1898, 6, 1), date(1899, 2, 3))),
        (["1898-01-01", "1899-12-31"], (date(1898, 1, 1), date(1899, 12, 31))),
        ({"after": "1920-05"}, (date(1920, 6, 1), date.max)),
        ({"before": "1924-03-01"}, (date.min, date(1924, 2, 29))),
        ({"after": "1920", "before": "1922"}, (date(1921, 1, 1), date(1921, 12, 31))),
    ],
)
def test_a_date_can_be_a_day_month_year_range_or_event_bound(
    value: Any, want: tuple[date, date]
) -> None:
    assert fam.date_range(value) == want


@pytest.mark.parametrize(
    "bad",
    [
        "1920-13",
        "20",
        "1920-1-5",
        ["1899", "1898"],
        ["1898"],
        {"around": "1920"},
        {},
        {"after": "1922", "before": "1922"},
        {"before": "0001-01-01"},
        19200101,
    ],
)
def test_a_date_the_loader_cannot_bound_is_a_problem(bad: Any) -> None:
    raw = reed()
    person(raw, "rachel-norman-reed")["died"] = bad
    assert any(p.startswith("person rachel-norman-reed.died") for p in problems(raw)), bad


def test_reed_written_with_short_dates_settles_the_same() -> None:
    raw = reed()
    person(raw, "jj-reed")["died"] = ["1898", "1899"]
    person(raw, "rachel-norman-reed")["died"] = "1920"
    person(raw, "elizabeth-norman-reed")["died"] = "1902"
    person(raw, "jc-reed")["born"] = "1883-03"
    assert problems(raw) == []
    short = fam.build_graph(raw, load_rules(), development=True)
    long = fam.build_graph(reed(), load_rules(), development=True)
    people = "MATCH (p:Person) RETURN p ORDER BY p.id"
    assert short.query(people) == long.query(people)
    for death in raw["deaths"]:
        assert short.settle(death) == long.settle(death)


@pytest.mark.parametrize(
    ("pid", "died"),
    [
        ("rachel-norman-reed", "1969"),
        ("rachel-norman-reed", {"after": "1920"}),
        ("jj-reed", {"before": "1924-03-01"}),
    ],
)
def test_a_death_bound_that_crosses_rule_eras_is_refused_by_name(pid: str, died: Any) -> None:
    raw = reed()
    who = person(raw, pid)
    who["died"] = died
    if pid == "rachel-norman-reed":
        who.update(named=False, name="the widow")
    assert problems(raw) == []
    graph = fam.build_graph(raw, load_rules(), development=True)
    for death in raw["deaths"]:
        result = graph.settle(death)
        if death == pid:
            break
    assert isinstance(result, Refusal)
    assert [r.code for r in result.reasons] == ["era_span"]


def test_a_named_person_whose_death_has_no_upper_bound_needs_a_role() -> None:
    raw = reed()
    person(raw, "rachel-norman-reed")["died"] = {"after": "1920"}
    assert any(p.startswith("person rachel-norman-reed.named") for p in problems(raw))


def test_a_single_day_must_be_written_yyyy_mm_dd() -> None:
    """alive_on and born_by are single days written YYYY-MM-DD, as the format page says and the
    web and phone forms require. Python's date parser also reads 20100101, so the loader checks
    the form first."""
    for compact in ("19230127", "1923-1-27", "1923-01-27T00:00"):
        raw = reed()
        person(raw, "jc-reed")["alive_on"] = compact
        assert any(f"{compact!r} is not a YYYY-MM-DD date" in p for p in problems(raw)), compact
    raw = reed()
    assert not any("is not a YYYY-MM-DD date" in p for p in problems(raw))
