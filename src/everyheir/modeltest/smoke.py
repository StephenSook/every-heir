"""Role-named test families for the harness smoke run: test fixtures, not evidence.

The smoke run times one run per arm before any held-out case is sent to a model. These
families are made up for that purpose, so every person is named by a role, and each target's
truth is whatever the engine computes from the same facts entered through arm B's tools. They
have no court figure, they are never scored as one, and they are never written under
eval/records.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from everyheir.families import date_range
from everyheir.modeltest import tools
from everyheir.modeltest.cases import Case, Target
from everyheir.rules import RuleBook

LABEL = "test fixture, not evidence"
SET = "smoke"


def _person(pid: str, name: str, **given: Any) -> dict[str, Any]:
    person = {"id": pid, "name": name, "named": False, "sex": None, "born": None, "died": None}
    return person | {"alive_on": None, "spouse_election": None} | given


def _tract(person: str, tract: str, name: str) -> list[dict[str, Any]]:
    return [{"person": person, "tract": tract, "tract_name": name, "share": [1, 1]}]


FAMILIES: dict[str, dict[str, Any]] = {
    "smoke-widow-elects": {
        "id": "smoke-widow-elects",
        "set": SET,
        "people": [
            _person(
                "sw-decedent",
                "the decedent",
                sex="M",
                died=["1900-06-01", "1900-06-01"],
                spouse_election="child_part",
            ),
            _person("sw-widow", "the widow", sex="F", alive_on="1901-01-01"),
            _person("sw-child-1", "the first child", alive_on="1901-01-01"),
            _person("sw-child-2", "the second child", alive_on="1901-01-01"),
            _person("sw-child-3", "the third child", alive_on="1901-01-01"),
        ],
        "children": [{"child": f"sw-child-{n}", "parent": "sw-decedent"} for n in (1, 2, 3)],
        "marriages": [{"a": "sw-decedent", "b": "sw-widow"}],
        "holdings": _tract("sw-decedent", "sw-tract", "the home tract"),
        "deaths": ["sw-decedent"],
        "targets": [
            ("sw-tract", "1901-01-01", ["sw-widow"]),
            ("sw-tract", "1901-01-01", ["sw-child-1"]),
        ],
    },
    "smoke-grandchildren": {
        "id": "smoke-grandchildren",
        "set": SET,
        "people": [
            _person("sg-decedent", "the decedent", sex="F", died=["2005-03-01", "2005-03-01"]),
            _person("sg-child-a", "the living child", alive_on="2006-01-01"),
            _person("sg-child-b", "the child who died first", died=["2001-05-01", "2001-05-01"]),
            _person(
                "sg-grandchild-1",
                "the first grandchild",
                alive_on="2006-01-01",
                born=["1990-01-01", "1990-12-31"],
            ),
            _person(
                "sg-grandchild-2",
                "the second grandchild",
                alive_on="2006-01-01",
                born=["1992-01-01", "1992-12-31"],
            ),
        ],
        "children": [
            {"child": "sg-child-a", "parent": "sg-decedent"},
            {"child": "sg-child-b", "parent": "sg-decedent"},
            {"child": "sg-grandchild-1", "parent": "sg-child-b"},
            {"child": "sg-grandchild-2", "parent": "sg-child-b"},
        ],
        "marriages": [],
        "holdings": _tract("sg-decedent", "sg-tract", "the farm"),
        "deaths": ["sg-decedent"],
        "targets": [
            ("sg-tract", "2006-01-01", ["sg-grandchild-1"]),
            ("sg-tract", "2006-01-01", ["sg-child-a", "sg-grandchild-2"]),
        ],
    },
    "smoke-unclear": {
        "id": "smoke-unclear",
        "set": SET,
        "people": [
            _person("su-decedent", "the decedent", sex="F", died=["1910-01-01", "1910-12-31"]),
            _person("su-child-1", "the first child"),
            _person("su-child-2", "the second child", alive_on="1911-06-01"),
        ],
        "children": [{"child": f"su-child-{n}", "parent": "su-decedent"} for n in (1, 2)],
        "marriages": [],
        "holdings": _tract("su-decedent", "su-tract", "the town lot"),
        "deaths": ["su-decedent"],
        "targets": [("su-tract", "1911-06-01", ["su-child-2"])],
    },
}


def tool_calls(raw: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The arm B tool calls that enter a family's facts, in order, as a careful model would."""
    calls: list[tuple[str, dict[str, Any]]] = []
    for p in raw["people"]:
        born, died = date_range(p.get("born")), date_range(p.get("died"))
        entered = {
            "id": p["id"],
            "name": p["name"],
            "sex": p.get("sex"),
            "born_from": born[0].isoformat() if born else None,
            "born_to": born[1].isoformat() if born else None,
            "died_from": died[0].isoformat() if died else None,
            "died_to": died[1].isoformat() if died else None,
            "alive_on": p.get("alive_on"),
        }
        calls.append(("add_person", entered))
    for p in raw["people"]:
        if p.get("spouse_election"):
            election = {"decedent": p["id"], "election": p["spouse_election"]}
            calls.append(("record_election", election))
    calls += [("add_child_link", dict(c)) for c in raw["children"]]
    calls += [("add_marriage", dict(m)) for m in raw["marriages"]]
    for h in raw["holdings"]:
        num, den = h["share"]
        owner = {"person": h["person"], "tract": h["tract"], "tract_name": h["tract_name"]}
        calls.append(("set_first_owner", owner | {"num": num, "den": den}))
    calls.append(("settle_all", {"deaths": list(raw["deaths"])}))
    return calls


def cases(book: RuleBook) -> list[Case]:
    """Each smoke family with its targets; truth is the engine's answer from the same facts."""
    found = []
    for family_id, raw in FAMILIES.items():
        names = {h["tract"]: h["tract_name"] for h in raw["holdings"]}
        session = tools.Session(book)
        try:
            for name, arguments in tool_calls(raw):
                reply = session.call(name, arguments)
                if "refused" in reply and name != "settle_all":
                    raise ValueError(f"{family_id}: {name} was refused: {reply['refused']}")
            targets = []
            for n, (tract, as_of, owners) in enumerate(raw["targets"], start=1):
                target = Target(
                    f"{family_id}:{n}",
                    family_id,
                    tract,
                    names[tract],
                    date.fromisoformat(as_of),
                    tuple(owners),
                    "test",
                    LABEL,
                    None,
                    None,
                    (),
                )
                share, codes = session.answer(target)
                targets.append(
                    Target(
                        *(target.id, family_id, tract, names[tract], target.as_of),
                        *(target.owners, "test", LABEL, None, share),
                        () if share is not None else codes,
                    )
                )
        finally:
            session.close()
        found.append(Case(family_id, family_id, SET, tuple(targets)))
    return found
