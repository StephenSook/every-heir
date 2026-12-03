"""A family can list the death of someone who never held a share. Python's replay skips that
death, as the web and phone apps do, so a refusal there can't stop the deaths after it."""

from typing import Any

from everyheir import export
from everyheir.engine import Settlement
from everyheir.families import build_graph
from everyheir.modeltest import tools
from everyheir.rules import load_rules

# Test fixture, role names only: a childless relative who died before the holder and never
# inherited, the holder, and the holder's surviving child.
UNDATED = {"sex": None, "born_from": None, "born_to": None, "alive_on": None}
PEOPLE: list[dict[str, Any]] = [
    {"id": "earlier", "name": "earlier relative", **UNDATED,
     "died_from": "2005-03-01", "died_to": "2005-03-01"},
    {"id": "holder", "name": "holder", **UNDATED,
     "died_from": "2010-06-01", "died_to": "2010-06-01"},
    {"id": "child", "name": "child", **UNDATED | {"alive_on": "2012-01-01"},
     "died_from": None, "died_to": None},
]  # fmt: skip


def entered() -> tools.Session:
    session = tools.Session(load_rules())
    for person in PEOPLE:
        assert session.call("add_person", person) == {"ok": True}
    assert session.call("add_child_link", {"child": "child", "parent": "holder"}) == {"ok": True}
    owner = {"person": "holder", "tract": "land", "tract_name": "land", "num": 1, "den": 1}
    assert session.call("set_first_owner", owner) == {"ok": True}
    return session


def test_a_death_that_held_no_share_is_skipped_and_does_not_stop_the_replay() -> None:
    session = entered()
    try:
        reply = session.call("settle_all", {"deaths": ["earlier", "holder"]})
        assert reply["ok"] is True
        assert [(d["person"], d["settled"]) for d in reply["deaths"]] == [("holder", True)]
        held = session.call("read_holdings", {"tract": "land", "as_of": "2012-01-01"})
        assert [(o["owner"], o["share"]) for o in held["owners"]] == [("child", "1/1")]
    finally:
        session.close()


def test_the_export_replay_skips_the_same_death() -> None:
    session = entered()
    try:
        raw = session.raw | {"deaths": ["earlier", "holder"]}
        graph = build_graph(raw, load_rules(), development=False)
        try:
            results = export.settle_in_order(graph, raw)
        finally:
            graph.close()
        assert [person for person, _ in results] == ["holder"]
        assert isinstance(results[0][1], Settlement)
    finally:
        session.close()


def test_a_skipped_death_settles_once_an_earlier_listed_death_gives_them_a_share() -> None:
    """A child whose death range starts before the parent's death but who is shown alive after
    it comes first in the file. Skipping the child for good would leave the share with a dead
    owner. The replay settles the child as soon as the parent's death gives them a share."""
    session = tools.Session(load_rules())
    try:
        undated = {"sex": None, "born_from": None, "born_to": None, "alive_on": None}
        people = [
            {"id": "parent", "name": "parent", **undated,
             "died_from": "2010-06-01", "died_to": "2010-06-01"},
            {"id": "child", "name": "child", **undated | {"alive_on": "2011-01-01"},
             "died_from": "2010-01-01", "died_to": "2012-12-31"},
            {"id": "grandchild", "name": "grandchild", **undated | {"alive_on": "2013-01-01"},
             "died_from": None, "died_to": None},
        ]  # fmt: skip
        for person in people:
            assert session.call("add_person", person) == {"ok": True}
        for child, parent in (("child", "parent"), ("grandchild", "child")):
            link = {"child": child, "parent": parent}
            assert session.call("add_child_link", link) == {"ok": True}
        owner = {"person": "parent", "tract": "t", "tract_name": "t", "num": 1, "den": 1}
        assert session.call("set_first_owner", owner) == {"ok": True}
        reply = session.call("settle_all", {"deaths": ["child", "parent"]})
        assert [(d["person"], d["settled"]) for d in reply["deaths"]] == [
            ("parent", True),
            ("child", True),
        ]
        held = session.call("read_holdings", {"tract": "t", "as_of": "2013-01-01"})
        assert [(o["owner"], o["share"]) for o in held["owners"]] == [("grandchild", "1/1")]
        raw = session.raw | {"deaths": ["child", "parent"]}
        graph = build_graph(raw, load_rules(), development=False)
        try:
            order = [p for p, r in export.settle_in_order(graph, raw)]
        finally:
            graph.close()
        assert order == ["parent", "child"]
    finally:
        session.close()
