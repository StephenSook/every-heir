"""The graph exported out of Neo4j Aura, kept as recorded evidence, rebuilds the committed store's
data. scripts/aura_rebuild.py runs on every CI run from results/aura-export-2026-12-05.json, so the
round trip is checked with no Aura access. Each comparison has a planted change that must fail."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "aura_rebuild.py"
EXPORT = ROOT / "results" / "aura-export-2026-12-05.json"
NOTES = ROOT / "docs" / "relate-notes.md"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("aura_rebuild", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def ar() -> Any:
    return load()


def test_the_recorded_export_is_the_file_aura_downloaded() -> None:
    digest = hashlib.sha256(EXPORT.read_bytes()).hexdigest()
    section = NOTES.read_text(encoding="utf-8").split("## Copied back out of Aura\n", 1)[1]
    assert f"`{digest}`" in section.split("\n## ", 1)[0]
    (row,) = json.loads(EXPORT.read_text(encoding="utf-8"))
    assert (row["node_count"], row["rel_count"]) == (94, 97)
    assert (len(row["nodes"]), len(row["rels"])) == (94, 97)


def test_the_export_rebuilds_the_committed_stores_data(
    ar: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    assert ar.main([]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "PASS: the graph copied out of Aura rebuilds the committed store's data"
    assert "the same 94 nodes and 97 relationships" in out[1]
    assert out[2:] == [
        "holdings on 1920-12-31: 8 rows, the same on both stores",
        "holdings on 1923-01-27: 8 rows, the same on both stores",
    ]


def test_a_changed_export_fails(
    ar: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (row,) = json.loads(EXPORT.read_text(encoding="utf-8"))
    row["nodes"][0]["props"].append({"k": "planted", "t": "STRING NOT NULL", "v": "x"})
    planted = tmp_path / "planted.json"
    planted.write_text(json.dumps([row]), encoding="utf-8")
    assert ar.main([str(planted)]) == 1
    assert capsys.readouterr().out.startswith(
        "FAIL: the Aura export and the committed store hold different graphs"
    )


def test_a_rebuild_that_drops_a_property_fails(
    ar: Any, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    real = ar.create_statement

    def lossy(export: dict[str, Any]) -> str:
        dropped = json.loads(json.dumps(export))
        dropped["nodes"][0]["props"] = dropped["nodes"][0]["props"][:-1]
        text: str = real(dropped)
        return text

    monkeypatch.setattr(ar, "create_statement", lossy)
    assert ar.main([]) == 1
    assert capsys.readouterr().out.startswith(
        "FAIL: the rebuilt store and the committed store hold different graphs"
    )


def test_literals_keep_the_value_types(ar: Any) -> None:
    assert ar.literal("DATE NOT NULL", "1923-01-27") == "date('1923-01-27')"
    assert ar.literal("LIST<NOTHING> NOT NULL", []) == "[]"
    assert ar.literal("LIST<INTEGER NOT NULL> NOT NULL", [1, 2]) == "[1, 2]"
    assert ar.literal("STRING NOT NULL", "O'Neal\n") == "'O\\'Neal\\n'"
    assert ar.literal("BOOLEAN NOT NULL", False) == "false"
    with pytest.raises(ar.Differs):
        ar.literal("FLOAT NOT NULL", 1.5)
