"""No tracked file names other entries the way internal grading notes do. Public text says
"audit", "self-check" or "another entry" instead. The word is spelled apart here so this file
doesn't hold it, and "arrival" (as in a court opinion's "arrival at majority") is not a hit."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORD = re.compile("r" + "ival", re.IGNORECASE)
INSIDE = re.compile("ar" + "r" + "ival", re.IGNORECASE)
# The sealed court answers are never opened.
SEALED = {"families/held-out-answers.json"}


def hits(text: str) -> int:
    return len(WORD.findall(INSIDE.sub("", text)))


def listed() -> list[str]:
    # NUL-separated, so a name git would quote (a non-ASCII one) comes back as it is on disk.
    names = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\0")
    return [n for n in names if n and n not in SEALED and (ROOT / n).is_file()]


def test_the_check_finds_the_word_and_passes_arrival() -> None:
    assert hits("a " + "r" + "ival audit, R" + "ivals' notes") == 2
    assert hits("terminated on arrival at majority; arrivals.push(piece)") == 0


def test_no_tracked_file_uses_the_word() -> None:
    files = listed()
    assert len(files) > 1000, "the walk must cover the whole repo"
    found = [
        name for name in files if hits((ROOT / name).read_text(encoding="utf-8", errors="ignore"))
    ]
    assert found == []
