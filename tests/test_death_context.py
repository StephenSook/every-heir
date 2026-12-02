"""death_context.cypher returns every rule-era field the settle reads, equal to the rule book's
values, so a client that reads only the store sees the same era the engine settles under."""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path
from typing import Any

from everyheir import engine
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.rules import RuleEra, load_rules
from test_wire_parity import through_cli, through_mcp

# Rule-book attribute -> death_context key.
ERA_FIELDS = {
    "id": "id",
    "title": "title",
    "start": "start",
    "end": "end_before",
    "verified": "verified",
    "problems": "problems",
    "person_checked": "person_checked",
    "person_problems": "person_problems",
    "gap_code": "gap_code",
    "gap_reason": "gap_reason",
    "descendants": "descendants",
}
SPOUSE_FIELDS = {
    "mode": "spouse_mode",
    "floor_num": "floor_num",
    "floor_den": "floor_den",
    "requires_election": "requires_election",
    "applies_to": "applies_to",
    "unsettled_line_counts": "unsettled_line_counts",
}
QUOTE_FIELDS = ("id", "text", "url", "sha256", "file")


def plain(value: Any) -> Any:
    return list(value) if isinstance(value, tuple) else value


def expected(era: RuleEra) -> dict[str, Any]:
    row = {key: plain(getattr(era, attr)) for attr, key in ERA_FIELDS.items()}
    for attr, key in SPOUSE_FIELDS.items():
        row[key] = plain(getattr(era.spouse, attr)) if era.spouse is not None else None
    if era.spouse is None:
        row["unsettled_line_counts"] = []
    row["quotes"] = sorted(
        ({f: getattr(q, f) for f in QUOTE_FIELDS} for q in era.quotes), key=lambda q: q["id"]
    )
    return row


def test_death_context_returns_every_era_field_equal_to_the_rule_book() -> None:
    book = load_rules()
    g = Graph.new(development=True)
    for n, era in enumerate(book.eras):
        g.add_person(f"x{n}", "decedent", died=(era.start, era.start))
    for n, era in enumerate(book.eras):
        (ctx,) = g.query(query("death_context"), x=f"x{n}")
        (found,) = ctx["eras"]
        found["quotes"] = sorted(found["quotes"], key=lambda q: q["id"])
        assert found == expected(era), era.id


def test_the_engine_reads_no_era_field_the_store_does_not_return() -> None:
    source = inspect.getsource(engine)
    era_reads = set(re.findall(r"\bera\.(\w+)", source)) - {"spouse", "quotes"}
    spouse_reads = set(re.findall(r"\bera\.spouse\.(\w+)", source))
    spouse_reads |= set(re.findall(r"\brule\.(\w+)", inspect.getsource(engine.check_family)))
    quote_reads = set(re.findall(r"quotes\[[^\]]+\]\.(\w+)", source))
    assert {"gap_code", "person_problems", "title"} <= era_reads
    assert {"floor_num", "unsettled_line_counts"} <= spouse_reads
    assert {"text", "url"} <= quote_reads
    assert era_reads <= ERA_FIELDS.keys()
    assert spouse_reads <= SPOUSE_FIELDS.keys()
    assert quote_reads <= set(QUOTE_FIELDS)


def wire(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rows as JSON carries them, with each era's quotes in id order."""
    out: list[dict[str, Any]] = json.loads(json.dumps(rows, default=str))
    for row in out:
        for era in row["eras"]:
            era["quotes"] = sorted(era["quotes"], key=lambda q: q["id"])
    return out


def test_death_context_reads_the_same_through_the_cli_and_mcp(tmp_path: Path) -> None:
    book = load_rules()
    path = tmp_path / "store"
    g = Graph.new(path=path, development=True)
    for n, era in enumerate(book.eras):
        g.add_person(f"x{n}", "decedent", died=(era.start, era.start))
    g.flush()
    g.close()
    g = Graph.open(path)
    try:
        python = {
            f"x{n}": wire(g.query(query("death_context"), x=f"x{n}")) for n in range(len(book.eras))
        }
    finally:
        g.close()
    assert len(python) == len(book.eras) >= 6
    assert all(len(rows) == 1 and len(rows[0]["eras"]) == 1 for rows in python.values())
    for x, rows in python.items():
        assert wire(through_cli(path, "death_context", {"x": x})) == rows, x
    for x in ("x0", f"x{len(book.eras) - 1}"):
        assert wire(through_mcp(path, "death_context", {"x": x})) == python[x], x
