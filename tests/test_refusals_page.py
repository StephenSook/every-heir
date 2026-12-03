"""docs/refusals.md is what scripts/write_refusals_md.py writes from docs/refusals.json today: every
code once, with the same reason and fix, and the README links it. A stale page is caught."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from everyheir.rules import REPO_ROOT

PAGE = REPO_ROOT / "docs" / "refusals.md"
SCRIPT = str(REPO_ROOT / "scripts" / "write_refusals_md.py")


def check(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", SCRIPT, *args, "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_the_page_is_current() -> None:
    run = check()
    assert run.returncode == 0, run.stderr


def test_every_code_is_on_the_page_once_with_its_reason_and_fix() -> None:
    refusals = json.loads((REPO_ROOT / "docs" / "refusals.json").read_text(encoding="utf-8"))
    page = PAGE.read_text(encoding="utf-8")
    rows = re.findall(r"(?m)^\| `([a-z_]+)` \| (.+?) \| (.+?) \|$", page)
    assert len(rows) == len(refusals["refusals"]) >= 38
    by_code = {code: (reason, fix) for code, reason, fix in rows}
    assert len(by_code) == len(rows)
    for row in refusals["refusals"]:
        assert by_code[row["code"]] == (
            " ".join(row["reason"].split()),
            " ".join(row["fix"].split()),
        )
    assert "Not legal advice." in page


def test_a_stale_page_is_caught(tmp_path: Path) -> None:
    stale = tmp_path / "refusals.md"
    stale.write_text(
        PAGE.read_text(encoding="utf-8").replace("Enter each child link once.", "x", 1)
    )
    run = check("--path", str(stale))
    assert run.returncode == 1 and "stale" in run.stderr


def test_the_readme_links_the_page() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "[docs/refusals.md](docs/refusals.md)" in readme
