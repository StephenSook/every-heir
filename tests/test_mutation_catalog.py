"""The mutation catalog in tests/mutation stays usable: every mutant still applies to exactly one
place, its tests exist and don't check the engine digest, the runner sorts results the way it
says, and the committed results are for this catalog with every mutant killed."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "tests" / "mutation" / "mutants.json"
RESULTS = ROOT / "tests" / "mutation" / "results.json"
RUNNER = ROOT / "tests" / "mutation" / "run.py"


def load_runner() -> Any:
    spec = importlib.util.spec_from_file_location(
        "mutation_run", ROOT / "tests" / "mutation" / "run.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def run() -> Any:
    return load_runner()


def mutants() -> list[dict[str, Any]]:
    return list(json.loads(CATALOG.read_text(encoding="utf-8"))["mutants"])


def test_the_catalog_has_no_problems(run: Any) -> None:
    assert len(mutants()) >= 100
    assert run.problems(mutants(), ROOT) == []


def test_problems_names_a_mutant_that_no_longer_applies(run: Any) -> None:
    gone = {**mutants()[0], "old": "this text is in no file"}
    twice = {**mutants()[0], "id": "twice", "old": "\n"}
    same = {**mutants()[0], "id": "same", "new": mutants()[0]["old"]}
    found = run.problems([gone, twice, same, {**mutants()[1], "id": gone["id"]}], ROOT)
    assert any("0 times" in p for p in found)
    assert any(p.startswith("twice:") for p in found)
    assert any(p.startswith("same:") for p in found)
    assert any("used twice" in p for p in found)


def test_no_mutant_runs_a_test_that_checks_the_engine_digest() -> None:
    for name in {t for m in mutants() for t in m["tests"]}:
        assert not re.search(r"engine_sha256|ENGINE_FILES", (ROOT / name).read_text()), name


@pytest.mark.parametrize(
    ("code", "word"), [(0, "SURVIVED"), (1, "KILLED"), (2, "ERROR"), (5, "ERROR")]
)
def test_the_verdict_counts_only_a_test_failure_as_a_kill(run: Any, code: int, word: str) -> None:
    assert run.verdict(code) == word


def test_the_runner_kills_restores_and_lets_a_harmless_change_survive(
    run: Any, tmp_path: Path
) -> None:
    (tmp_path / "mod.py").write_text("def f() -> int:\n    return 1  # one\n")
    (tmp_path / "test_mod.py").write_text(
        "from mod import f\n\n\ndef test_f() -> None:\n    assert f() == 1\n"
    )
    before = (tmp_path / "mod.py").read_bytes()
    base = {"file": "mod.py", "old": "return 1", "new": "return 2", "tests": ["test_mod.py"]}
    assert run.run_one({**base, "id": "kills"}, tmp_path) == "KILLED"
    assert (tmp_path / "mod.py").read_bytes() == before
    harmless = {**base, "id": "harmless", "old": "# one", "new": "# uno"}
    assert run.run_one(harmless, tmp_path) == "SURVIVED"
    assert (tmp_path / "mod.py").read_bytes() == before


def test_the_committed_results_are_for_this_catalog_and_all_killed() -> None:
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert results["catalog_sha256"] == hashlib.sha256(CATALOG.read_bytes()).hexdigest()
    assert results["results"] == {m["id"]: "KILLED" for m in mutants()}


@pytest.mark.parametrize("chosen", [["no-such-mutant"], ["records-01", "no-such-mutant"]])
def test_an_unknown_mutant_id_is_refused_before_any_test_runs(
    run: Any, chosen: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def no_tests(*_: Any) -> list[str]:
        raise AssertionError("the baseline ran")

    monkeypatch.setattr(run, "baseline", no_tests)
    monkeypatch.setattr(run, "run_one", no_tests)
    assert run.main(["--only", *chosen]) == 2
    assert "no-such-mutant" in capsys.readouterr().err


def test_an_empty_selection_is_refused(run: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run, "load", lambda: [])
    monkeypatch.setattr(run, "baseline", lambda *_: pytest.fail("the baseline ran"))
    assert run.main([]) == 2


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGHUP, signal.SIGINT])
def test_a_stopped_runner_puts_the_file_back(tmp_path: Path, signum: int) -> None:
    """Stop the runner while its test is running on a mutant: the source comes back as it was."""
    (tmp_path / "mod.py").write_text("def f() -> int:\n    return 1\n")
    before = (tmp_path / "mod.py").read_bytes()
    started = tmp_path / "started"
    (tmp_path / "test_mod.py").write_text(
        "import pathlib, time\n\n\ndef test_slow() -> None:\n"
        f"    pathlib.Path({str(started)!r}).write_text('yes')\n"
        "    time.sleep(60)\n"
    )
    driver = tmp_path / "driver.py"
    driver.write_text(
        "import importlib.util, sys\nfrom pathlib import Path\n"
        f"spec = importlib.util.spec_from_file_location('r', {str(RUNNER)!r})\n"
        "run = importlib.util.module_from_spec(spec)\nspec.loader.exec_module(run)\n"
        "run.guard_signals()\n"
        "m = {'id': 'stop', 'file': 'mod.py', 'old': 'return 1', 'new': 'return 2',"
        " 'tests': ['test_mod.py']}\n"
        f"run.run_one(m, Path({str(tmp_path)!r}))\n"
    )
    child = subprocess.Popen([sys.executable, str(driver)], cwd=tmp_path)
    try:
        deadline = time.monotonic() + 60
        while not started.exists() and time.monotonic() < deadline and child.poll() is None:
            time.sleep(0.05)
        assert started.exists(), "the mutant's test never started"
        assert (tmp_path / "mod.py").read_bytes() != before
        child.send_signal(signum)
        code = child.wait(timeout=60)
    finally:
        if child.poll() is None:
            child.kill()
    assert code == 128 + signum
    assert (tmp_path / "mod.py").read_bytes() == before
