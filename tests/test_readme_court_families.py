"""The README's court cases table is what scripts/write_court_families.py writes today: one row
per family file, the held-out results taken from the sealed blind record, and each replay line a
command that runs and exits 1 exactly when a death on the way can't be settled."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from everyheir import cli, sealed
from everyheir import court_check as cc
from everyheir.families import family_paths, load_family
from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
SCRIPT = str(REPO_ROOT / "scripts" / "write_court_families.py")
ROW = re.compile(r"(?m)^\| (.+?) \| (.+?) \| (.+?) \| (.+?) \| (.+?) \| `(.+?)` \|$")
REPLAY = re.compile(r"uv run everyheir holdings --family ([a-z0-9-]+) --asof (\d{4}-\d{2}-\d{2})")


def check(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", SCRIPT, *args, "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )


def rows() -> list[tuple[str, ...]]:
    block = README.read_text(encoding="utf-8").split("<!-- COURT-FAMILIES:START -->", 1)[1]
    block = block.split("<!-- COURT-FAMILIES:END -->", 1)[0]
    return [r for r in ROW.findall(block) if r[0] != "Case"]


def test_the_table_is_current() -> None:
    run = check()
    assert run.returncode == 0, run.stderr


def test_a_stale_table_is_caught(tmp_path: Path) -> None:
    stale = tmp_path / "README.md"
    text = README.read_text(encoding="utf-8")
    planted = text.replace("| held out (sealed) |", "| development |", 1)
    assert planted != text
    stale.write_text(planted, encoding="utf-8")
    run = check("--path", str(stale))
    assert run.returncode == 1 and "stale" in run.stderr


def test_every_family_file_has_one_row() -> None:
    cites = [load_family(p, REPO_ROOT)["opinion"]["cite"] for p in family_paths(REPO_ROOT)]
    assert len(cites) == 9
    assert sorted(r[0] for r in rows()) == sorted(cites)


def test_the_held_out_results_are_the_sealed_ones() -> None:
    problems, _ = sealed.record_problems(REPO_ROOT, sealed.PIN)
    assert problems == []
    blind = {c.cite: c.verdict for c in sealed.recompute(REPO_ROOT).families}
    shown = {r[0]: r[4] for r in rows() if r[1] == "held out (sealed)"}
    assert len(shown) == 8 and shown == blind


def test_each_replay_line_exits_1_only_when_a_death_is_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    today = {c.id: c for c in cc.run(REPO_ROOT).families}
    replays = [REPLAY.fullmatch(r[5]) for r in rows()]
    assert len(replays) == 9 and all(replays)
    for match in replays:
        assert match is not None
        family, as_of = match.groups()
        code = cli.main(["holdings", "--family", family, "--asof", as_of], root=REPO_ROOT)
        out = capsys.readouterr().out
        assert today[family].cite in out
        refused = any(not d.settled for d in today[family].deaths)
        assert code == (1 if refused else 0), family


def test_the_closing_line_names_each_case_whose_deaths_settle_differently_today() -> None:
    """The verdicts compare figures a court decided. A case with none can still settle
    differently today, and the README says so instead of calling it the same result."""
    block = README.read_text(encoding="utf-8").split("<!-- COURT-FAMILIES:END -->", 1)[0]
    closing = " ".join(block.rstrip().splitlines()[-1].split())
    assert closing.startswith(
        "Today's engine, which changed after the seal, gives every held-out case the same result"
        " on the figures a court decided."
    ), closing
    assert (
        "Gigger v. White, 277 Ga. 68 (2003) (sealed: 1 refused: `unverified_era`, today: 1 under"
        " `ga-1985-ocga-53-4-2`), which has no figure a court decided"
    ) in closing, closing
