"""Write the phone cores' row-level vectors by running the Python engine.

Each death case holds what the shared Cypher reads returned inside the engine's own settle
(death_context, spouses, descendants, and for the nearest-degree and after-born rules
kin_over_bound, remote_kin and each person_dates call), the survivorship_rule rows for the
death's dates (the engine looks those up in its rule book, so the generator checks the stored
rows equal it), the quotes_cited rows for the after-born and half-blood quotes the phone reads
for those sentences (checked against the rule book the same way), and what
the engine decided: the shares it passed to write_shares, in order, and its final result (the
settlement with its assumptions, or its reasons). The rational cases come from Python's
fractions.Fraction and the engine's wire_int, the arithmetic and parsing the engine uses.

Nothing here computes an expected value by hand: every expected field is the engine's output.
One field is written out per share from it: each share's line of child links, from the
decedent down, walked the way the engine walks it. The engine keeps only those links' sentences,
so the generator refuses to write unless the lines, joined in share order, give exactly the
engine's sentences.
The families other than the committed court family are small test families with role names,
and the engine's remote-heirs families (everyheir.remote_vectors), made-up test data.

Run from the repo root:
  uv run python ios/EveryHeirCore/Tests/Vectors/make_core_vectors.py \
      ios/EveryHeirCore/Tests/Vectors/core-vectors.json
Add --check to compare with the committed file instead of writing it (exit 1 on a difference).
"""

from __future__ import annotations

import dataclasses
import json
import random
import subprocess
import sys
from collections.abc import Sequence
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

from everyheir.court_check import engine_sha256
from everyheir.cypher import query
from everyheir.engine import (
    INT64_MAX,
    Graph,
    Refusal,
    Settlement,
    floor_quote,
    link_assumption,
    wire_int,
)
from everyheir.families import build_graph, family_paths, load_family
from everyheir.remote_vectors import families as remote_families
from everyheir.rules import RuleBook, RuleEra, SurvivorshipRule, load_rules

CAPTURED = (
    "death_context",
    "descent_over_bound",
    "spouses",
    "descendants",
    "write_shares",
    "kin_over_bound",
    "remote_kin",
    "person_dates",
)
# The quotes whose cite, text and url go into a settle's sentences beyond the survivorship rule:
# the phone reads them with quotes_cited.
SENTENCE_QUOTES = ("after-born-children", "half-blood")


class Recording(Graph):
    """The engine's Graph, recording the rows its shared reads return during one settle."""

    capture: dict[str, Any] | None = None

    def query(self, cypher: str, **params: Any) -> list[dict[str, Any]]:
        rows = super().query(cypher, **params)
        if self.capture is not None:
            for name in CAPTURED:
                if cypher == query(name):
                    self.capture.setdefault(name, []).append({"params": params, "rows": rows})
        return rows


def jsonable(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


def era_json(era: RuleEra) -> dict[str, Any]:
    spouse = era.spouse
    return {
        "id": era.id,
        "title": era.title,
        "start": era.start.isoformat(),
        "end_before": era.end.isoformat() if era.end else None,
        "verified": era.verified,
        "problems": list(era.problems),
        "person_checked": era.person_checked,
        "person_problems": list(era.person_problems),
        "gap_code": era.gap_code,
        "gap_reason": era.gap_reason,
        "descendants": era.descendants,
        "spouse": None
        if spouse is None
        else {
            "mode": spouse.mode,
            "floor_num": spouse.floor_num,
            "floor_den": spouse.floor_den,
            "requires_election": spouse.requires_election,
            "applies_to": spouse.applies_to,
            "unsettled_line_counts": list(spouse.unsettled_line_counts),
        },
    }


def survivorship_json(rule: SurvivorshipRule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "title": rule.title,
        "start": rule.start.isoformat(),
        "end_before": rule.end.isoformat() if rule.end else None,
        "cite": rule.cite,
        "verified": rule.verified,
        "problems": list(rule.problems),
        "person_checked": rule.person_checked,
        "person_problems": list(rule.person_problems),
        "quote": {"id": rule.quote.id, "text": rule.quote.text, "url": rule.quote.url},
    }


def store_era(row: dict[str, Any], book_era: RuleEra) -> dict[str, Any]:
    """An era as the phone reads it: the death_context row, with the quotes cut to their ids.
    Refuses to go on if the store and the book the engine settles from disagree."""
    era: dict[str, Any] = jsonable({k: v for k, v in row.items() if k != "quotes"})
    # Recorded in the order the store returns them; death_context orders quotes by id.
    era["quote_ids"] = [q["id"] for q in row["quotes"]]
    if era["quote_ids"] != sorted(era["quote_ids"]):
        raise RuntimeError(f"death_context returned era {row['id']}'s quotes out of id order")
    book = era_json(book_era)
    spouse = book.pop("spouse")
    flat = book | {
        "spouse_mode": spouse and spouse["mode"],
        "floor_num": spouse and spouse["floor_num"],
        "floor_den": spouse and spouse["floor_den"],
        "requires_election": spouse and spouse["requires_election"],
        "applies_to": spouse and spouse["applies_to"],
        "unsettled_line_counts": spouse["unsettled_line_counts"] if spouse else [],
        "quote_ids": sorted(q.id for q in book_era.quotes),
        # The engine's own floor quote, so the store's Cypher and Python must agree.
        "floor_quote": floor_quote(book_era),
    }
    if era != flat:
        diff = sorted(k for k in set(era) | set(flat) if era.get(k) != flat.get(k))
        raise RuntimeError(f"store era {row['id']} differs from the rule book on {diff}")
    return era


def store_survivorship(graph: Recording, ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """The survivorship_rule rows the phone reads for this death's range, checked against the
    rule book's own lookup."""
    if ctx["died_from"] is None:
        return []
    rows = graph.query(
        query("survivorship_rule"),
        died_from=ctx["died_from"].isoformat(),
        died_to=ctx["died_to"].isoformat(),
    )
    stored = [jsonable(r) for r in rows]
    for r in stored:
        r["quote"] = {k: r["quote"][k] for k in ("id", "text", "url")}
    book = [
        survivorship_json(r)
        for r in graph.book.survivorship_covering(ctx["died_from"], ctx["died_to"])
    ]
    if (
        len(stored) != len(book)
        or [{k: r[k] for k in b} for r, b in zip(stored, book, strict=True)] != book
    ):
        raise RuntimeError(f"stored survivorship rules for {ctx['id']} differ from the rule book")
    return stored


def store_quotes(graph: Recording, ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """The quotes_cited rows for each era of the death that quotes an after-born or half-blood
    rule, checked against the rule book's own quote."""
    cited = [
        {"era": e["id"], "quote": q["id"]}
        for e in ctx["eras"]
        for q in e["quotes"]
        if q["id"] in SENTENCE_QUOTES
    ]
    if not cited:
        return []
    rows = [
        {k: r[k] for k in ("era", "id", "cite", "text", "url")}
        for r in graph.query(query("quotes_cited"), cited=cited)
    ]
    for r in rows:
        book = next(q for q in graph.book.era(r["era"]).quotes if q.id == r["id"])
        if (r["cite"], r["text"], r["url"]) != (book.cite, book.text, book.url):
            raise RuntimeError(f"stored quote {r['era']}/{r['id']} differs from the rule book")
    if len(rows) != len(cited):
        raise RuntimeError(f"quotes_cited did not return every sentence quote for {ctx['id']}")
    return rows


def one(capture: dict[str, Any], name: str) -> dict[str, Any] | None:
    calls = capture.get(name, [])
    if len(calls) > 1:
        raise RuntimeError(f"{name} ran {len(calls)} times in one settle")
    return calls[0] if calls else None


LINK_WORDS = " is treated as a birth child able to inherit from "


def share_line(x: str, heir: str, descendants: list[dict[str, Any]]) -> list[dict[str, str]]:
    """The child links one share passes through, from the decedent down: the heir's parent, that
    parent's parent, and on up to the decedent, as the engine walks the descendants' parents."""
    parent_of = {r["id"]: r["parent"] for r in descendants}
    up: list[dict[str, str]] = []
    at = heir
    while at in parent_of and at != x:
        if len(up) > len(parent_of):
            raise RuntimeError(f"{heir}'s line in {x}'s estate does not reach the decedent")
        up.append({"child": at, "parent": parent_of[at] or x})
        at = up[-1]["parent"]
    return up[::-1]


def checked_lines(
    x: str,
    ctx: dict[str, Any],
    result: Settlement,
    spouses: list[dict[str, Any]],
    descendants: list[dict[str, Any]],
) -> list[list[dict[str, str]]]:
    """Each share's line, checked against the engine: the links met walking each share up, in
    share order and each once, must word exactly the engine's own link sentences."""
    lines = [share_line(x, s.heir, descendants) for s in result.shares]
    names = {r["id"]: r["name"] for r in [*spouses, *descendants]}
    met: list[tuple[str, str]] = []
    for line in lines:
        for link in reversed(line):
            pair = (link["child"], link["parent"])
            if pair not in met:
                met.append(pair)
    said = [link_assumption(names[c], names.get(p, ctx["name"])) for c, p in met]
    engine = [a for a in result.assumptions if LINK_WORDS in a]
    if said != engine:
        raise RuntimeError(
            f"the share lines in {x}'s estate do not give the engine's link sentences"
        )
    return lines


def settle_case(graph: Recording, x: str) -> dict[str, Any]:
    graph.capture = {}
    result = graph.settle(x)
    capture, graph.capture = graph.capture, None
    ctx_call = one(capture, "death_context")
    if ctx_call is None or len(ctx_call["rows"]) != 1:
        raise RuntimeError(f"death_context for {x} did not return one row")
    ctx = ctx_call["rows"][0]
    era_ids = [e["id"] for e in ctx["eras"]]
    if [e["start"] for e in ctx["eras"]] != sorted(e["start"] for e in ctx["eras"]):
        raise RuntimeError(f"death_context returned {x}'s eras out of start order")
    descent = one(capture, "descent_over_bound")
    kin_bound = one(capture, "kin_over_bound")
    remote = one(capture, "remote_kin")
    spouses = one(capture, "spouses")
    descendants = one(capture, "descendants")
    written = one(capture, "write_shares")
    case: dict[str, Any] = {
        "decedent": x,
        "development": graph.development,
        "context": jsonable({k: v for k, v in ctx.items() if k != "eras"} | {"era_ids": era_ids}),
        "eras": [store_era(row, graph.book.era(row["id"])) for row in ctx["eras"]],
        "survivorship": store_survivorship(graph, ctx),
        # What descent_over_bound returned, or null when the engine did not ask.
        "descent_over_bound": None if descent is None else descent["rows"][0]["over"],
        "quotes": store_quotes(graph, ctx),
        # What kin_over_bound returned and the remote_kin rows, or null when not asked.
        "kin_over_bound": None if kin_bound is None else kin_bound["rows"][0]["over"],
        "remote_kin": None if remote is None else jsonable(remote["rows"]),
        # Each person_dates call, in order: the id asked and its row.
        "person_dates": [
            {"id": call["params"]["id"], "row": jsonable(call["rows"][0])}
            for call in capture.get("person_dates", [])
        ],
        "spouses": None if spouses is None else jsonable(spouses["rows"]),
        "descendants": None if descendants is None else jsonable(descendants["rows"]),
        "written": None
        if written is None
        else [
            {"heir": s["heir"], "num": str(s["num"]), "den": str(s["den"]), "quote": s["quote"]}
            for s in written["params"]["shares"]
        ],
    }
    if isinstance(result, Settlement):
        lines = checked_lines(
            x,
            ctx,
            result,
            [] if spouses is None else spouses["rows"],
            [] if descendants is None else descendants["rows"],
        )
        case["settled"] = {
            "era_id": result.era_id,
            "shares": [
                {
                    "heir": s.heir,
                    "num": str(s.num),
                    "den": str(s.den),
                    "quote": s.quote_id,
                    "line": line,
                }
                for s, line in zip(result.shares, lines, strict=True)
            ],
            "assumptions": list(result.assumptions),
            "person_checked": result.person_checked,
        }
    else:
        assert isinstance(result, Refusal)
        case["refused"] = [{"code": r.code, "message": r.message} for r in result.reasons]
    return case


# Small test families. Each person: (id, name, born, died, alive_on, sex, election). The
# election is recorded on the person who died: the surviving spouse's election in their estate.
# A date pair is (from, to); one date stands for both.
def span(value: str | tuple[str, str] | None) -> tuple[date, date] | None:
    if value is None:
        return None
    a, b = (value, value) if isinstance(value, str) else value
    return date.fromisoformat(a), date.fromisoformat(b)


def family(
    book: RuleBook,
    people: list[dict[str, Any]],
    children: Sequence[tuple[str, str]] = (),
    marriages: Sequence[tuple[str, str]] = (),
    simultaneous: Sequence[tuple[str, str]] = (),
    development: bool = False,
) -> Recording:
    graph = Recording.new(book=book, development=development)
    assert isinstance(graph, Recording)
    for p in people:
        graph.add_person(
            p["id"],
            p.get("name", p["id"].replace("-", " ").title()),
            born=span(p.get("born")),
            died=span(p.get("died")),
            alive_on=date.fromisoformat(p["alive"]) if p.get("alive") else None,
            sex=p.get("sex"),
            spouse_election=p.get("election"),
        )
    for child, parent in children:
        graph.add_child(child, parent)
    for a, b in marriages:
        graph.add_marriage(a, b)
    for a, b in simultaneous:
        graph.add_simultaneous_death(a, b)
    return graph


def alive(pid: str, on: str = "2026-01-01", **more: Any) -> dict[str, Any]:
    return {"id": pid, "alive": on, **more}


def dead(pid: str, died: str | tuple[str, str], **more: Any) -> dict[str, Any]:
    return {"id": pid, "died": died, **more}


def kids(parent: str, *ids: str) -> list[tuple[str, str]]:
    return [(c, parent) for c in ids]


def test_families(book: RuleBook) -> list[tuple[str, Recording, list[str]]]:
    """(name, graph, deaths in order)."""
    out: list[tuple[str, Recording, list[str]]] = []

    def add(name: str, graph: Recording, deaths: list[str]) -> None:
        out.append((name, graph, deaths))

    # 1863 era: a widow and her election.
    for election in ("child_part", "dower", "none", None):
        add(
            f"1863-widow-election-{election}",
            family(
                book,
                [
                    dead("husband", "1920-05-01", sex="M", election=election),
                    alive("widow", sex="F"),
                    alive("child-1"),
                    alive("child-2"),
                ],
                kids("husband", "child-1", "child-2"),
                [("husband", "widow")],
            ),
            ["husband"],
        )
    # The floor beats a child's part: in 1983 the widow's 1/5 cites the one-fifth clause, and in
    # 1990 the spouse's 1/4 cites the sentence that holds the one-fourth.
    for died, n, name in (
        ("1983-06-01", 6, "1982-widow-floor-6-lines"),
        ("1990-06-01", 5, "1985-spouse-floor-5-lines"),
    ):
        ids = [f"child-{i}" for i in range(1, n + 1)]
        add(
            name,
            family(
                book,
                [dead("husband", died, sex="M"), alive("widow", sex="F"), *[alive(i) for i in ids]],
                kids("husband", *ids),
                [("husband", "widow")],
            ),
            ["husband"],
        )
    for n in (4, 5):
        ids = [f"child-{i}" for i in range(1, n + 1)]
        add(
            f"1863-widow-{n}-lines",
            family(
                book,
                [
                    dead("husband", "1920-05-01", sex="M", election="child_part"),
                    alive("widow", sex="F"),
                    *[alive(i) for i in ids],
                ],
                kids("husband", *ids),
                [("husband", "widow")],
            ),
            ["husband"],
        )
    add(
        "1863-widow-alone",
        family(
            book,
            [dead("husband", "1920-05-01", sex="M"), alive("widow", sex="F")],
            marriages=[("husband", "widow")],
        ),
        ["husband"],
    )
    # 1969 era: a widow takes with the child lines; a widower is not covered.
    add(
        "1969-widow-one-child",
        family(
            book,
            [dead("husband", "1975-03-03", sex="M"), alive("widow", sex="F"), alive("child-1")],
            kids("husband", "child-1"),
            [("husband", "widow")],
        ),
        ["husband"],
    )
    add(
        "1969-widower",
        family(
            book,
            [dead("wife", "1975-03-03", sex="F"), alive("widower", sex="M"), alive("child-1")],
            kids("wife", "child-1"),
            [("wife", "widower")],
        ),
        ["wife"],
    )
    # 1998 era: either spouse; per stirpes through a child who died first.
    add(
        "1998-widower-three-children",
        family(
            book,
            [
                dead("wife", "2005-07-07", sex="F"),
                alive("widower", sex="M"),
                alive("child-1"),
                alive("child-2"),
                alive("child-3"),
            ],
            kids("wife", "child-1", "child-2", "child-3"),
            [("wife", "widower")],
        ),
        ["wife"],
    )
    add(
        "1998-per-stirpes",
        family(
            book,
            [
                dead("parent", "2005-07-07"),
                alive("child-1"),
                dead("child-2", "2001-01-01"),
                alive("grandchild-1"),
                alive("grandchild-2"),
                alive("grandchild-3"),
            ],
            kids("parent", "child-1", "child-2")
            + kids("child-2", "grandchild-1", "grandchild-2", "grandchild-3"),
        ),
        ["parent"],
    )
    add(
        "1998-all-children-predeceased",
        family(
            book,
            [
                dead("parent", "2005-07-07"),
                dead("child-1", "2001-01-01"),
                dead("child-2", "2002-02-02"),
                alive("grandchild-1"),
                alive("grandchild-2"),
            ],
            kids("parent", "child-1", "child-2")
            + kids("child-1", "grandchild-1")
            + kids("child-2", "grandchild-2"),
        ),
        ["parent"],
    )
    add("1998-no-heirs", family(book, [dead("loner", "2005-07-07")]), ["loner"])
    add(
        "1998-two-spouses",
        family(
            book,
            [
                dead("person", "2005-07-07", sex="M"),
                alive("spouse-1", sex="F"),
                alive("spouse-2", sex="F"),
            ],
            marriages=[("person", "spouse-1"), ("person", "spouse-2")],
        ),
        ["person"],
    )
    add(
        "1998-two-lines-of-descent",
        family(
            book,
            [
                dead("parent", "2005-07-07"),
                dead("child-1", "2001-01-01"),
                dead("child-2", "2001-02-02"),
                alive("grandchild"),
            ],
            [
                *kids("parent", "child-1", "child-2"),
                ("grandchild", "child-1"),
                ("grandchild", "child-2"),
            ],
        ),
        ["parent"],
    )
    add(
        "1998-posthumous-child",
        family(
            book,
            [dead("parent", "2005-07-07"), alive("child-1"), alive("child-2", born="2006-01-01")],
            kids("parent", "child-1", "child-2"),
        ),
        ["parent"],
    )
    add(
        "1998-grandchild-born-after",
        family(
            book,
            [
                dead("parent", "2005-07-07"),
                dead("child-1", "2001-01-01"),
                alive("grandchild-1", born="2006-01-01"),
                alive("child-2"),
            ],
            kids("parent", "child-1", "child-2") + kids("child-1", "grandchild-1"),
        ),
        ["parent"],
    )
    add(
        "1998-birth-unclear",
        family(
            book,
            [
                dead("parent", "2005-07-07"),
                alive("child-1"),
                alive("child-2", born=("2005-01-01", "2006-01-01")),
            ],
            kids("parent", "child-1", "child-2"),
        ),
        ["parent"],
    )
    add(
        "1998-survivorship-unclear",
        family(
            book,
            [
                dead("parent", "2005-07-07", sex="M"),
                {"id": "spouse", "sex": "F"},
                alive("child-1"),
                {"id": "child-2"},
            ],
            kids("parent", "child-1", "child-2"),
            [("parent", "spouse")],
        ),
        ["parent"],
    )
    # A spouse born after the death is refused, on one birth day or across a range. The second
    # family also has a spouse with no dates and two who survived, so the order of the reasons
    # (spouse by spouse, then the two-spouses check) is checked too.
    add(
        "1998-spouse-born-after",
        family(
            book,
            [
                dead("parent", "2005-07-07", sex="M"),
                alive("spouse", sex="F", born="2006-01-01"),
                alive("child-1"),
            ],
            kids("parent", "child-1"),
            [("parent", "spouse")],
        ),
        ["parent"],
    )
    add(
        "1998-spouse-born-after-range-and-others",
        family(
            book,
            [
                dead("parent", "2005-07-07", sex="M"),
                alive("spouse-1", sex="F", born=("2005-07-08", "2006-03-31")),
                {"id": "spouse-2", "sex": "F"},
                alive("spouse-3", sex="F"),
                alive("spouse-4", sex="F"),
                alive("child-1"),
            ],
            kids("parent", "child-1"),
            [
                ("parent", "spouse-1"),
                ("parent", "spouse-2"),
                ("parent", "spouse-3"),
                ("parent", "spouse-4"),
            ],
        ),
        ["parent"],
    )
    add(
        "1998-birth-unrecorded-assumption",
        family(
            book,
            [
                dead("parent", "2005-07-07", born="1940-01-01"),
                alive("child-1"),
                alive("child-2", born="1970-01-01"),
            ],
            kids("parent", "child-1", "child-2"),
        ),
        ["parent"],
    )
    add(
        "no-death-date",
        family(book, [alive("person"), alive("child-1")], kids("person", "child-1")),
        ["person"],
    )
    add(
        "already-settled",
        family(book, [dead("parent", "2005-07-07"), alive("child-1")], kids("parent", "child-1")),
        ["parent", "parent"],
    )
    # Eras that refuse, and the edges of eras.
    for name, died in (
        ("before-1863", "1850-06-01"),
        ("1968-gap", "1968-06-01"),
        ("crosses-1863", ("1862-12-01", "1863-02-01")),
        ("1982-unread", "1990-06-01"),
        ("after-2022", "2023-06-01"),
        ("before-1700", "1699-06-01"),
        ("first-day-1863", "1863-01-01"),
        ("last-day-before-1969", ("1969-06-30", "1969-06-30")),
    ):
        add(
            f"era-{name}",
            family(
                book,
                [dead("parent", died), alive("child-1"), alive("child-2")],
                kids("parent", "child-1", "child-2"),
            ),
            ["parent"],
        )
    # Two deaths whose order the record cannot show.
    add(
        "simultaneous-2010-spouses",
        family(
            book,
            [
                dead("husband", "2010-04-04", sex="M"),
                dead("wife", "2010-04-04", sex="F"),
                alive("child-1"),
                alive("child-2"),
            ],
            kids("husband", "child-1", "child-2") + kids("wife", "child-1", "child-2"),
            [("husband", "wife")],
            [("husband", "wife")],
        ),
        ["husband", "wife"],
    )
    add(
        "simultaneous-2010-with-child",
        family(
            book,
            [
                dead("parent", "2010-04-04"),
                dead("child-1", "2010-04-04"),
                alive("grandchild-1"),
                alive("child-2"),
            ],
            kids("parent", "child-1", "child-2") + kids("child-1", "grandchild-1"),
            simultaneous=[("parent", "child-1")],
        ),
        ["parent", "child-1"],
    )
    add(
        "simultaneous-1975-no-rule",
        family(
            book,
            [
                dead("husband", "1975-04-04", sex="M"),
                dead("wife", "1975-04-04", sex="F"),
                alive("child-1"),
            ],
            kids("husband", "child-1") + kids("wife", "child-1"),
            [("husband", "wife")],
            [("husband", "wife")],
        ),
        ["husband", "wife"],
    )
    # A line of predeceased descendants, `width` children to a generation: the first carries
    # the line down, the rest survive. Shares too small for 64 bits, and the smallest that still
    # fit (5^27 fits, 5^28 does not); then the descent bound itself, where 30 generations is the
    # deepest the descendant reads follow and 31 is refused as descent_too_deep.
    for label, width, depth in (
        ("fifths", 5, 27),
        ("fifths", 5, 28),
        ("halves", 2, 30),
        ("halves", 2, 31),
    ):
        people = [dead("root", "2010-01-01")]
        links: list[tuple[str, str]] = []
        parent = "root"
        for level in range(1, depth + 1):
            line = [f"g{level}-{i}" for i in range(1, width + 1)]
            for i, pid in enumerate(line):
                carries = i == 0 and level < depth
                people.append(dead(pid, f"{1900 + level // 2}-01-01") if carries else alive(pid))
                links.append((pid, parent))
            parent = line[0]
        add(f"{label}-{depth}-generations", family(book, people, links), ["root"])
    return out


def edited_books(book: RuleBook) -> list[tuple[str, RuleBook, bool]]:
    """The real book with one check turned off, to reach the refusals the real rules never do."""
    era = book.era("ga-ocga-53-2-1")
    unchecked = dataclasses.replace(era, person_checked=False, person_problems=("a test edit",))
    surv = book.survivorship[0]
    surv_unchecked = dataclasses.replace(
        surv, person_checked=False, person_problems=("a test edit",)
    )
    surv_unverified = dataclasses.replace(surv, verified=False, problems=("a test edit",))

    def with_era(e: RuleEra) -> RuleBook:
        return dataclasses.replace(book, eras=tuple(e if x.id == e.id else x for x in book.eras))

    return [
        ("era-not-person-checked", with_era(unchecked), False),
        ("era-not-person-checked-development", with_era(unchecked), True),
        (
            "survivorship-not-person-checked",
            dataclasses.replace(book, survivorship=(surv_unchecked,)),
            False,
        ),
        (
            "survivorship-unverified",
            dataclasses.replace(book, survivorship=(surv_unverified,)),
            False,
        ),
    ]


def death_cases() -> list[dict[str, Any]]:
    book = load_rules()
    cases: list[dict[str, Any]] = []
    for path in family_paths():
        raw = load_family(path)
        base = build_graph(raw, book)
        graph = Recording(base.db, base.book, base.development)
        cases.append(
            {
                "family": path.stem,
                "committed": True,
                "deaths": [settle_case(graph, x) for x in raw["deaths"]],
            }
        )
        graph.close()
    for name, graph, deaths in test_families(book):
        cases.append(
            {"family": name, "committed": False, "deaths": [settle_case(graph, x) for x in deaths]}
        )
        graph.close()
    for fid, _what, remote in remote_families():
        raw = remote.raw()
        base = build_graph(raw, book)
        graph = Recording(base.db, base.book, base.development)
        cases.append(
            {
                "family": f"remote-{fid}",
                "committed": False,
                "deaths": [settle_case(graph, x) for x in raw["deaths"]],
            }
        )
        graph.close()
    for name, edited, development in edited_books(book):
        people = [
            dead("husband", "2010-04-04", sex="M"),
            dead("wife", "2010-04-04", sex="F"),
            alive("child-1"),
        ]
        graph = family(
            edited,
            people,
            kids("husband", "child-1") + kids("wife", "child-1"),
            [("husband", "wife")],
            [("husband", "wife")],
            development,
        )
        cases.append(
            {"family": name, "committed": False, "deaths": [settle_case(graph, "husband")]}
        )
        graph.close()
    return cases


def rational_cases() -> dict[str, Any]:
    rng = random.Random(20261202)

    def pick() -> int:
        kind = rng.randrange(5)
        if kind == 0:
            return rng.randint(1, 50)
        if kind == 1:
            return rng.randint(1, 10**6)
        if kind == 2:
            return rng.randint(2**62, 2**63 + 2**61)
        if kind == 3:
            return int(3 ** rng.randint(30, 45))
        return rng.randint(1, 2**100)

    def text(f: Fraction) -> dict[str, str]:
        return {"num": str(f.numerator), "den": str(f.denominator)}

    def fits(f: Fraction) -> bool:
        return f.numerator <= INT64_MAX and f.denominator <= INT64_MAX

    ops = []
    for _ in range(400):
        a = Fraction(pick() * rng.choice((1, 1, 1, -1)), pick())
        b = Fraction(pick(), pick())
        k = rng.randint(1, 97)
        ops.append(
            {
                "a": text(a),
                "b": text(b),
                "k": k,
                "sum": text(a + b),
                "difference": text(a - b),
                "product": text(a * b),
                "a_over_k": text(a / k),
                "compare": (a > b) - (a < b),
                "max": text(max(a, b)),
                "a_fits": fits(a),
                "b_fits": fits(b),
                "sum_fits": fits(a + b),
                "reciprocal_k_plus_1": text(Fraction(1, k + 1)),
            }
        )
    unreduced = []
    for _ in range(100):
        n, d, g = pick(), pick(), rng.randint(1, 10**9)
        f = Fraction(n * g, d * g)
        unreduced.append({"num": str(n * g), "den": str(d * g), "reduced": text(f)})
    wire: list[dict[str, str | None]] = []
    for s in [
        "0",
        "1",
        "-1",
        "007",
        "9223372036854775807",
        "9223372036854775808",
        "1267650600228229401496703205376",
        "",
        " 1",
        "1 ",
        "+1",
        "1.0",
        "1e3",
        "0x10",
        "--1",
        "-",
        "1_000",
        "\u0661\u0662",  # Arabic-Indic digits one, two
        "\uff11",  # fullwidth digit one
        "12a",
        "\n1",
    ]:
        try:
            wire.append({"text": s, "value": str(wire_int(s))})
        except TypeError:
            wire.append({"text": s, "value": None})
    return {"operations": ops, "unreduced": unreduced, "wire_int": wire}


def main(argv: list[str]) -> int:
    out = Path(argv[1])
    check = "--check" in argv[2:]
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    data = {
        "generator": "ios/EveryHeirCore/Tests/Vectors/make_core_vectors.py",
        "engine_sha256": engine_sha256(),
        "rules_sha256": load_rules().sha256,
        "int64_max": str(INT64_MAX),
        "deaths": death_cases(),
        "rationals": rational_cases(),
    }
    text = json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    if check:
        if out.read_text(encoding="utf-8") != text:
            print(f"{out} differs from the engine at {head.stdout.strip()}: regenerate it")
            return 1
        print(f"{out} matches the engine")
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out} ({len(text)} bytes) at {head.stdout.strip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
