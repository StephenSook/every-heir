"""Graph.new takes a folder or a single-file .rl store, and both keep the ontology in-band, so
any later open (the CLI, MCP, the page, the phones) enforces it with no environment variable."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from everyheir.engine import Graph, StorePathError

READ_BACK = (
    "import relate, sys\n"
    "db = relate.Database(sys.argv[1], read_only=True)\n"
    "print(db.execute('SHOW CONSTRAINTS YIELD name RETURN count(*) AS n').data[0]['n'])\n"
    "print(db.execute('MATCH (p:Person) RETURN p.id AS id ORDER BY id').data)\n"
)


def read_back(path: Path) -> list[str]:
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"}
    run = subprocess.run(
        [sys.executable, "-I", "-c", READ_BACK, str(path)],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    return run.stdout.splitlines()


def test_a_new_rl_path_makes_one_file_with_the_ontology_in_band(tmp_path: Path) -> None:
    target = tmp_path / "deep" / "family.rl"
    graph = Graph.new(path=target)
    assert graph.applied is not None and graph.applied["constraintsCreated"] == 100
    graph.add_person("p", "someone", alive_on=None)
    graph.flush()
    graph.close()
    assert target.is_file()
    assert sorted(p.name for p in target.parent.iterdir()) == ["family.rl"]
    assert read_back(target) == ["100", "[{'id': 'p'}]"]


def test_an_existing_store_of_either_kind_is_refused_by_name(tmp_path: Path) -> None:
    """Graph.new makes a new store; it loads the rule eras, which an existing store already
    holds. Graph.open reads an existing one."""
    for target in (tmp_path / "family.rl", tmp_path / "store"):
        Graph.new(path=target).close()
        with pytest.raises(StorePathError, match=f"{target.name} already holds a store"):
            Graph.new(path=target)


def test_a_folder_named_rl_is_refused_by_name(tmp_path: Path) -> None:
    folder = tmp_path / "family.rl"
    folder.mkdir()
    with pytest.raises(StorePathError, match=r"family\.rl is a folder"):
        Graph.new(path=folder)


def test_a_folder_path_still_makes_a_folder_store(tmp_path: Path) -> None:
    graph = Graph.new(path=tmp_path / "store")
    graph.add_person("p", "someone", alive_on=None)
    graph.flush()
    graph.close()
    assert (tmp_path / "store" / "manifest.json").is_file()
    assert read_back(tmp_path / "store") == ["100", "[{'id': 'p'}]"]
