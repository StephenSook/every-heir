"""No tracked file names other entries the way internal grading notes do, or carries campaign
wording or a submission draft. Public text says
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


# Campaign wording: talk about placing, taking a prize, what judges will do, a campaign, or a
# submission form's own section headings. Each is spelled apart so this file doesn't hold it.
# sources/ is quoted law, whose acts mention campaign finance and prize amounts by their own words.
CAMPAIGN = re.compile(
    "|".join(
        (
            r"\b(1st|2nd|3rd|first|second|third|grand)[-\s]+(pl" + r"ace|pr" + r"ize)\b",
            r"\bwin" + r"ners?\b",
            r"\b(we|to)\s+w" + r"in\b",
            r"\bjudges\s+(will|want|would|look\s+for|care|reward)\b",
            r"\bcamp" + r"aign",
            r"\bcompet" + r"itors?\b",
            r"\bleader" + r"board",
            r"\brub" + r"ric",
            r"^#+\s*(Inspiration|How\s+we\s+built\s+it|Challenges\s+we\s+ran\s+into|Accomplishments"
            r"\s+that\s+we|What\s+we\s+learned|What['\u2019]s\s+next\s+for)\b",
        )
    ),
    re.IGNORECASE | re.MULTILINE,
)
QUOTED_LAW = "sources/"
# This file names the phrases it looks for, so the walk leaves it out by its exact path.
SELF = "tests/test_no_contest_wording.py"


def campaign_hits(text: str) -> list[str]:
    return [m.group(0) for m in CAMPAIGN.finditer(text)]


def is_text(path: Path) -> bool:
    return b"\0" not in path.read_bytes()[:8192]


def test_the_campaign_check_finds_each_phrase_and_passes_engineering_wording() -> None:
    planted = "\n".join(
        (
            "we took " + "first pl" + "ace",
            "the grand " + "pr" + "ize",
            "the " + "win" + "ners were named",
            "built " + "to w" + "in",
            "the " + "judges will love it",
            "the launch " + "camp" + "aign",
            "every " + "compet" + "itor",
            "## " + "What we learned",
            "first  " + "pl" + "ace",
            "## What\u2019s " + "next for Every Heir",
        )
    )
    assert len(campaign_hits(planted)) == 10
    engineering = (
        "a refused death wins over an unclear date; the last row wins; the shell winning;"
        " nothing in between can win; ### Judging criteria at a glance; | What it does |;"
        " the check a judge would make by hand"
    )
    assert campaign_hits(engineering) == []


def test_no_tracked_file_uses_campaign_wording() -> None:
    files = [
        n for n in listed() if n != SELF and not n.startswith(QUOTED_LAW) and is_text(ROOT / n)
    ]
    assert SELF in listed()
    assert len(files) > 1000, "the walk must cover the whole repo"
    found = {
        name: hits
        for name in files
        if (hits := campaign_hits((ROOT / name).read_text(encoding="utf-8", errors="ignore")))
    }
    assert found == {}


def test_no_tracked_file_is_named_like_a_submission_draft() -> None:
    draft = re.compile(r"dev" + r"post|draft|submission|tagline|pitch", re.IGNORECASE)
    assert [n for n in listed() if draft.search(Path(n).name)] == []


def test_no_tracked_file_uses_the_word() -> None:
    files = listed()
    assert len(files) > 1000, "the walk must cover the whole repo"
    found = [
        name for name in files if hits((ROOT / name).read_text(encoding="utf-8", errors="ignore"))
    ]
    assert found == []
