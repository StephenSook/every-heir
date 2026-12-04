"""No tracked file claims a person checked the rule eras. Stephen read the five 53-2-1 quotes
himself; the other eras' quotes were cross-checked by a Claude session he delegated the check to
(docs/law.md). So public text says an era has "a recorded check", never that "a person has
checked" it or that it is "person-checked".

The allowlist holds what this change can't reword yet, each with its reason. The ontology, the
engine's reason text and the phones' copies of it sit inside the engine digest and the committed
stores, and change in the next engine change. The rest are records that must stay as they were."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLAIM = re.compile(r"a person has checked|person-checked", re.IGNORECASE)
PHONE_COPY = "the phone's copy of the engine's reason text"
ALLOWED = {
    # Inside the engine digest and the committed stores: reworded with the next store rebuild.
    "ontology/every-heir.yaml": "the ontology, inside the engine digest and both .rl files",
    "data/export/rules-only.json": "carries the ontology's text",
    "src/everyheir/engine.py": "the engine's reason text, inside the engine digest",
    "tests/test_engine.py": "pins the engine's reason text",
    "android/core/src/main/kotlin/com/stephensookra/everyheir/core/Settle.kt": PHONE_COPY,
    "ios/EveryHeirCore/Sources/EveryHeirCore/Settle.swift": PHONE_COPY,
    # Records that stay as they were.
    "docs/mcp-session-real.md": "a recorded real session, kept word for word",
    "ios/EveryHeirCore/Tests/Vectors/core-vectors.json": "vector family names the phones key on",
    "ios/EveryHeirCore/Tests/Vectors/make_core_vectors.py": "writes those vector family names",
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
        try:
            text = (ROOT / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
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
    assert CLAIM.search("not yet person-checked")
    assert not CLAIM.search("the not_person_checked code")
