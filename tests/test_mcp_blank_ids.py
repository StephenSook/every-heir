"""The MCP door refuses an empty or blank id or name before the engine sees it. An agent that
sends "" or "  " as a person, tract, spouse, child or parent gets bad_value naming the field,
and nothing is entered."""

from __future__ import annotations

import json
from typing import Any

import pytest

from everyheir import mcp_server, refusals
from everyheir.modeltest.tools import Session
from everyheir.rules import load_rules

PERSON = {
    "id": "p",
    "name": "Test Person",
    "sex": None,
    "born_from": None,
    "born_to": None,
    "died_from": None,
    "died_to": None,
    "alive_on": None,
}
OWNER = {"person": "p", "tract": "t", "tract_name": "T", "num": 1, "den": 1}

BLANK = [
    ("add_person", {**PERSON, "id": ""}, "id"),
    ("add_person", {**PERSON, "id": "  "}, "id"),
    ("add_person", {**PERSON, "name": ""}, "name"),
    ("add_person", {**PERSON, "name": "\t"}, "name"),
    ("add_marriage", {"a": "", "b": "p"}, "a"),
    ("add_marriage", {"a": "p", "b": " "}, "b"),
    ("add_child_link", {"child": "", "parent": "p"}, "child"),
    ("add_child_link", {"child": "p", "parent": ""}, "parent"),
    ("set_first_owner", {**OWNER, "person": ""}, "person"),
    ("set_first_owner", {**OWNER, "tract": " "}, "tract"),
    ("set_first_owner", {**OWNER, "tract_name": ""}, "tract_name"),
    ("settle_all", {"deaths": [""]}, "deaths[0]"),
]


def call(session: Session, name: str, arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    reply = mcp_server._call_tool(session, name, arguments)
    return json.loads(reply["content"][0]["text"]), bool(reply.get("isError"))


@pytest.mark.parametrize(
    ("name", "arguments", "field"), BLANK, ids=[f"{n} {f}" for n, _, f in BLANK]
)
def test_a_blank_id_or_name_is_refused_by_field(
    name: str, arguments: dict[str, Any], field: str
) -> None:
    session = Session(load_rules())
    reply, is_error = call(session, name, arguments)
    assert is_error is True
    assert reply["refused"] == [
        {
            "code": "bad_value",
            "reason": f"{field}: is empty.",
            "fix": refusals.WORDING["bad_value"][1],
        }
    ]


def test_a_refused_blank_person_is_not_entered() -> None:
    session = Session(load_rules())
    assert call(session, "add_person", {**PERSON, "id": " "})[1] is True
    assert call(session, "add_child_link", {"child": "p", "parent": " "})[1] is True
    assert call(session, "add_person", PERSON) == ({"ok": True}, False)


def test_an_empty_death_list_still_settles() -> None:
    session = Session(load_rules())
    assert call(session, "settle_all", {"deaths": []}) == ({"ok": True, "deaths": []}, False)
