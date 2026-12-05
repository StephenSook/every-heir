"""web/tests/fixtures/left-out.json holds the CLI's "took nothing" lines for every settled death in
the court families, cut from the CLI's own death block by web/scripts/left-out-lines.py. The web's
worker builds the same lines from cypher/left_out.cypher, and web/src/engine/left-out.test.ts checks
them against this file, so the file must match the CLI as it is today."""

from __future__ import annotations

import json
import subprocess
import sys

from everyheir.rules import REPO_ROOT

SCRIPT = REPO_ROOT / "web" / "scripts" / "left-out-lines.py"
FIXTURE = REPO_ROOT / "web" / "tests" / "fixtures" / "left-out.json"


def test_the_left_out_fixture_matches_the_cli() -> None:
    run = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--check"], capture_output=True, text=True, timeout=300
    )
    assert run.returncode == 0, run.stderr


def test_the_left_out_fixture_holds_the_lines_it_tests() -> None:
    """A fixture with no lines would make the web's parity test check nothing."""
    found = json.loads(FIXTURE.read_text(encoding="utf-8"))
    lines = [line for deaths in found.values() for rows in deaths.values() for line in rows]
    assert len(lines) >= 6, lines
    assert found["reed-v-norman"]["rachel-norman-reed"] == [
        "took nothing: Elizabeth Norman Reed (died before this death, 1902-01-01 to 1902-12-31)",
        "took nothing: J. J. Reed (died before this death, 1898-01-01 to 1899-12-31)",
    ]
