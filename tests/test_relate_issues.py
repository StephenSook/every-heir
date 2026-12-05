"""The count of issues I filed on Relate is checked against the list `gh issue list` printed,
never typed by hand: a new issue, a changed state or a stale count word fails."""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "relate_issues", ROOT / "scripts" / "relate_issues.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ri = load_module()


def docs() -> tuple[dict[str, Any], str, str]:
    return (
        ri.load(),
        (ROOT / "docs" / "relate-notes.md").read_text(encoding="utf-8"),
        (ROOT / "README.md").read_text(encoding="utf-8"),
    )


def test_the_docs_match_the_saved_list() -> None:
    snapshot, notes, readme = docs()
    assert ri.problems(snapshot, notes, readme) == []
    assert 1329 in [i["number"] for i in snapshot["issues"]]
    run = subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts" / "relate_issues.py")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr


def test_a_new_issue_on_github_fails_until_the_docs_list_it() -> None:
    snapshot, notes, readme = docs()
    more = copy.deepcopy(snapshot)
    more["issues"].append({"number": 9999, "title": "x", "state": "OPEN", "state_reason": ""})
    found = ri.problems(more, notes, readme)
    assert any("GitHub lists" in p for p in found)
    total = len(more["issues"])
    assert any(f"the {ri.word(total)} issues I filed on Relate" in p for p in found)


def test_an_issue_merged_on_github_but_open_in_the_docs_fails() -> None:
    snapshot, notes, readme = docs()
    moved = copy.deepcopy(snapshot)
    first_open = next(i for i in moved["issues"] if i["state"] == "OPEN")
    first_open.update(state="CLOSED", state_reason="COMPLETED")
    found = ri.problems(moved, notes, readme)
    assert any(f"#{first_open['number']} says 'Open'" in p for p in found)
    assert any("are merged upstream." in p for p in found)


def test_an_issue_closed_as_not_planned_is_not_counted_as_merged() -> None:
    snapshot, notes, readme = docs()
    dropped = copy.deepcopy(snapshot)
    first_open = next(i for i in dropped["issues"] if i["state"] == "OPEN")
    first_open.update(state="CLOSED", state_reason="NOT_PLANNED")
    assert any("not open or merged" in p for p in ri.problems(dropped, notes, readme))


def test_a_stale_count_word_fails() -> None:
    snapshot, notes, readme = docs()
    total = len(snapshot["issues"])
    stale = readme.replace(f"the {ri.word(total)} issues", f"the {ri.word(total - 1)} issues", 1)
    assert stale != readme
    assert any("the README must say" in p for p in ri.problems(snapshot, notes, stale))


def test_live_mode_compares_the_saved_list_with_github(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    snapshot = ri.load()
    printed = [
        {
            "number": i["number"],
            "title": i["title"],
            "state": i["state"],
            "stateReason": i["state_reason"],
        }
        for i in snapshot["issues"]
    ]

    def gh(command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        assert command == ri.COMMAND
        return subprocess.CompletedProcess(command, 0, json.dumps(printed), "")

    monkeypatch.setattr(ri.subprocess, "run", gh)
    assert ri.main(["--live"]) == 0
    printed.append({"number": 9999, "title": "x", "state": "OPEN", "stateReason": ""})
    assert ri.main(["--live"]) == 1
    assert "GitHub now lists" in capsys.readouterr().err


def test_the_saved_list_came_from_the_command() -> None:
    doc = json.loads((ROOT / "docs" / "relate-issues.json").read_text(encoding="utf-8"))
    assert doc["command"] == " ".join(ri.COMMAND)
    assert [i["number"] for i in doc["issues"]] == sorted(i["number"] for i in doc["issues"])
