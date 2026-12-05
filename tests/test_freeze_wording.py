"""Two rules hashes are on record: rules/frozen.json keeps the one the held-out seal used, and
rules/current.json keeps today's. Every sentence a reader sees about a freeze names which one it
means, so nobody reads frozen.json as today's rules. The facts freeze (scripts/facts_freeze.py)
is a third thing, and a sentence about it names facts/FREEZE.json or the script."""

from __future__ import annotations

import json
import re
from pathlib import Path

from everyheir.rules import REPO_ROOT

# Identifiers that contain the word but say nothing about a rules freeze: uv's lockfile flag,
# the refusal code for facts fixed by a settled death, and the family-file key name.
NOT_A_FREEZE = re.compile(r"--frozen|facts_frozen|seen_before_freeze")
FREEZE = re.compile(r"\bfr(?:oze|ozen|eeze|eezes)\b", re.IGNORECASE)


def reader_files() -> list[Path]:
    """The files a judge or a contributor reads. eval/ is registered and stays as it is."""
    names = ["README.md", "JUDGES.md", "AGENTS.md"]
    found = [REPO_ROOT / n for n in names if (REPO_ROOT / n).is_file()]
    return found + sorted((REPO_ROOT / "docs").glob("*.md"))


def freeze_sentences() -> list[tuple[str, str]]:
    found = []
    for path in reader_files():
        text = " ".join(path.read_text(encoding="utf-8").split())
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            if FREEZE.search(NOT_A_FREEZE.sub("", sentence)):
                found.append((path.name, sentence))
    return found


def test_every_freeze_sentence_names_which_rules_hash_it_means() -> None:
    sentences = freeze_sentences()
    assert len(sentences) >= 2, "the scan found too few sentences; it read nothing"
    vague = [
        (name, s)
        for name, s in sentences
        if not (
            ("rules/frozen.json" in s and "held-out" in s)
            or "rules/current.json" in s
            or "facts/FREEZE.json" in s
            or "facts_freeze.py" in s
        )
    ]
    assert vague == []


def test_the_format_doc_says_which_file_holds_todays_rules() -> None:
    doc = " ".join((REPO_ROOT / "docs" / "family-format.md").read_text(encoding="utf-8").split())
    assert (
        "`rules/frozen.json` keeps the rules hash the held-out seal used, and it never changes."
        in doc
    )
    assert "Today's rules hash is in `rules/current.json`" in doc
    assert "`check-opinions` checks the rules against that one" in doc


def test_check_opinions_gates_on_the_current_rules_and_the_seal_on_the_frozen_ones() -> None:
    from everyheir import court_check as cc

    def recorded(name: str) -> str:
        return str(json.loads((REPO_ROOT / "rules" / name).read_text(encoding="utf-8"))["sha256"])

    assert cc.current_sha256(REPO_ROOT) == recorded("current.json")
    assert cc.frozen_sha256(REPO_ROOT) == recorded("frozen.json")
    assert recorded("current.json") != recorded("frozen.json")
