"""`model-test --check` ties every record set to one of the two run commands eval/PREREG.md
registers: the pilot (`--runs 1 --max-usd 10`) and the full run (`--runs 5 --max-usd 40`). A
record set whose runs per case or dollar cap matches neither, or a second record set for a
command already used, is a problem, however consistent its own summary is."""

from __future__ import annotations

import json
from typing import Any

import pytest

from everyheir.modeltest import cases, records
from everyheir.rules import REPO_ROOT, load_rules

FOLDERS = ("2026-12-02", "2026-12-02-full")


def summary(folder: str) -> dict[str, Any]:
    path = REPO_ROOT / records.RECORDS / folder / "summary.json"
    found: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return found


def test_prereg_registers_exactly_the_pilot_and_the_full_run() -> None:
    assert records.registered_commands(REPO_ROOT) == ((1, 10.0), (5, 40.0))


def test_the_committed_record_sets_match_their_registered_commands() -> None:
    docs = {f"{records.RECORDS}/{f}": summary(f) for f in FOLDERS}
    assert records.command_problems(docs, records.registered_commands(REPO_ROOT)) == []


@pytest.mark.parametrize(
    ("per", "usd", "why"),
    [
        (2, 10.0, "is not one of the run commands"),
        (5, 10.0, "is not one of the run commands"),
        (1, 40.0, "is not one of the run commands"),
    ],
)
def test_a_record_set_off_the_registered_commands_is_a_problem(
    per: int, usd: float, why: str
) -> None:
    doc = summary("2026-12-02") | {"runs_per_case": per, "max_usd": usd}
    found = records.command_problems({"eval/records/x": doc}, ((1, 10.0), (5, 40.0)))
    assert len(found) == 1 and why in found[0] and "eval/records/x" in found[0]


def test_a_second_record_set_for_the_same_command_is_a_problem() -> None:
    docs = {
        "eval/records/a": summary("2026-12-02-full"),
        "eval/records/b": summary("2026-12-02-full"),
    }
    found = records.command_problems(docs, ((1, 10.0), (5, 40.0)))
    assert found == ["eval/records/b: a second record set for --runs 5 --max-usd 40"]


def test_both_arms_must_have_run() -> None:
    doc = summary("2026-12-02") | {"arms": ["B"]}
    found = records.command_problems({"eval/records/x": doc}, ((1, 10.0), (5, 40.0)))
    assert found == ["eval/records/x: ran arms ['B'], not ['A', 'B']"]


def test_the_message_names_the_command_the_record_ran() -> None:
    doc = summary("2026-12-02") | {"runs_per_case": 2}
    found = records.command_problems(
        {"eval/records/x": doc}, records.registered_commands(REPO_ROOT)
    )
    assert found and "--runs 2 --max-usd 10" in found[0]


def test_check_runs_the_command_test(monkeypatch: pytest.MonkeyPatch) -> None:
    """The check itself, not only the helper: with the pilot's command taken out of the
    registration, `records.check` reports the pilot's record set."""
    book = load_rules(REPO_ROOT)
    listed = cases.case_list(REPO_ROOT, book)
    problems, _ = records.check(REPO_ROOT, listed, book)
    assert problems == []
    monkeypatch.setattr(records, "registered_commands", lambda root: ((5, 40.0),))
    problems, _ = records.check(REPO_ROOT, listed, book)
    assert problems == [
        "eval/records/2026-12-02: ran --runs 1 --max-usd 10, which is not one of the run"
        " commands eval/PREREG.md registers"
    ]
