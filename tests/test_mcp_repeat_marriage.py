"""The entry server refuses a marriage already entered, in either order. The engine would take it
and later count one spouse twice, refusing the death as two_spouses."""

from __future__ import annotations

import json
from typing import Any

from everyheir import mcp_server
from everyheir.modeltest.tools import Session
from everyheir.rules import load_rules


def person(
    pid: str,
    name: str,
    sex: str | None = None,
    alive_on: str | None = "2012-01-01",
    died: str | None = None,
) -> dict[str, Any]:
    return {
        "id": pid,
        "name": name,
        "sex": sex,
        "born_from": None,
        "born_to": None,
        "died_from": died,
        "died_to": died,
        "alive_on": None if died else alive_on,
    }


def call(session: Session, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    reply = mcp_server._call_tool(session, name, arguments)
    body: dict[str, Any] = json.loads(reply["content"][0]["text"])
    assert reply["isError"] == ("refused" in body)
    return body


def test_a_marriage_entered_again_in_either_order_is_refused_and_the_death_still_settles() -> None:
    session = Session(load_rules())
    try:
        assert "refused" not in call(
            session, "add_person", person("x", "first holder", died="2001-03-01")
        )
        assert "refused" not in call(session, "add_person", person("w", "widow", sex="F"))
        assert "refused" not in call(session, "add_person", person("a", "child"))
        assert "refused" not in call(session, "add_child_link", {"child": "a", "parent": "x"})
        assert "refused" not in call(
            session,
            "set_first_owner",
            {"person": "x", "tract": "t", "tract_name": "home place", "num": 1, "den": 1},
        )
        assert "refused" not in call(session, "add_marriage", {"a": "x", "b": "w"})
        for again in ({"a": "x", "b": "w"}, {"a": "w", "b": "x"}):
            (only,) = call(session, "add_marriage", again)["refused"]
            assert only["code"] == "already_married"
            assert only["fix"] == mcp_server.ENTRY_CODES["already_married"][1]
        settled = call(session, "settle_all", {"deaths": ["x"]})
        assert "refused" not in settled
        held = call(session, "read_holdings", {"tract": "t", "as_of": "2001-03-01"})
        assert {o["owner"]: o["share"] for o in held["owners"]} == {
            "a": "1/2",
            "w": "1/2",
        }
    finally:
        session.close()
