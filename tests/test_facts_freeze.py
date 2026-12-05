"""Check the facts freeze against small Git repos and the committed fact sheet."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
FACTS = "facts/FACTS.json"
FREEZE = "facts/FREEZE.json"
FIGURES = "court.sealed.figures"
VALUES = {FIGURES: 9, "court.sealed.commit": "2da54fc", "flat.garcía.owner": "1/2"}

spec = importlib.util.spec_from_file_location("facts_freeze", ROOT / "scripts/facts_freeze.py")
assert spec and spec.loader
freeze = importlib.util.module_from_spec(spec)
spec.loader.exec_module(freeze)


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def commit(root: Path, path: str, message: str) -> None:
    git(root, "add", "--", path)
    git(
        root,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        message,
    )


def read_json(root: Path, path: str) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads((root / path).read_text(encoding="utf-8"))
    return doc


def write_json(root: Path, path: str, doc: dict[str, Any]) -> None:
    (root / path).write_text(json.dumps(doc, ensure_ascii=False) + "\n", encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    (tmp_path / "facts").mkdir()
    write_json(
        tmp_path,
        FACTS,
        {
            "note": "Built for the test",
            "built_at_commit": "a" * 40,
            "built_on": "2026-12-04",
            "facts": {
                key: {"value": value, "tag": "MEASURED", "what": "test fact", "source": "test run"}
                for key, value in VALUES.items()
            },
        },
    )
    commit(tmp_path, FACTS, "Add facts")
    return tmp_path


@pytest.fixture
def frozen_repo(repo: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    assert freeze.record(root=repo) == 0
    capsys.readouterr()
    return repo


def test_check_passes_after_record_and_freeze_commit(
    frozen_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    commit(frozen_repo, FREEZE, "Freeze facts")
    parent = git(frozen_repo, "rev-parse", "HEAD^")
    assert freeze.check(root=frozen_repo) == 0
    assert (
        capsys.readouterr().out
        == f"facts: frozen at {parent[:7]}, {len(VALUES)} values unchanged\n"
    )


def test_changed_value_fails_and_names_both_values(
    frozen_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = read_json(frozen_repo, FACTS)
    doc["facts"][FIGURES]["value"] = 12
    write_json(frozen_repo, FACTS, doc)
    assert freeze.check(root=frozen_repo) == 1
    assert capsys.readouterr().out.splitlines() == [
        "facts: FAIL",
        f"changed {FIGURES}: frozen 9, current 12",
    ]


def test_provenance_and_fact_metadata_changes_pass(frozen_repo: Path) -> None:
    doc = read_json(frozen_repo, FACTS)
    doc.update(note="Rebuilt", built_at_commit="b" * 40, built_on="2026-12-05")
    doc["facts"][FIGURES].update(tag="SOURCED", what="new description", source="new source")
    write_json(frozen_repo, FACTS, doc)
    commit(frozen_repo, FACTS, "Rebuild facts")
    assert freeze.check(root=frozen_repo) == 0


def test_removed_key_fails_and_is_named(
    frozen_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = read_json(frozen_repo, FACTS)
    doc["facts"].pop(FIGURES)
    write_json(frozen_repo, FACTS, doc)
    assert freeze.check(root=frozen_repo) == 1
    assert f"removed {FIGURES}: frozen 9" in capsys.readouterr().out.splitlines()


def test_added_key_fails_and_is_named(
    frozen_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = read_json(frozen_repo, FACTS)
    key = "court.sealed.extra"
    doc["facts"][key] = {**doc["facts"][FIGURES], "value": 4}
    write_json(frozen_repo, FACTS, doc)
    assert freeze.check(root=frozen_repo) == 1
    assert capsys.readouterr().out.splitlines() == ["facts: FAIL", f"added {key}: current 4"]


def test_empty_facts_fail_check(frozen_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    doc = read_json(frozen_repo, FACTS)
    doc["facts"] = {}
    write_json(frozen_repo, FACTS, doc)
    assert freeze.check(root=frozen_repo) == 1
    lines = capsys.readouterr().out.splitlines()
    assert f"{FACTS} has zero fact keys" in lines
    assert sum(line.startswith("removed ") for line in lines) == len(VALUES)


def test_fewer_facts_than_recorded_fail_the_count_floor(
    frozen_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = read_json(frozen_repo, FACTS)
    doc["facts"] = {FIGURES: doc["facts"][FIGURES]}
    write_json(frozen_repo, FACTS, doc)
    assert freeze.check(root=frozen_repo) == 1
    assert "fewer keys than recorded (1 < 3)" in capsys.readouterr().out


def test_hand_edited_frozen_value_fails_checksum(
    frozen_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = read_json(frozen_repo, FREEZE)
    doc["values"][FIGURES] = 12
    write_json(frozen_repo, FREEZE, doc)
    assert freeze.check(root=frozen_repo) == 1
    assert "values_sha256 does not match" in capsys.readouterr().out


def test_hand_edited_frozen_key_count_fails(
    frozen_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = read_json(frozen_repo, FREEZE)
    doc["keys"] += 1
    write_json(frozen_repo, FREEZE, doc)
    assert freeze.check(root=frozen_repo) == 1
    assert "keys does not match" in capsys.readouterr().out


def test_freeze_naming_commit_with_other_values_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other_commit = git(repo, "rev-parse", "HEAD")
    doc = read_json(repo, FACTS)
    doc["facts"][FIGURES]["value"] = 12
    write_json(repo, FACTS, doc)
    commit(repo, FACTS, "Change a fact")
    assert freeze.record(root=repo) == 0
    capsys.readouterr()
    recorded = read_json(repo, FREEZE)
    recorded["froze"] = other_commit
    write_json(repo, FREEZE, recorded)
    assert freeze.check(root=repo) == 1
    assert capsys.readouterr().out.splitlines() == [
        "facts: FAIL",
        f"{other_commit}:{FACTS} values do not match the frozen values",
    ]


def test_freeze_naming_missing_commit_fails(
    frozen_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = read_json(frozen_repo, FREEZE)
    doc["froze"] = "a" * 40
    write_json(frozen_repo, FREEZE, doc)
    assert freeze.check(root=frozen_repo) == 1
    assert "Git history is shallow or the commit is missing" in capsys.readouterr().out


def test_missing_freeze_passes_one_second_before_deadline(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert freeze.main(["--check", "--root", str(repo), "--now", "2026-12-08T14:59:59Z"]) == 0
    assert capsys.readouterr().out == "facts: not frozen yet (freeze due 2026-12-08T15:00Z)\n"


def test_missing_freeze_fails_at_deadline(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert freeze.main(["--check", "--root", str(repo), "--now", "2026-12-08T15:00:00Z"]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "facts: FAIL",
        f"{FREEZE} is missing (freeze due 2026-12-08T15:00Z)",
    ]


@pytest.mark.parametrize("staged", [False, True], ids=["unstaged", "staged"])
def test_record_refuses_facts_that_differ_from_head(
    repo: Path, capsys: pytest.CaptureFixture[str], staged: bool
) -> None:
    doc = read_json(repo, FACTS)
    doc["built_on"] = "2026-12-05"
    write_json(repo, FACTS, doc)
    if staged:
        git(repo, "add", "--", FACTS)
    assert freeze.record(root=repo) == 1
    assert capsys.readouterr().out.splitlines() == ["facts: FAIL", f"{FACTS} differs from HEAD"]
    assert not (repo / FREEZE).exists()


def test_record_refuses_empty_committed_facts(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    doc = read_json(repo, FACTS)
    doc["facts"] = {}
    write_json(repo, FACTS, doc)
    commit(repo, FACTS, "Empty facts")
    assert freeze.record(root=repo) == 1
    assert capsys.readouterr().out.splitlines() == ["facts: FAIL", f"{FACTS} has zero fact keys"]
    assert not (repo / FREEZE).exists()


def test_record_writes_full_head_key_count_and_canonical_checksum(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert freeze.main(["--record", "--root", str(repo)]) == 0
    doc = read_json(repo, FREEZE)
    head = git(repo, "rev-parse", "HEAD")
    assert len(head) == 40
    assert doc["froze"] == head
    assert doc["keys"] == len(VALUES)
    assert doc["values"] == VALUES
    canonical = json.dumps(VALUES, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert doc["values_sha256"] == hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    assert (repo / FREEZE).read_text(encoding="utf-8") == (
        json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    )
    assert capsys.readouterr().out == f"facts: recorded at {head}, {len(VALUES)} values\n"
    assert freeze.check(root=repo) == 0


def test_real_repository_passes_check() -> None:
    assert freeze.main(["--check", "--now", "2026-12-07T00:00:00Z"]) == 0


def test_record_and_check_work_on_the_real_facts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The T7 record runs on the real fact sheet, so every value in it must be one the freeze
    takes. A copy of facts/FACTS.json records, checks, and fails on a changed value."""
    git(tmp_path, "init", "-q")
    (tmp_path / "facts").mkdir()
    (tmp_path / FACTS).write_bytes((ROOT / FACTS).read_bytes())
    commit(tmp_path, FACTS, "Add the real facts")
    real = read_json(tmp_path, FACTS)["facts"]
    assert len(real) > 100
    assert freeze.record(root=tmp_path) == 0
    assert freeze.check(root=tmp_path) == 0
    assert read_json(tmp_path, FREEZE)["keys"] == len(real)
    doc = read_json(tmp_path, FACTS)
    doc["facts"][FIGURES]["value"] = 999
    write_json(tmp_path, FACTS, doc)
    capsys.readouterr()
    assert freeze.check(root=tmp_path) == 1
    assert f"changed {FIGURES}: frozen {real[FIGURES]['value']!r}, current 999" in (
        capsys.readouterr().out
    )
