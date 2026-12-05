"""Check the CLI and README against the profile from the committed store."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from everyheir import cli
from everyheir.rules import REPO_ROOT

STORE = REPO_ROOT / "data" / "every-heir.rl"
TITLE = "Relate's own PROFILE plan for cypher/holdings.cypher, read-only on data/every-heir.rl"
INSTALL_HINT = (
    "relate CLI is not on PATH. Run bash scripts/install-relate.sh "
    "(see README section 'Install the relate CLI')."
)
OPERATOR = re.compile(
    r"(?P<indent> *)(?P<operator>\w+) +(?:"
    r"(?P<rows>\d+) +(?P<hits>\d+) +\d+\.\d+(?: +(?P<details>.+))?"
    r"|- +- +- +(?P<fused>fused into \d+\b.*))"
)
TOTAL = re.compile(r"Total DB hits (\d+), elapsed \d+\.\d+ ms")


@pytest.fixture(scope="module")
def relate_on_path() -> None:
    if shutil.which("relate") is None:
        if "CI" in os.environ:
            pytest.fail("Install the relate CLI 1.5.0 in CI.")
        pytest.skip("Install the relate CLI 1.5.0 to run this test.")


def _run_explain(*args: str, path: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if path is not None:
        env["PATH"] = str(path)
    return subprocess.run(
        [sys.executable, "-m", "everyheir.cli", "explain", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )


def _operators(lines: list[str]) -> list[re.Match[str]]:
    assert lines[3].split() == ["Operator", "Rows", "DB", "hits", "Time", "(ms)", "Details"]
    rows = []
    for line in lines[4:-1]:
        match = OPERATOR.fullmatch(line)
        assert match is not None, line
        rows.append(match)
    assert rows
    return rows


def test_explain_prints_the_profile_and_keeps_the_store_bytes(relate_on_path: None) -> None:
    before = hashlib.sha256(STORE.read_bytes()).hexdigest()
    run = _run_explain()
    assert run.returncode == 0, run.stderr
    assert run.stderr == ""
    lines = run.stdout.splitlines()
    assert lines[:3] == [
        TITLE,
        "8 rows for reed-premises on 1920-12-31",
        "planner relate 1.5.0, runtime relate 1.5.0",
    ]
    rows = _operators(lines)
    assert rows[0]["indent"] == ""
    assert rows[0]["operator"] == "ProduceResults"
    assert rows[0]["rows"] == "8"
    assert any("PASSED_TO" in (row["details"] or "") for row in rows)
    assert any(row["fused"] is not None for row in rows)
    total = TOTAL.fullmatch(lines[-1])
    assert total is not None
    assert int(total[1]) == sum(int(row["hits"]) for row in rows if row["hits"] is not None)
    assert hashlib.sha256(STORE.read_bytes()).hexdigest() == before


def test_readme_matches_the_profile_shape(relate_on_path: None) -> None:
    run = _run_explain()
    assert run.returncode == 0, run.stderr
    readme = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    _, heading, remainder = readme.partition("\n### Relate's plan for the holdings query\n")
    assert heading
    section = remainder.split("\n### ", 1)[0]
    assert "```bash\nuv run everyheir explain\n```" in section
    shown = re.search(r"(?ms)^```text\n(.*?)^```$", section)
    assert shown is not None
    documented = shown[1].splitlines()
    live = run.stdout.splitlines()
    assert documented[:4] == live[:4]
    assert TOTAL.fullmatch(documented[-1])
    assert [(row["indent"], row["operator"]) for row in _operators(documented)] == [
        (row["indent"], row["operator"]) for row in _operators(live)
    ]


@pytest.mark.parametrize(
    ("tract", "as_of", "count"),
    # An unknown tract is named and refused: tests/test_cli_unknown_ids.py.
    [("reed-premises", "1900-01-01", 2), ("reed-premises", "1920-12-31", 8)],
)
def test_explain_passes_tract_and_date(
    relate_on_path: None, tract: str, as_of: str, count: int
) -> None:
    run = _run_explain("--tract", tract, "--asof", as_of)
    assert run.returncode == 0, run.stderr
    assert run.stdout.splitlines()[1] == f"{count} rows for {tract} on {as_of}"


def test_explain_reports_missing_relate(tmp_path: Path) -> None:
    run = _run_explain(path=tmp_path)
    assert run.returncode == 2
    assert run.stdout == ""
    assert run.stderr == f"{INSTALL_HINT}\n"


def test_explain_rejects_a_bad_date() -> None:
    run = _run_explain("--asof", "1920-02-30")
    assert run.returncode == 2
    assert run.stdout == ""
    assert "argument --asof: 1920-02-30 is not a date (YYYY-MM-DD)" in run.stderr


def test_explain_prints_relate_stderr(
    relate_on_path: None, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cypher = tmp_path / "cypher"
    cypher.mkdir()
    shutil.copyfile(REPO_ROOT / "cypher" / "holdings.cypher", cypher / "holdings.cypher")
    # A file that isn't a store, so the relate CLI itself fails and its own words come back.
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "every-heir.rl").write_bytes(b"not a store")

    assert cli.main(["explain"], root=tmp_path) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Relate" in captured.err and "is missing" not in captured.err
