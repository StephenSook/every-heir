"""A spouse born after the person died can't have been their spouse at the death.

cypher/spouses.cypher labels such a spouse born_after, the same rule descendants.cypher applies
to children, and the settle refuses the death with spouse_born_after, naming the spouse and the
birth date. The web Edit sheet's "Birth" date, family files and the MCP entry tools can all record
a spouse's birth; no court family does.
"""

from __future__ import annotations

from datetime import date

from everyheir.cypher import query
from everyheir.engine import Graph, Refusal, Settlement
from everyheir.modeltest import tools
from everyheir.rules import load_rules

DIED = date(2010, 1, 1)


def family(spouse_born: tuple[date, date] | None) -> Graph:
    g = Graph.new()
    g.add_person("x", "holder", died=(DIED, DIED), sex="M")
    g.add_person("s", "spouse", born=spouse_born, alive_on=date(2012, 1, 1), sex="F")
    g.add_person("c", "child", alive_on=date(2012, 1, 1))
    g.add_marriage("x", "s")
    g.add_child("c", "x")
    g.add_holding("x", "t", "the home place", 1, 1)
    return g


def test_the_spouse_query_labels_a_spouse_born_after_the_death() -> None:
    g = family((date(2011, 1, 1), date(2011, 1, 1)))
    try:
        (row,) = g.query(query("spouses"), x="x")
    finally:
        g.close()
    assert row["status"] == "born_after"
    assert row["born_from"] == date(2011, 1, 1)


def test_a_spouse_born_after_the_death_refuses_it_by_name_and_date() -> None:
    g = family((date(2011, 1, 1), date(2011, 1, 1)))
    try:
        result = g.settle("x")
    finally:
        g.close()
    assert isinstance(result, Refusal)
    (reason,) = result.reasons
    assert reason.code == "spouse_born_after"
    assert reason.message == "spouse was born on 2011-01-01, after holder died"


def test_a_birth_range_is_named_as_a_range() -> None:
    g = family((date(2010, 6, 1), date(2010, 12, 31)))
    try:
        result = g.settle("x")
    finally:
        g.close()
    assert isinstance(result, Refusal)
    assert [r.message for r in result.reasons] == [
        "spouse was born between 2010-06-01 and 2010-12-31, after holder died"
    ]


def test_a_spouse_born_before_or_without_a_birth_date_still_takes() -> None:
    for born in ((date(1980, 1, 1), date(1980, 1, 1)), None, (date(2009, 1, 1), date(2010, 6, 1))):
        g = family(born)
        try:
            result = g.settle("x")
        finally:
            g.close()
        assert isinstance(result, Settlement), born
        assert "s" in {share.heir for share in result.shares}, born


def test_the_mcp_entry_tools_refuse_a_spouse_born_after_the_death() -> None:
    session = tools.Session(load_rules())
    undated = {"sex": None, "born_from": None, "born_to": None, "alive_on": None}
    try:
        for args in (
            {**undated, "id": "x", "name": "holder", "sex": "M", "died_from": "2010-01-01",
             "died_to": "2010-01-01"},
            {**undated, "id": "s", "name": "spouse", "sex": "F", "born_from": "2011-01-01",
             "born_to": "2011-01-01", "alive_on": "2012-01-01", "died_from": None, "died_to": None},
            {**undated, "id": "c", "name": "child", "alive_on": "2012-01-01", "died_from": None,
             "died_to": None},
        ):  # fmt: skip
            assert session.call("add_person", args) == {"ok": True}, args
        assert session.call("add_marriage", {"a": "x", "b": "s"}) == {"ok": True}
        assert session.call("add_child_link", {"child": "c", "parent": "x"}) == {"ok": True}
        owner = {"person": "x", "tract": "t", "tract_name": "t", "num": 1, "den": 1}
        assert session.call("set_first_owner", owner) == {"ok": True}
        reply = session.call("settle_all", {"deaths": ["x"]})
    finally:
        session.close()
    (death,) = reply["deaths"]
    assert death["settled"] is False
    assert [r["code"] for r in death["refused"]] == ["spouse_born_after"]


def test_the_registered_model_test_prompts_leave_the_later_code_out() -> None:
    """The model test was registered before this code existed, so its prompts don't offer it."""
    from everyheir import refusals
    from everyheir.modeltest.facts import LATER_CODES, refusal_codes

    settle = {r["code"] for r in refusals.table(book=load_rules()) if "settle" in r["when"]}
    assert settle >= LATER_CODES
    assert "spouse_born_after" in LATER_CODES
    assert "spouse_born_after" not in {code for code, _ in refusal_codes(load_rules())}
