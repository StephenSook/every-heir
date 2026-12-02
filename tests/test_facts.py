"""The fact sheet: every number a public surface may print, recomputed from a real run."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from everyheir import cli, sealed, store

ROOT = Path(__file__).resolve().parents[1]


def load_make_facts() -> Any:
    spec = importlib.util.spec_from_file_location("make_facts", ROOT / "scripts" / "make_facts.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def mf() -> Any:
    return load_make_facts()


@pytest.fixture(scope="module")
def fresh(mf: Any) -> dict[str, Any]:
    facts: dict[str, Any] = mf.collect(ROOT)
    return facts


def test_every_fact_is_tagged_sourced_and_described(mf: Any, fresh: dict[str, Any]) -> None:
    assert len(fresh) >= 20
    for key, fact in fresh.items():
        assert fact.tag in mf.TAGS, key
        assert fact.source.strip(), key
        assert fact.what.strip(), key
        assert isinstance(fact.value, int | str), key


def test_the_smoke_run_and_the_model_test_stay_out(fresh: dict[str, Any]) -> None:
    """The smoke run's figures are fixtures, and the model test has no result yet."""
    assert not [k for k in fresh if k.startswith("model")]
    assert not [k for k, f in fresh.items() if "eval/" in f.source]


def test_the_sealed_figures_match_what_check_opinions_prints(fresh: dict[str, Any]) -> None:
    found = sealed.recompute(ROOT)
    printed = "\n".join(cli.sealed_lines(found, sealed.PIN))
    s = fresh
    assert (
        f"{s['court.sealed.matched'].value} of {s['court.sealed.figures'].value} court-decided"
        f" figures matched, {s['court.sealed.mismatched'].value} mismatched,"
        f" {s['court.sealed.refused'].value} refused"
    ) in printed
    assert s["court.sealed.commit"].value == sealed.PIN.commit
    by_kind = s["court.sealed.matched_court_own"].value + s["court.sealed.matched_claim"].value
    assert by_kind == s["court.sealed.matched"].value
    # A refused figure can carry two reasons, so the reasons can add up to more.
    reasons = [v for k, v in s.items() if k.startswith("court.sealed.refused.")]
    assert reasons
    assert all(0 < f.value <= s["court.sealed.refused"].value for f in reasons)
    for fact in reasons:
        assert f"{fact.key.rsplit('.', 1)[1]}: {fact.value}" in printed


def test_the_graph_figures_are_what_the_committed_store_holds(fresh: dict[str, Any]) -> None:
    held = store.counts(ROOT / "data" / "every-heir.rl")
    assert fresh["graph.nodes"].value == held["nodes"]
    assert fresh["graph.relationships"].value == held["relationships"]
    assert fresh["graph.relationship_types"].value == len(held["types"])


def test_the_reed_figures_come_from_the_store(fresh: dict[str, Any]) -> None:
    assert fresh["reed.owners"].value == 8
    assert fresh["reed.smallest_share"].value == "1/40"
    assert fresh["reed.two_line_share"].value == "5/8"
    assert fresh["reed.two_line_paths"].value == 2
    assert fresh["reed.court_total"].value == "3/8"


def test_the_footprint_fact_is_the_scripts_count(fresh: dict[str, Any]) -> None:
    done = subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts" / "relate_footprint.py")],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=True,
    )
    assert f"{fresh['relate.capability_families'].value} of 24 " in done.stdout


def test_the_committed_sheet_is_fresh(mf: Any) -> None:
    assert mf.check(ROOT) == []


def sheet_copy(tmp_path: Path) -> tuple[Path, Path]:
    facts = tmp_path / "FACTS.json"
    sheet = tmp_path / "FACTS.md"
    facts.write_bytes((ROOT / "facts" / "FACTS.json").read_bytes())
    sheet.write_bytes((ROOT / "docs" / "FACTS.md").read_bytes())
    return facts, sheet


def test_a_planted_wrong_number_fails_the_check(mf: Any, tmp_path: Path) -> None:
    facts, sheet = sheet_copy(tmp_path)
    doc = json.loads(facts.read_text(encoding="utf-8"))
    doc["facts"]["court.sealed.matched"]["value"] += 1
    facts.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    problems = mf.check(ROOT, facts, sheet)
    assert any("court.sealed.matched" in p for p in problems), problems


def test_a_missing_or_extra_fact_fails_the_check(mf: Any, tmp_path: Path) -> None:
    facts, sheet = sheet_copy(tmp_path)
    doc = json.loads(facts.read_text(encoding="utf-8"))
    doc["facts"].pop("graph.nodes")
    doc["facts"]["graph.invented"] = {"value": 1, "tag": "MEASURED", "what": "x", "source": "x"}
    facts.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    problems = "\n".join(mf.check(ROOT, facts, sheet))
    assert "graph.nodes" in problems
    assert "graph.invented" in problems


def test_a_hand_edited_sheet_fails_the_check(mf: Any, tmp_path: Path) -> None:
    facts, sheet = sheet_copy(tmp_path)
    sheet.write_text(sheet.read_text(encoding="utf-8").replace("1/40", "1/20"), encoding="utf-8")
    assert any("FACTS.md" in p for p in mf.check(ROOT, facts, sheet))


def test_a_commit_that_does_not_exist_fails_the_check(mf: Any, tmp_path: Path) -> None:
    facts, sheet = sheet_copy(tmp_path)
    doc = json.loads(facts.read_text(encoding="utf-8"))
    doc["built_at_commit"] = "0" * 40
    facts.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    sheet.write_text(mf.render_md(doc), encoding="utf-8")
    assert any("built_at_commit" in p for p in mf.check(ROOT, facts, sheet))


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def test_the_build_commit_must_be_head_or_before_it(mf: Any, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "commit", "-q", "--allow-empty", "-m", "one")
    first = git(repo, "rev-parse", "HEAD")
    git(repo, "commit", "-q", "--allow-empty", "-m", "two")
    assert mf.commit_problems(repo, first) == []
    assert mf.commit_problems(repo, git(repo, "rev-parse", "HEAD")) == []
    git(repo, "checkout", "-q", "-b", "side", first)
    git(repo, "commit", "-q", "--allow-empty", "-m", "side")
    side = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "main")
    assert "not HEAD or a commit before it" in mf.commit_problems(repo, side)[0]
