"""An election entered through record_election carries no source quote, so MCP labels it.

Over MCP, the reply to record_election, the settle_all entry for that death, and every
read_holdings that rests on that death say the election was entered by the caller, not read from
a quoted record. The model-test tools themselves keep the replies the model test registered.
"""

from __future__ import annotations

import json
from typing import Any

from everyheir import mcp_server
from everyheir.modeltest import tools
from everyheir.rules import load_rules

UNDATED = {"sex": None, "born_from": None, "born_to": None, "alive_on": None, "died_from": None,
           "died_to": None}  # fmt: skip
LABEL = (
    "the widow's election at holder's death, child_part, is taken as entered, with no source quote"
)


def call(s: tools.Session, name: str, args: dict[str, Any]) -> dict[str, Any]:
    result = mcp_server._call_tool(s, name, args)
    reply: dict[str, Any] = json.loads(result["content"][0]["text"])
    return reply


def session(election: str | None) -> tuple[tools.Session, dict[str, Any] | None]:
    s = tools.Session(load_rules())
    people = (
        {**UNDATED, "id": "x", "name": "holder", "sex": "M", "died_from": "1950-06-01",
         "died_to": "1950-06-01"},
        {**UNDATED, "id": "w", "name": "widow", "sex": "F", "alive_on": "1955-01-01"},
        {**UNDATED, "id": "c", "name": "child", "alive_on": "1955-01-01"},
    )  # fmt: skip
    for args in people:
        assert call(s, "add_person", args) == {"ok": True}
    assert call(s, "add_marriage", {"a": "x", "b": "w"}) == {"ok": True}
    assert call(s, "add_child_link", {"child": "c", "parent": "x"}) == {"ok": True}
    owner = {"person": "x", "tract": "t", "tract_name": "t", "num": 1, "den": 1}
    assert call(s, "set_first_owner", owner) == {"ok": True}
    reply = None
    if election:
        reply = call(s, "record_election", {"decedent": "x", "election": election})
    return s, reply


def test_an_entered_election_is_labelled_in_every_reply_that_rests_on_it() -> None:
    s, reply = session("child_part")
    try:
        assert reply == {"ok": True, "entered_by_caller": LABEL}
        settled = call(s, "settle_all", {"deaths": ["x"]})
        (death,) = settled["deaths"]
        assert death["settled"] is True
        assert death["entered_by_caller"] == [LABEL]
        read = call(s, "read_holdings", {"tract": "t", "as_of": "1951-01-01"})
        assert read["ok"] is True and read["entered_by_caller"] == [LABEL]
    finally:
        s.close()


def test_a_read_before_the_death_does_not_carry_the_label() -> None:
    s, _ = session("child_part")
    try:
        call(s, "settle_all", {"deaths": ["x"]})
        read = call(s, "read_holdings", {"tract": "t", "as_of": "1949-01-01"})
        assert read["ok"] is True and "entered_by_caller" not in read
    finally:
        s.close()


def test_without_an_entered_election_nothing_is_labelled() -> None:
    s, _ = session(None)
    try:
        settled = call(s, "settle_all", {"deaths": ["x"]})
        assert "entered_by_caller" not in settled["deaths"][0]
    finally:
        s.close()


def test_the_model_test_tools_keep_their_registered_replies() -> None:
    """The model test registered these tools, so the label lives only in the MCP server."""
    s, _ = session(None)
    try:
        assert s.call("record_election", {"decedent": "x", "election": "child_part"}) == {
            "ok": True
        }
        (death,) = s.call("settle_all", {"deaths": ["x"]})["deaths"]
        assert "entered_by_caller" not in death
        read = s.call("read_holdings", {"tract": "t", "as_of": "1951-01-01"})
        assert "entered_by_caller" not in read
    finally:
        s.close()


def enter(s: tools.Session, people: list[dict[str, Any]], links: list[tuple[str, str]]) -> None:
    for args in people:
        assert call(s, "add_person", {**UNDATED, **args}) == {"ok": True}, args
    for child, parent in links:
        assert call(s, "add_child_link", {"child": child, "parent": parent}) == {"ok": True}


def test_a_read_of_another_tract_does_not_carry_the_label() -> None:
    s, _ = session("child_part")
    try:
        enter(s, [{"id": "n", "name": "Neighbor", "alive_on": "1955-01-01"}], [])
        owner = {"person": "n", "tract": "b", "tract_name": "b", "num": 1, "den": 1}
        assert call(s, "set_first_owner", owner) == {"ok": True}
        call(s, "settle_all", {"deaths": ["x"]})
        other = call(s, "read_holdings", {"tract": "b", "as_of": "1951-01-01"})
        assert other["owners"] == [{"owner": "n", "name": "Neighbor", "share": "1/1",
                                    "died_with_estate_unsettled": False}]  # fmt: skip
        assert "entered_by_caller" not in other
        unknown = call(s, "read_holdings", {"tract": "nowhere", "as_of": "1951-01-01"})
        assert "entered_by_caller" not in unknown
    finally:
        s.close()


def test_an_election_the_rule_in_force_does_not_read_is_not_carried_into_results() -> None:
    """A 2010 death: the era in force gives the spouse a share with no election to make."""
    s = tools.Session(load_rules())
    try:
        enter(
            s,
            [
                {"id": "x", "name": "holder", "sex": "M", "died_from": "2010-06-01",
                 "died_to": "2010-06-01"},
                {"id": "w", "name": "widow", "sex": "F", "alive_on": "2012-01-01"},
                {"id": "c", "name": "child", "alive_on": "2012-01-01"},
            ],
            [("c", "x")],
        )  # fmt: skip
        assert call(s, "add_marriage", {"a": "x", "b": "w"}) == {"ok": True}
        owner = {"person": "x", "tract": "t", "tract_name": "t", "num": 1, "den": 1}
        assert call(s, "set_first_owner", owner) == {"ok": True}
        reply = call(s, "record_election", {"decedent": "x", "election": "dower"})
        assert reply["entered_by_caller"].startswith(
            "the widow's election at holder's death, dower"
        )
        (death,) = call(s, "settle_all", {"deaths": ["x"]})["deaths"]
        assert death["settled"] is True and "entered_by_caller" not in death
        read = call(s, "read_holdings", {"tract": "t", "as_of": "2011-01-01"})
        assert "entered_by_caller" not in read
    finally:
        s.close()


def test_a_read_the_election_refuses_carries_the_label() -> None:
    """1950, a widow and five children: child_part leaves a five-line split the rule doesn't
    settle, so the read refuses, and that refusal rests on the entered election."""
    s = tools.Session(load_rules())
    try:
        kids = [{"id": f"c{n}", "name": f"child {n}", "alive_on": "1955-01-01"} for n in range(5)]
        enter(
            s,
            [
                {"id": "x", "name": "holder", "sex": "M", "died_from": "1950-06-01",
                 "died_to": "1950-06-01"},
                {"id": "w", "name": "widow", "sex": "F", "alive_on": "1955-01-01"},
                *kids,
            ],
            [(k["id"], "x") for k in kids],
        )  # fmt: skip
        assert call(s, "add_marriage", {"a": "x", "b": "w"}) == {"ok": True}
        owner = {"person": "x", "tract": "t", "tract_name": "t", "num": 1, "den": 1}
        assert call(s, "set_first_owner", owner) == {"ok": True}
        call(s, "record_election", {"decedent": "x", "election": "child_part"})
        (death,) = call(s, "settle_all", {"deaths": ["x"]})["deaths"]
        assert [r["code"] for r in death["refused"]] == ["shares_count_unsettled"]
        read = call(s, "read_holdings", {"tract": "t", "as_of": "1951-01-01"})
        assert [r["code"] for r in read["refused"]] == ["shares_count_unsettled"]
        assert read["entered_by_caller"] == [
            "the widow's election at holder's death, child_part, is taken as entered, with no"
            " source quote"
        ]
    finally:
        s.close()
