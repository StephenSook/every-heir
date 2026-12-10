"""The web page's sample GEDCOM file (web/src/gedcom/sample/reed-v-norman.ged) is made by
web/scripts/reed-gedcom.py from the Reed v. Norman export, and CI's web job never runs Python. So
the Python suite checks the committed file is what the script makes from today's export."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# This checkout, from the test's own path, not wherever the installed package points.
REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE = REPO_ROOT / "web/src/gedcom/sample/reed-v-norman.ged"


def test_the_sample_gedcom_is_what_its_script_makes() -> None:
    done = subprocess.run(
        [sys.executable, "-I", "web/scripts/reed-gedcom.py", "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr[-400:]


def test_the_sample_gedcom_names_its_opinion_and_its_people() -> None:
    """A sample with no people would make the page's sample button open an empty review."""
    text = SAMPLE.read_text(encoding="utf-8")
    assert "Reed v. Norman, 157 Ga. 183 (1924)" in text
    assert text.count(" INDI\n") == 11
    assert "1 NAME J. J. /Reed/\n1 SEX M\n1 DEAT\n2 DATE BET 1898 AND 1899\n" in text
