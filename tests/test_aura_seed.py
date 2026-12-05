"""scripts/aura_seed.cypher is the court store's data as one Cypher statement, for loading into
an Aura instance through its Query tool when push can't reach it. Loaded into an empty store,
it must give the committed store's nodes, relationships, property types and holdings rows."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import relate

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "write_aura_seed.py"
SEED = ROOT / "scripts" / "aura_seed.cypher"
STORE = ROOT / "data" / "every-heir.rl"
HOLDINGS = (ROOT / "cypher" / "holdings.cypher").read_text(encoding="utf-8")


def load() -> Any:
    spec = importlib.util.spec_from_file_location("write_aura_seed", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def ws() -> Any:
    return load()


def snapshot(db: relate.Database) -> tuple[dict[Any, Any], dict[Any, Any]]:
    nodes = {
        (row["labels"][0], row["props"]["id"]): row["props"]
        for row in db.execute("MATCH (n) RETURN labels(n) AS labels, properties(n) AS props").data
    }
    rels = {
        (row["t"], row["a"], row["b"]): row["props"]
        for row in db.execute(
            "MATCH (a)-[r]->(b) RETURN type(r) AS t, a.id AS a, b.id AS b, properties(r) AS props"
        ).data
    }
    return nodes, rels


def holdings(db: relate.Database, as_of: str) -> list[str]:
    rows = db.execute(HOLDINGS, {"tract": "reed-premises", "as_of": as_of}).data
    return sorted(repr(sorted(row.items())) for row in rows)


def test_the_committed_seed_is_what_a_fresh_write_gives(ws: Any) -> None:
    assert SEED.read_text(encoding="utf-8") == ws.render()


def test_the_seed_loads_as_the_same_data_and_a_second_run_changes_nothing(tmp_path: Path) -> None:
    committed = relate.Database(str(STORE), read_only=True)
    loaded = relate.Database(str(tmp_path / "seeded.rl"))
    try:
        text = SEED.read_text(encoding="utf-8")
        loaded.execute(text)
        want = snapshot(committed)
        assert len(want[0]) == 94 and len(want[1]) == 97
        assert snapshot(loaded) == want
        loaded.execute(text)
        assert snapshot(loaded) == want
        for as_of in ("1920-12-31", "1923-01-27"):
            assert holdings(loaded, as_of) == holdings(committed, as_of)
        reed = loaded.execute(
            "MATCH (p:Person {id: 'jc-reed'}) RETURN valueType(p.alive_on) AS t"
        ).data
        assert reed == [{"t": "DATE NOT NULL"}]
    finally:
        loaded.close()
        committed.close()


def test_literals_keep_their_types(ws: Any) -> None:
    assert ws.literal(date(1923, 1, 27)) == "date('1923-01-27')"
    assert ws.literal("O'Neal \\ 2\n") == "'O\\'Neal \\\\ 2\\n'"
    assert ws.literal([]) == "[]"
    assert ws.literal([1, 2]) == "[1, 2]"
    assert ws.literal(True) == "true"
    with pytest.raises(ValueError):
        ws.literal(1.5)
