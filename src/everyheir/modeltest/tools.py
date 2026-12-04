"""Arm B's tools: the model enters the facts, the engine settles them, and the graph answers.

Every tool calls the engine. A refusal comes back as {"refused": [{code, reason, fix}]}: the
code the engine raised, its own message, and the fix from the refusal table. Facts are checked
as they are entered, on a live graph. settle_all then builds the graph from what was entered
and settles the deaths in the order given, exactly as the court check replays a family file:
the first refused death stops every later one. read_holdings reads owners from that graph. The
model never states a share, and nothing here reads a court figure.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

from everyheir import court_check as cc
from everyheir import refusals
from everyheir.cypher import query
from everyheir.engine import ELECTIONS, Graph, Kin, Refused, ShareRangeError, live_lines
from everyheir.families import Expected, date_range
from everyheir.rules import RuleBook

# What each tool's call is about, so a refused call fixed with other arguments still counts as
# corrected: the person, the link, the marriage, the decedent, the holding, the settling, or
# the reading.
ENTITY: dict[str, tuple[str, ...]] = {
    "add_person": ("id",),
    "add_child_link": ("child", "parent"),
    "add_marriage": ("a", "b"),
    "record_election": ("decedent",),
    "set_first_owner": ("person", "tract"),
    "settle_all": (),
    "read_holdings": ("tract", "as_of"),
}


def entity_key(name: str, arguments: Any) -> str:
    """One call's tool and entity. A marriage is the same whichever spouse comes first."""
    fields = ENTITY.get(name)
    if fields is None or not isinstance(arguments, dict):
        return json.dumps([name, arguments], sort_keys=True, default=str)
    values = [str(arguments.get(f)) for f in fields]
    return json.dumps([name, sorted(values) if name == "add_marriage" else values])


# Codes the tools give that the engine does not, with a reason and a fix each.
TOOL_CODES: dict[str, tuple[str, str]] = {
    "unknown_tool": ("There is no tool by that name.", "Use one of the tools listed."),
    "settle_first": (
        "The deaths are not settled yet, so the graph has no owners to read.",
        "Enter every fact, then call settle_all once.",
    ),
    "as_of_unclear": (
        "The date falls inside the range of dates when someone who held a share died, so the"
        " record does not show whether that death had happened yet.",
        "Nothing you can enter changes this. Read a date outside that range.",
    ),
}


def _schema(properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


TEXT = {"type": "string"}
DATE_OR_NULL = {"type": ["string", "null"], "description": "YYYY-MM-DD, or null if not recorded"}
TOOLS: list[dict[str, Any]] = [
    {
        "name": "add_person",
        "description": (
            "Enter one person from the facts. Call this for every person before linking them."
            " Give a date range as its first and last day: for an exact date give the same day"
            " twice. Give null for anything not recorded."
        ),
        "strict": True,
        "input_schema": _schema(
            {
                "id": TEXT,
                "name": TEXT,
                "sex": {"anyOf": [{"type": "string", "enum": ["F", "M"]}, {"type": "null"}]},
                "born_from": DATE_OR_NULL,
                "born_to": DATE_OR_NULL,
                "died_from": DATE_OR_NULL,
                "died_to": DATE_OR_NULL,
                "alive_on": DATE_OR_NULL,
            }
        ),
    },
    {
        "name": "add_child_link",
        "description": "Record that one entered person is a child of another entered person.",
        "strict": True,
        "input_schema": _schema({"child": TEXT, "parent": TEXT}),
    },
    {
        "name": "add_marriage",
        "description": "Record that two entered people were married.",
        "strict": True,
        "input_schema": _schema({"a": TEXT, "b": TEXT}),
    },
    {
        "name": "record_election",
        "description": (
            "Record the election the widow made at an entered person's death, when the facts"
            " give one. Give the person who died, not the widow."
        ),
        "strict": True,
        "input_schema": _schema(
            {"decedent": TEXT, "election": {"type": "string", "enum": sorted(ELECTIONS)}}
        ),
    },
    {
        "name": "set_first_owner",
        "description": (
            "Record that an entered person held a share of a tract before any of the deaths,"
            " as num/den."
        ),
        "strict": True,
        "input_schema": _schema(
            {
                "person": TEXT,
                "tract": TEXT,
                "tract_name": TEXT,
                "num": {"type": "integer"},
                "den": {"type": "integer"},
            }
        ),
    },
    {
        "name": "settle_all",
        "description": (
            "Call once, after every fact is entered. Settles the deaths in the order given,"
            " which is the order the facts list them. After this, no fact can be entered."
        ),
        "strict": True,
        "input_schema": _schema({"deaths": {"type": "array", "items": TEXT}}),
    },
    {
        "name": "read_holdings",
        "description": "After settle_all: who held what share of a tract on a date.",
        "strict": True,
        "input_schema": _schema({"tract": TEXT, "as_of": TEXT}),
    },
]


class _Refuse(Exception):
    def __init__(self, *items: tuple[str, str]) -> None:
        super().__init__(items)
        self.items = items


def _date(value: Any, label: str) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise _Refuse(("bad_value", f"{label} {value!r} is not a YYYY-MM-DD date")) from None


def _range(first: Any, last: Any, label: str) -> tuple[date, date] | None:
    start, end = _date(first, f"{label}_from"), _date(last, f"{label}_to")
    if start is None and end is None:
        return None
    if start is None or end is None:
        raise _Refuse(("bad_value", f"give both {label}_from and {label}_to, or neither"))
    return start, end


class Session:
    """One arm B run: a fresh graph the model fills, settles and reads."""

    def __init__(self, book: RuleBook) -> None:
        self.book = book
        self.fixes = {r["code"]: r["fix"] for r in refusals.table(book=book)}
        # The tools reply with the fixes the model test was registered with.
        self.fixes |= {code: fix for code, (_, fix) in refusals.REGISTERED_WORDING.items()}
        self.fixes |= {code: fix for code, (_, fix) in TOOL_CODES.items()}
        self.entry = Graph.new(book=book)
        self.raw: dict[str, Any] = {
            "people": [],
            "children": [],
            "marriages": [],
            "holdings": [],
            "deaths": [],
        }
        self.graph: Graph | None = None
        self.outcomes: tuple[cc.DeathOutcome, ...] = ()
        self.log: list[dict[str, Any]] = []
        self.recovered = 0
        self._refused: set[str] = set()

    def close(self) -> None:
        for graph in (self.entry, self.graph):
            if graph is not None:
                graph.close()

    def _reply(self, *items: tuple[str, str]) -> dict[str, Any]:
        return {
            "refused": [
                {"code": code, "reason": reason, "fix": self.fixes.get(code, "")}
                for code, reason in items
            ]
        }

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Run one tool call and return its JSON reply."""
        key = entity_key(name, arguments)
        handler = getattr(self, f"_{name}", None) if name in {t["name"] for t in TOOLS} else None
        try:
            if handler is None:
                raise _Refuse(("unknown_tool", f"no tool named {name!r}"))
            if self.graph is not None and name not in ("read_holdings", "settle_all"):
                raise _Refuse(("facts_frozen", "the deaths are settled; no fact can be entered"))
            reply: dict[str, Any] = handler(arguments)
        except _Refuse as refusal:
            reply = self._reply(*refusal.items)
        except Refused as refused:
            reply = self._reply((refused.code, refused.message))
        if "refused" in reply:
            self._refused.add(key)
        elif key in self._refused:
            self._refused.discard(key)
            self.recovered += 1
        self.log.append({"tool": name, "input": arguments, "reply": reply})
        return reply

    def _person(self, person: str) -> dict[str, Any]:
        found: dict[str, Any] | None = next(
            (p for p in self.raw["people"] if p["id"] == person), None
        )
        if found is None:
            raise _Refuse(("unknown_person", f"{person!r} has not been entered"))
        return found

    def _add_person(self, a: dict[str, Any]) -> dict[str, Any]:
        born = _range(a.get("born_from"), a.get("born_to"), "born")
        died = _range(a.get("died_from"), a.get("died_to"), "died")
        alive_on = _date(a.get("alive_on"), "alive_on")
        self.entry.add_person(
            a["id"], a["name"], born=born, died=died, alive_on=alive_on, sex=a.get("sex")
        )
        self.raw["people"].append(
            {
                "id": a["id"],
                "name": a["name"],
                "sex": a.get("sex"),
                "born": [d.isoformat() for d in born] if born else None,
                "died": [d.isoformat() for d in died] if died else None,
                "alive_on": a.get("alive_on"),
                "spouse_election": None,
            }
        )
        return {"ok": True}

    def _add_child_link(self, a: dict[str, Any]) -> dict[str, Any]:
        self.entry.add_child(a["child"], a["parent"])
        self.raw["children"].append({"child": a["child"], "parent": a["parent"]})
        return {"ok": True}

    def _add_marriage(self, a: dict[str, Any]) -> dict[str, Any]:
        self.entry.add_marriage(a["a"], a["b"])
        self.raw["marriages"].append({"a": a["a"], "b": a["b"]})
        return {"ok": True}

    def _record_election(self, a: dict[str, Any]) -> dict[str, Any]:
        person = self._person(a["decedent"])
        if a.get("election") not in ELECTIONS:
            raise _Refuse(("bad_value", f"unknown election {a.get('election')!r}"))
        person["spouse_election"] = a["election"]
        return {"ok": True}

    def entered(self, pid: str) -> str | None:
        """The label for an election entered with record_election, which no source quote backs.
        The replies here stay as the model test registered them; the MCP server adds the label."""
        person = next(p for p in self.raw["people"] if p["id"] == pid)
        election = person.get("spouse_election")
        if not election:
            return None
        return (
            f"the widow's election at {person['name']}'s death, {election}, is taken as entered,"
            " with no source quote"
        )

    def _set_first_owner(self, a: dict[str, Any]) -> dict[str, Any]:
        self._person(a["person"])
        self.entry.add_holding(a["person"], a["tract"], a["tract_name"], a["num"], a["den"])
        self.raw["holdings"].append(
            {
                "person": a["person"],
                "tract": a["tract"],
                "tract_name": a["tract_name"],
                "share": [a["num"], a["den"]],
            }
        )
        return {"ok": True}

    def _settle_all(self, a: dict[str, Any]) -> dict[str, Any]:
        if self.graph is not None:
            raise _Refuse(("already_settled", "settle_all has already run"))
        deaths = list(a.get("deaths") or [])
        for person in deaths:
            self._person(person)
        self.raw["deaths"] = deaths
        self.graph, self.outcomes = cc.replay(self.raw, self.book, development=False)
        return {
            "ok": True,
            "deaths": [
                {
                    "person": o.person,
                    "settled": o.settled,
                    "era": o.era_id,
                    "refused": self._reply(*zip(o.codes, o.messages, strict=True))["refused"],
                }
                for o in self.outcomes
            ],
        }

    def entered_for(self, outcome: cc.DeathOutcome) -> str | None:
        """The label, when the entered election decided this outcome: the death settled under an
        era that reads an election, with a surviving spouse and a living line, or it was refused
        because, under such an era, the election left a split the rule doesn't settle."""
        pid = outcome.person
        label = self.entered(pid)
        if label is None or self.graph is None:
            return None
        if not outcome.settled:
            if "shares_count_unsettled" not in outcome.codes:
                return None
            died = self._died()[pid]
            reads = any(
                era.spouse is not None
                and era.spouse.requires_election
                and era.start <= died[1]
                and (era.end is None or died[0] < era.end)
                for era in self.book.eras
            )
            return label if reads else None
        era = self.book.era(outcome.era_id) if outcome.era_id else None
        if era is None or era.spouse is None or not era.spouse.requires_election:
            return None
        if not any(r["status"] == "survives" for r in self.graph.query(query("spouses"), x=pid)):
            return None
        children: dict[str, list[Kin]] = {}
        for r in self.graph.query(query("descendants"), x=pid):
            kin = Kin(r["id"], r["name"], r["status"], parent=r["parent"], depth=r["depth"])
            children.setdefault(kin.parent or "", []).append(kin)
        return label if live_lines(pid, children) else None

    def entered_in_read(self, tract: str, as_of: date) -> list[str]:
        """The labels of each settled death on or before as_of whose estate held part of tract:
        the person owned some of it the day before their earliest possible death day."""
        died = self._died()
        labels = []
        for o in self.outcomes:
            if not o.settled or died[o.person][0] > as_of:
                continue
            label = self.entered_for(o)
            if label is None:
                continue
            try:
                held = self.graph.holdings(tract, died[o.person][0] - timedelta(days=1))  # type: ignore[union-attr]
            except (Refused, ShareRangeError):
                continue
            if any(h.owner == o.person for h in held.owners):
                labels.append(label)
        return labels

    def entered_in_stops(self, as_of: date) -> list[str]:
        """The labels of each death on or before as_of that the election refused, the deaths
        that stop a read."""
        died = self._died()
        return [
            label
            for o in self.outcomes
            if not o.settled and died[o.person][0] <= as_of and (label := self.entered_for(o))
        ]

    def _stops(self, as_of: date) -> list[tuple[str, str]]:
        died = self._died()
        found: list[tuple[str, str]] = []
        for o in self.outcomes:
            if o.settled or died[o.person][0] > as_of:
                continue
            found += [(c, m) for c, m in zip(o.codes, o.messages, strict=True)]
        return found

    def _read_holdings(self, a: dict[str, Any]) -> dict[str, Any]:
        if self.graph is None:
            raise _Refuse(("settle_first", "settle_all has not run"))
        as_of = _date(a.get("as_of"), "as_of")
        assert as_of is not None
        stops = self._stops(as_of)
        if stops:
            raise _Refuse(*stops)
        try:
            held = self.graph.holdings(a["tract"], as_of)
        except ShareRangeError as error:
            raise _Refuse((ShareRangeError.code, str(error))) from error
        if held.unclear:
            names = ", ".join(held.unclear)
            raise _Refuse(("as_of_unclear", f"the record does not show whether {names} died yet"))
        return {
            "ok": True,
            "tract": a["tract"],
            "as_of": as_of.isoformat(),
            "owners": [
                {
                    "owner": h.owner,
                    "name": h.name,
                    "share": f"{h.num}/{h.den}",
                    "died_with_estate_unsettled": h.died_unsettled,
                }
                for h in held.owners
            ],
        }

    def _died(self) -> dict[str, tuple[date, date]]:
        """Each entered death's range. A listed death with no date counts from the start of
        time, so its refusal stops every figure, as it would stop the whole replay."""
        found = {
            p["id"]: dates
            for p in self.raw["people"]
            if (dates := date_range(p.get("died"))) is not None
        }
        return {p: found.get(p, (date.min, date.min)) for p in self.raw["deaths"]} | found

    def differences(self, registered: dict[str, Any]) -> list[str]:
        """How the facts entered differ from the registered facts, as the engine reads them:
        people with their dates, sex and elections, links, marriages, opening holdings and
        the order of deaths. Names don't count. Empty means every fact went in as recorded."""
        return fact_differences(self.raw, registered)

    def answer(self, target: Any) -> tuple[Fraction | None, tuple[str, ...]]:
        """The graph's answer to one target, by the court check's own rule (_share_on): the
        owners' total share, or the codes that stop it. (None, ()) if nothing was settled."""
        if self.graph is None:
            return None, ()
        figure = Expected(
            target.tract, target.as_of, target.owners, None, None, target.figure_kind, ""
        )
        return cc._share_on(self.graph, self.outcomes, self._died(), figure)


def _person_facts(person: dict[str, Any]) -> tuple[Any, ...]:
    return (
        person.get("sex"),
        date_range(person.get("born")),
        date_range(person.get("died")),
        person.get("alive_on"),
        person.get("spouse_election"),
    )


PERSON_FIELDS = ("sex", "born", "died", "alive_on", "spouse_election")


def _counted(items: list[Any]) -> list[Any]:
    return sorted(items, key=repr)


def fact_differences(entered: dict[str, Any], registered: dict[str, Any]) -> list[str]:
    """Every way the entered facts differ from the registered ones (see Session.differences)."""
    found: list[str] = []
    mine = [p["id"] for p in entered["people"]]
    theirs = {p["id"]: p for p in registered["people"]}
    missing = [p for p in theirs if p not in mine]
    invented = sorted({p for p in mine if p not in theirs})
    if missing:
        found.append(f"people missing: {', '.join(missing)}")
    if invented:
        found.append(f"people not in the facts: {', '.join(invented)}")
    for person in entered["people"]:
        given = theirs.get(person["id"])
        if given is None:
            continue
        wrong = [
            name
            for name, a, b in zip(
                PERSON_FIELDS, _person_facts(person), _person_facts(given), strict=True
            )
            if a != b
        ]
        if wrong:
            found.append(f"{person['id']}: {', '.join(wrong)} not as recorded")

    def links(raw: dict[str, Any]) -> list[Any]:
        return _counted([(c["child"], c["parent"]) for c in raw["children"]])

    def marriages(raw: dict[str, Any]) -> list[Any]:
        return _counted([tuple(sorted((m["a"], m["b"]))) for m in raw["marriages"]])

    def holdings(raw: dict[str, Any]) -> list[Any]:
        return _counted([(h["person"], h["tract"], Fraction(*h["share"])) for h in raw["holdings"]])

    if links(entered) != links(registered):
        found.append("child links differ from the facts")
    if marriages(entered) != marriages(registered):
        found.append("marriages differ from the facts")
    if holdings(entered) != holdings(registered):
        found.append("opening holdings differ from the facts")
    if list(entered["deaths"]) != list(registered["deaths"]):
        found.append(
            f"deaths differ from the facts: entered {entered['deaths']},"
            f" the facts give {registered['deaths']}"
        )
    return found
