"""Worked examples on isolated state graphs. These are not court cases."""

from datetime import date

import pytest

from everyheir.engine import Refusal, Settlement
from everyheir.states.engine import StateGraph
from everyheir.states.rules import load_rules


def day(year: int) -> tuple[date, date]:
    return date(year, 1, 1), date(year, 1, 1)


def test_late_transfer_cannot_pass_a_homestead_through_a_previously_settled_heir() -> None:
    graph = StateGraph.new_for_state("FL", load_rules(), development=True)
    try:
        graph.add_person(
            "a", "Original holder", born=day(1930), died=day(2020), descendants_complete=True
        )
        graph.add_person(
            "b", "Their child", born=day(1950), died=day(2022), descendants_complete=True
        )
        graph.add_person("c", "Their grandchild", born=day(1970), alive_on=day(2025)[0])
        graph.add_child("b", "a")
        graph.add_child("c", "b")
        graph.add_holding("a", "first", "First parcel", 1, 1, homestead={"a": False, "b": True})
        graph.add_holding("b", "second", "Second parcel", 1, 1, homestead={"b": False})
        assert isinstance(graph.settle("b"), Settlement)
        result = graph.settle("a")
        assert isinstance(result, Refusal) and result.has_code("fl_homestead")
        assert [h.owner for h in graph.holdings("first", day(2025)[0]).owners] == ["a"]
        assert [h.owner for h in graph.holdings("second", day(2025)[0]).owners] == ["c"]
    finally:
        graph.close()


def test_possible_short_survival_in_new_york_cannot_use_georgias_date_test() -> None:
    graph = StateGraph.new_for_state("NY", load_rules(), development=True)
    try:
        graph.add_person("a", "Holder", born=day(1960), died=day(2020), descendants_complete=True)
        graph.add_person("b", "Spouse", born=day(1960), alive_on=date(2020, 1, 2))
        graph.add_marriage("a", "b")
        graph.add_holding("a", "parcel", "New York parcel", 1, 1)
        result = graph.settle("a")
        assert isinstance(result, Refusal) and result.has_code("state_survivorship_unconfirmed")
    finally:
        graph.close()


@pytest.mark.parametrize("state", ["FL", "NY"])
@pytest.mark.parametrize("complete", [False, None])
def test_an_unconfirmed_list_cannot_give_the_spouse_the_whole_estate(
    state: str, complete: bool | None
) -> None:
    graph = StateGraph.new_for_state(state, load_rules(), development=True)
    try:
        graph.add_person("a", "Holder", died=day(2020), descendants_complete=complete)
        graph.add_person("b", "Spouse", alive_on=day(2022)[0])
        graph.add_marriage("a", "b")
        graph.add_holding(
            "a", "land", "Land", 1, 1, homestead={"a": False} if state == "FL" else {}
        )
        result = graph.settle("a")
        assert isinstance(result, Refusal) and result.has_code("state_descendants_incomplete")
        with pytest.raises(NotImplementedError):
            graph.what_if(death="a", era="ga-1998")
        with pytest.raises(NotImplementedError):
            graph.settle_baseline("a")
    finally:
        graph.close()


@pytest.mark.parametrize(
    ("outside_parent", "clause"),
    [("owner", "spouse-nonshared-decedent"), ("spouse", "spouse-nonshared-spouse")],
)
def test_fl_nonshared_descendants_cite_the_matching_half_share_clause(
    outside_parent: str, clause: str
) -> None:
    graph = StateGraph.new_for_state("FL", load_rules(), development=True)
    try:
        graph.add_person(
            "owner", "Holder", born=day(1940), died=day(2021), descendants_complete=True
        )
        graph.add_person(
            "spouse", "Spouse", born=day(1940), alive_on=day(2022)[0], descendants_complete=True
        )
        graph.add_marriage("owner", "spouse")
        graph.add_person("common", "Shared child", born=day(1970), alive_on=day(2022)[0])
        graph.add_child("common", "owner")
        graph.add_child("common", "spouse")
        graph.add_person("other", "Other child", born=day(1970), alive_on=day(2022)[0])
        graph.add_child("other", outside_parent)
        graph.add_holding("owner", "parcel", "Florida parcel", 1, 1, homestead={"owner": False})
        result = graph.settle("owner")
        assert isinstance(result, Settlement)
        (spouse_share,) = (s for s in result.shares if s.heir == "spouse")
        assert (spouse_share.num, spouse_share.den, spouse_share.quote_id) == (1, 2, clause)
    finally:
        graph.close()


@pytest.mark.parametrize("grandchild_lives", [True, False])
def test_fl_spouse_grandchild_through_a_deceased_child_settles_the_half_share(
    grandchild_lives: bool,
) -> None:
    """A living grandchild of the spouse alone meets § 732.102(4), whatever their parent's status.

    Without that grandchild, the spouse's only other descendant died first. Whether the spouse
    still "has" that child under § 732.102(2) is not decided here, so the death stays refused.
    """
    graph = StateGraph.new_for_state("FL", load_rules(), development=True)
    try:
        graph.add_person(
            "owner", "Holder", born=day(1940), died=day(2021), descendants_complete=True
        )
        graph.add_person(
            "spouse", "Spouse", born=day(1940), alive_on=day(2022)[0], descendants_complete=True
        )
        graph.add_marriage("owner", "spouse")
        graph.add_person("common", "Shared child", born=day(1970), alive_on=day(2022)[0])
        graph.add_child("common", "owner")
        graph.add_child("common", "spouse")
        graph.add_person("other", "Spouse's child", born=day(1965), died=day(2010))
        graph.add_child("other", "spouse")
        if grandchild_lives:
            graph.add_person("grand", "Spouse's grandchild", born=day(1990), alive_on=day(2022)[0])
            graph.add_child("grand", "other")
        graph.add_holding("owner", "parcel", "Florida parcel", 1, 1, homestead={"owner": False})
        result = graph.settle("owner")
        if not grandchild_lives:
            assert isinstance(result, Refusal) and result.has_code("fl_descendants_unconfirmed")
            return
        assert isinstance(result, Settlement)
        shares = {s.heir: (s.num, s.den, s.quote_id) for s in result.shares}
        assert shares == {
            "spouse": (1, 2, "spouse-nonshared-spouse"),
            "common": (1, 2, "children-first-degree"),
        }
    finally:
        graph.close()
