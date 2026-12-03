"""eval/RUN-COMMANDS.md gives the two registered run commands with labels that don't collide,
beside eval/PREREG.md, which stays as registered. FACTS points to it from the full run's source."""

from __future__ import annotations

import json
import re

import pytest

from everyheir import cli
from everyheir.modeltest import records
from everyheir.rules import REPO_ROOT

NOTE = REPO_ROOT / "eval" / "RUN-COMMANDS.md"


def blocks() -> list[list[str]]:
    text = NOTE.read_text(encoding="utf-8")
    return [b.strip().splitlines() for b in re.findall(r"(?ms)^```bash\n(.*?)^```$", text)]


def test_the_first_block_is_what_prereg_registers() -> None:
    registered, _ = blocks()
    prereg = (REPO_ROOT / "eval" / "PREREG.md").read_text(encoding="utf-8")
    assert len(registered) == 2
    for command in registered:
        assert f"`{command}`" in prereg, command


def test_the_second_block_adds_only_a_label_and_the_labels_differ() -> None:
    registered, labelled = blocks()
    assert labelled[0] == registered[0]
    head, label = labelled[1].split(" --label ")
    assert head == registered[1]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}-full", label)
    folder = REPO_ROOT / records.RECORDS / label
    summary = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    assert (summary["runs_per_case"], summary["max_usd"]) == (5, 40.0)
    pilot = json.loads((REPO_ROOT / records.RECORDS / label[:10] / "summary.json").read_text())
    assert (pilot["runs_per_case"], pilot["max_usd"]) == (1, 10.0)


def test_the_cli_takes_a_label(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as done:
        cli.main(["model-test", "--help"])
    assert done.value.code == 0
    assert "--label" in capsys.readouterr().out


def test_facts_points_to_the_note() -> None:
    facts = json.loads((REPO_ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    full = [f for k, f in facts.items() if k.startswith("model_test.full.")]
    assert full and all("eval/RUN-COMMANDS.md" in f["source"] for f in full)


def test_the_note_and_the_check_say_what_git_cant_see() -> None:
    """--check binds the inputs git holds at every commit that changed a record set. A run on
    code edited and put back before the commit leaves nothing in git, and both places say so."""
    note = " ".join(NOTE.read_text(encoding="utf-8").split())
    assert "at every commit that recorded, rewrote or moved a record set" in note
    assert "not what ran in memory" in note
    doc = " ".join((records.input_problems.__doc__ or "").split())
    assert "not what ran in memory" in doc
    assert "reverted before the commit, or never committed" in doc


def test_the_note_says_the_whole_check_runs_against_the_registration_commit() -> None:
    note = " ".join(NOTE.read_text(encoding="utf-8").split())
    assert "The whole check runs against the registration commit." in note
    assert "can't fail the registered runs" in note
    doc = " ".join((records.check_at_registration.__doc__ or "").split())
    assert "come from that tree's own code" in doc
