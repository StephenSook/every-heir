"""scripts/verify.py checks the facts and the claims ledger with Python alone (no Node).

Each fact in facts/FACTS.json is worked out again and compared, and each claims/claims.yml row
is checked against its surface, proof file and test. One PASS or FAIL line each, then
"verify: PASS (0 failed)" or the count that failed.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify.py"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("verify", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_verify_passes_on_the_repo_and_prints_a_line_per_claim() -> None:
    run = subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT)], cwd=ROOT, capture_output=True, text=True
    )
    lines = run.stdout.splitlines()
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    assert lines[-1] == "verify: PASS (0 failed)"
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    for key in facts:
        assert any(line.startswith(f"PASS fact {key} = ") for line in lines), key
    claims = [line for line in lines if line.startswith("PASS claim ")]
    assert len(claims) >= 100
    assert not [line for line in lines[:-1] if not line.startswith("PASS ")]


def test_a_stale_fact_or_a_broken_claim_fails_with_its_count(
    capsys: pytest.CaptureFixture[str],
) -> None:
    verify = load()

    def row(value: object, what: str = "w") -> dict[str, object]:
        return {"value": value, "tag": "MEASURED", "what": what, "source": "s"}

    committed = {"a": row(1), "b": row("x"), "d": row(4, what="seconds")}

    class Fact:
        def __init__(self, value: object, what: str = "w") -> None:
            self.value = value
            self.what = what

        def row(self) -> dict[str, object]:
            return row(self.value, self.what)

    def collect(_root: Path) -> dict[str, Any]:
        return {"a": Fact(2), "b": Fact("x"), "c": Fact(3), "d": Fact(4, what="days")}

    def ledger(_root: Path, _ledger: Path, _readme: Path) -> tuple[list[str], list[str]]:
        return ["row-x: README.md does not say 'something'"], ["row-y: WIRED, p in f, tested by t"]

    def pages(_root: Path, _facts: dict[str, Any]) -> list[tuple[bool, str]]:
        return [(True, "page p matches facts/FACTS.json")]

    code = verify.run(ROOT, collect=collect, committed=committed, ledger=ledger, pages=pages)
    lines = capsys.readouterr().out.splitlines()
    assert code == 1
    assert "FAIL fact a = 2, but facts/FACTS.json says 1" in lines
    assert "PASS fact b = x" in lines
    assert "FAIL fact c = 3 is not in facts/FACTS.json" in lines
    assert "FAIL fact d = 4, but its what differs from facts/FACTS.json" in lines
    assert "FAIL claim row-x: README.md does not say 'something'" in lines
    assert "PASS claim row-y: WIRED, p in f, tested by t" in lines
    assert "PASS page p matches facts/FACTS.json" in lines
    assert lines[-1] == "verify: FAIL (4 failed)"


def test_the_pages_fail_when_a_published_number_drifts() -> None:
    verify = load()
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert all(ok for ok, _ in verify.page_lines(ROOT, facts))
    sentence = verify.relate_sentence(facts)
    drifted = readme.replace(
        sentence, sentence.replace(" gave a figure 15 times", " gave a figure 99 times")
    )
    assert drifted != readme
    failed = [text for ok, text in verify.page_lines(ROOT, facts, readme=drifted) if not ok]
    assert failed == [
        "README sentence on what breaks without the graph does not match facts/FACTS.json"
    ]
    cell = "| 15 of 15 (80% to 100%) | 15 of 15 (80% to 100%) |"
    block = readme.replace(cell, cell.replace("| 15 of 15 (", "| 14 of 15 (", 1), 1)
    assert block != readme
    failed = [text for ok, text in verify.page_lines(ROOT, facts, readme=block) if not ok]
    assert failed == ["README results block does not match facts/FACTS.json"]


def test_verify_imports_this_checkouts_engine() -> None:
    load()
    assert sys.path[0] == str(ROOT / "src")


def test_a_boolean_never_passes_for_a_number(capsys: pytest.CaptureFixture[str]) -> None:
    verify = load()

    class Fact:
        def row(self) -> dict[str, object]:
            return {"value": 0, "tag": "MEASURED", "what": "w", "source": "s"}

    committed = {"z": {"value": False, "tag": "MEASURED", "what": "w", "source": "s"}}
    lines = verify.fact_lines(ROOT, lambda _root: {"z": Fact()}, committed)
    assert lines == [(False, "fact z = 0, but facts/FACTS.json says False")]


def test_a_sentence_in_an_html_comment_does_not_count() -> None:
    verify = load()
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sentence = verify.relate_sentence(facts)
    hidden = (
        readme.replace(sentence, sentence.replace(" 15 times", " 99 times"))
        + f"\n<!-- {sentence} -->\n"
    )
    failed = [text for ok, text in verify.page_lines(ROOT, facts, readme=hidden) if not ok]
    assert failed == [
        "README sentence on what breaks without the graph does not match facts/FACTS.json"
    ]


def test_the_sheets_build_commit_and_date_are_checked(tmp_path: Path) -> None:
    verify = load()
    doc = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))
    assert verify.sheet_problems(ROOT, doc) == []
    bad = dict(doc, built_on="2026-02-31", built_at_commit="0" * 40)
    problems = verify.sheet_problems(ROOT, bad)
    assert any("built_on '2026-02-31' is not a date" in p for p in problems)
    assert any("0000000" in p for p in problems)


def test_a_sentence_after_an_unclosed_comment_does_not_count() -> None:
    verify = load()
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    sentence = verify.relate_sentence(facts)
    hidden = (
        readme.replace(sentence, sentence.replace(" 15 times", " 99 times"))
        + f"\n<!-- {sentence}\n"
    )
    failed = [text for ok, text in verify.page_lines(ROOT, facts, readme=hidden) if not ok]
    assert failed == [
        "README sentence on what breaks without the graph does not match facts/FACTS.json"
    ]


def test_a_moving_reference_is_not_a_build_commit() -> None:
    verify = load()
    doc = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))
    problems = verify.sheet_problems(ROOT, dict(doc, built_at_commit="HEAD"))
    assert problems == ["built_at_commit 'HEAD' is not a full commit SHA"]


def test_a_wrong_fraction_in_the_one_level_lookup_sentence_fails() -> None:
    """verify.py checks the generated one-level lookup block as well as the results block."""
    verify = load()
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    planted = readme.replace("gives him 5/8 by two paths", "gives him 7/8 by two paths", 1)
    assert planted != readme
    failed = [text for ok, text in verify.page_lines(ROOT, facts, readme=planted) if not ok]
    assert failed == ["README one-level lookup block does not match facts/FACTS.json"]


def _quiet_run(verify: Any, root: Path, collect: Any) -> int:
    def ledger(_root: Path, _ledger: Path, _readme: Path) -> tuple[list[str], list[str]]:
        return [], []

    def pages(_root: Path, _facts: dict[str, Any]) -> list[tuple[bool, str]]:
        return []

    return int(verify.run(root, collect=collect, committed={}, ledger=ledger, pages=pages))


def test_verify_prints_the_store_hash_it_read_and_passes_when_it_stays(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    verify = load()
    store = tmp_path / "data" / "every-heir.rl"
    store.parent.mkdir()
    store.write_bytes(b"the store")
    digest = hashlib.sha256(b"the store").hexdigest()

    assert _quiet_run(verify, tmp_path, lambda _root: {}) == 0
    lines = capsys.readouterr().out.splitlines()
    assert f"PASS store data/every-heir.rl stayed {digest} from start to end" in lines
    assert lines[-1] == "verify: PASS (0 failed)"


def test_verify_fails_when_the_store_changes_during_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    verify = load()
    store = tmp_path / "data" / "every-heir.rl"
    store.parent.mkdir()
    store.write_bytes(b"before")

    def collect(root: Path) -> dict[str, Any]:
        (root / "data" / "every-heir.rl").write_bytes(b"after")
        return {}

    assert _quiet_run(verify, tmp_path, collect) == 1
    lines = capsys.readouterr().out.splitlines()
    before = hashlib.sha256(b"before").hexdigest()
    after = hashlib.sha256(b"after").hexdigest()
    assert (
        f"FAIL store data/every-heir.rl was {before} at the start and {after} at the end" in lines
    )
    assert lines[-1] == "verify: FAIL (1 failed)"


def test_verify_fails_when_the_store_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    verify = load()
    assert _quiet_run(verify, tmp_path, lambda _root: {}) == 1
    lines = capsys.readouterr().out.splitlines()
    assert "FAIL store data/every-heir.rl is missing" in lines


def test_the_judges_guide_says_what_verify_checks_and_verify_starts_no_test_run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The guide says verify.py runs the ledger checks and none of the tests the rows name. A run
    of verify.py with every process it starts recorded passes and starts no pytest."""
    judges = " ".join((ROOT / "docs" / "JUDGES.md").read_text(encoding="utf-8").split())
    assert (
        "For each row of `claims/claims.yml` it runs the ledger checks in `scripts/claims_grep.py`"
        in judges
    )
    assert "It runs none of those tests. `uv run pytest` runs the Python ones" in judges
    assert "re-run every published claim" not in judges.lower()

    started: list[list[str]] = []
    real = subprocess.Popen

    class Recorded(real):  # type: ignore[misc, valid-type]
        def __init__(self, args: Any, *rest: Any, **kwargs: Any) -> None:
            started.append(
                [str(a) for a in args] if isinstance(args, (list, tuple)) else [str(args)]
            )
            super().__init__(args, *rest, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", Recorded)
    assert load().main([]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "verify: PASS (0 failed)"
    assert started, "verify.py starts git, so a recorder that saw nothing recorded nothing"
    assert not [argv for argv in started if any("pytest" in part for part in argv)], started
