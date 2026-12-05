"""The README's "AI use and earlier work" section states the contest window and where this
repository's history starts. Both are checked here: the window against the Official Rules'
dates, and the first commit against git itself. Nothing here makes a network call."""

from __future__ import annotations

import re
import subprocess
from datetime import UTC, datetime

from everyheir.rules import REPO_ROOT

# Official Rules, section 1: "6:00 PM PST on Wednesday, November 11, 2026 to 6:00 PM PST on
# Friday, December 11, 2026". PST is UTC-8.
WINDOW_START = datetime(2026, 11, 12, 2, 0, tzinfo=UTC)
WINDOW_END = datetime(2026, 12, 12, 2, 0, tzinfo=UTC)


def git(*args: str) -> str:
    run = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    return run.stdout.strip()


def section() -> str:
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    return " ".join(
        text.split("\n### AI use and earlier work\n", 1)[1].split("\n### ", 1)[0].split()
    )


def test_the_readme_states_the_official_window() -> None:
    assert (
        "The contest ran from 6:00 PM PST on November 11, 2026 to 6:00 PM PST on December 11, 2026."
        in section()
    )


def test_the_history_starts_with_the_commit_the_readme_names_inside_the_window() -> None:
    roots = git("rev-list", "--max-parents=0", "HEAD").split()
    assert len(roots) == 1, "the history has more than one first commit"
    (named,) = re.findall(
        r"starts with commit `([0-9a-f]{7})` on ([A-Z][a-z]+ \d+, \d{4})", section()
    )
    root, when = named
    assert roots[0].startswith(root)
    first = datetime.fromisoformat(git("show", "-s", "--format=%aI", roots[0]))
    assert first.strftime("%B %-d, %Y") == when
    assert WINDOW_START <= first.astimezone(UTC) < WINDOW_END


def test_no_commit_is_dated_before_the_window() -> None:
    dates = git("log", "--format=%aI %cI", "HEAD").split()
    assert dates
    assert min(datetime.fromisoformat(d).astimezone(UTC) for d in dates) >= WINDOW_START
