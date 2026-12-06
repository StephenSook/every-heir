"""The README's sentence on who encoded the court cases rests on each family file's encoded_by.
scripts/write_readme_results.py stops unless every file names its set and that set's encoder,
the held-out files number as many as the sentence says, and it never opens the answer file."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

from everyheir.rules import REPO_ROOT


def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "write_readme_results", REPO_ROOT / "scripts" / "write_readme_results.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


WRITER = script()


def tree(tmp_path: Path, families: dict[str, object]) -> Path:
    folder = tmp_path / "families"
    folder.mkdir()
    for name, body in families.items():
        (folder / name).write_text(json.dumps(body), encoding="utf-8")
    # An answer file that can't be read as a family: opening it would fail the run.
    (folder / "held-out-answers.json").write_text("not json", encoding="utf-8")
    return tmp_path


HELD = {"set": "held-out", "encoded_by": "held-out agent"}
DEV = {"id": "reed-v-norman", "set": "development", "encoded_by": "builder session"}


def test_the_repos_families_pass() -> None:
    WRITER.encoders(8)


def test_matching_files_pass_and_the_answer_file_is_never_opened(tmp_path: Path) -> None:
    WRITER.encoders(2, tree(tmp_path, {"a.json": HELD, "b.json": HELD, "c.json": DEV}))


@pytest.mark.parametrize(
    "families",
    [
        {},
        {"a.json": {}, "c.json": DEV},
        {"a.json": HELD, "c.json": {"set": "development", "encoded_by": "someone"}},
        {"a.json": HELD, "b.json": HELD, "c.json": DEV},
        {"a.json": HELD, "b.json": HELD},
        # The sentence names Reed v. Norman as the development case, so another case labelled
        # development, or a second one, stops it.
        {"a.json": HELD, "c.json": {**DEV, "id": "gigger-v-white"}},
        {"a.json": HELD, "c.json": DEV, "d.json": DEV},
    ],
)
def test_a_tree_the_sentence_doesnt_describe_stops(
    tmp_path: Path, families: dict[str, object]
) -> None:
    with pytest.raises(ValueError):
        WRITER.encoders(1, tree(tmp_path, families))


def test_a_linked_family_file_is_refused_unread(tmp_path: Path) -> None:
    root = tree(tmp_path, {"a.json": HELD, "c.json": DEV})
    (root / "families" / "z.json").symlink_to(root / "families" / "held-out-answers.json")
    with pytest.raises(ValueError, match="is a link"):
        WRITER.encoders(1, root)


def test_the_split_row_stops_unless_every_family_matched() -> None:
    """The row says the families settled the same or refused the same way, which a partial
    match can't say."""
    facts, runs, scoring = WRITER.load()
    assert "1,000 of 1,000 matched" in WRITER.render_block(facts, runs, scoring)
    short = {**facts, "split_check.matched": {**facts["split_check.matched"], "value": 999}}
    with pytest.raises(ValueError, match="not every one did"):
        WRITER.render_block(short, runs, scoring)
