"""docs/mcp-session.md is a real session: a fresh run of scripts/mcp_session.py writes the same
page, and a page that differs from a fresh run is caught."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from everyheir.rules import REPO_ROOT

PAGE = REPO_ROOT / "docs" / "mcp-session.md"
SCRIPT = str(REPO_ROOT / "scripts" / "mcp_session.py")


def check(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", SCRIPT, "--check", "--path", str(path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )


def test_the_page_matches_a_fresh_session() -> None:
    run = check(PAGE)
    assert run.returncode == 0, f"{run.stdout}\n{run.stderr}"


def test_the_page_says_what_drove_it_and_shows_the_answer_and_the_refusal() -> None:
    page = PAGE.read_text(encoding="utf-8")
    assert page.splitlines()[2].startswith("Scripted client, no model.")
    blocks = re.findall(r"(?ms)^```json\n(.*?)^```$", page)
    rows = [json.loads(b) for b in blocks if '"rows"' in b and '"columns"' in b]
    assert len(rows) == 1
    owners = {r["owner"]: (r["num"], r["den"], r["paths"]) for r in rows[0]["rows"]}
    assert owners["jc-reed"] == ("5", "8", 2)
    refused = json.loads(blocks[-1])
    assert refused["isError"] is True


def test_a_page_that_differs_from_a_fresh_session_is_caught(tmp_path: Path) -> None:
    page = PAGE.read_text(encoding="utf-8")
    planted = page.replace('"num": "5"', '"num": "3"', 1)
    assert planted != page
    copy = tmp_path / "mcp-session.md"
    copy.write_text(planted, encoding="utf-8")
    run = check(copy)
    assert run.returncode == 1, f"{run.stdout}\n{run.stderr}"
    assert '"num": "3"' in run.stdout
