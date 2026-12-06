"""scripts/record_person_check.py refuses quote ids its era doesn't hold, by name and before it
writes. An unknown id once stopped it with a KeyError traceback, and an empty list was recorded
as a check of no quotes. The script runs here against a copy of the rules, never the repo's."""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path
from types import ModuleType

import pytest

from everyheir.rules import REPO_ROOT

RULES = REPO_ROOT / "rules" / "georgia.json"
ERA = json.loads(RULES.read_text(encoding="utf-8"))["eras"][-1]


def script(rules: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "record_person_check", REPO_ROOT / "scripts" / "record_person_check.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    setattr(module, "RULES", rules)  # noqa: B010
    return module


def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, quotes: str) -> tuple[Path, ModuleType]:
    copy = tmp_path / "georgia.json"
    shutil.copyfile(RULES, copy)
    args = ["--era", ERA["id"], "--by", "t", "--words", "w", "--method", "m"]
    monkeypatch.setattr("sys.argv", ["x", *args, "--date", "2026-01-01", "--quotes", quotes])
    return copy, script(copy)


@pytest.mark.parametrize(
    ("quotes", "said"),
    [
        (f"{ERA['quotes'][0]['id']},nope", f"no quote nope in {ERA['id']}"),
        (",", "give at least one quote id"),
        (f"{ERA['quotes'][0]['id']},{ERA['quotes'][0]['id']}", "give each quote id once"),
    ],
)
def test_unknown_or_missing_quote_ids_are_refused_and_nothing_is_written(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    quotes: str,
    said: str,
) -> None:
    repo_rules = RULES.read_bytes()
    copy, module = run(tmp_path, monkeypatch, quotes)
    with pytest.raises(SystemExit) as stopped:
        module.main()
    assert stopped.value.code == 2
    assert said in capsys.readouterr().err
    assert copy.read_bytes() == repo_rules
    assert RULES.read_bytes() == repo_rules


def test_known_quote_ids_are_recorded_in_the_copy_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The control: the same run with a real id writes, to the copy and nowhere else."""
    repo_rules = RULES.read_bytes()
    copy, module = run(tmp_path, monkeypatch, ERA["quotes"][0]["id"])
    assert module.main() == 0
    eras = json.loads(copy.read_text(encoding="utf-8"))["eras"]
    era = next(e for e in eras if e["id"] == ERA["id"])
    assert era["person_checks"][-1]["quotes"] == [ERA["quotes"][0]["id"]]
    assert RULES.read_bytes() == repo_rules
