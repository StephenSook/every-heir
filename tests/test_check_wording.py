"""No tracked file claims a person checked the rule eras. Stephen read the five 53-2-1 quotes
himself; the other eras' quotes were cross-checked by a Claude session he delegated the check to
(docs/law.md). So public text says an era has "a recorded check", never that "a person has
checked" it or that it is "person-checked".

The allowlist holds records that must stay as they were, each with its reason."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLAIM = re.compile(r"a\s+person\s+has\s+checked|person-checked", re.IGNORECASE)
# The phones' tests key on these vector family names, so they keep them. Only the names are let
# through: the rest of each file is still read.
NAMES = (
    "era-not-person-checked-development",
    "era-not-person-checked",
    "survivorship-not-person-checked",
)
# The sealed court answers are never opened.
SEALED = {"families/held-out-answers.json"}
ALLOWED = {
    "docs/mcp-session-real.md": "a recorded real session, kept word for word",
    "rules/current.json": "the rules hash log's past reasons",
    "rules/frozen.json": "the held-out seal's rules hash log",
    "CHANGELOG.md": "the history of changes",
    "tests/test_check_wording.py": "this test's own pattern and examples",
}


def tracked_text() -> list[str]:
    listed = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [name for name in listed if (ROOT / name).is_file()]


def test_no_tracked_text_says_a_person_checked_the_eras() -> None:
    files = tracked_text()
    assert len(files) > 500
    found = []
    for name in files:
        if name in SEALED:
            continue
        try:
            text = (ROOT / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for allowed in NAMES:
            text = text.replace(allowed, "")
        if CLAIM.search(text) and name not in ALLOWED:
            found.append(name)
    assert not found, found


def test_each_allowed_file_still_holds_the_phrase() -> None:
    """An entry that no longer holds the phrase comes off the list, so the list only shrinks."""
    stale = [
        name for name in ALLOWED if not CLAIM.search((ROOT / name).read_text(encoding="utf-8"))
    ]
    assert not stale, stale


def test_the_check_finds_the_phrase_it_looks_for(tmp_path: Path) -> None:
    assert CLAIM.search("release (only eras a person has checked)")
    assert CLAIM.search("the eras a person has\nchecked, and some")
    assert CLAIM.search("not yet person-checked")
    assert not CLAIM.search("the not_person_checked code")
