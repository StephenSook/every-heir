"""Georgia intestacy rule eras, each proved by its own verbatim quotes when it loads."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from everyheir.quotes import check_quote, manifest_files, normalise

REPO_ROOT = Path(__file__).resolve().parents[2]
RULE_SOURCE_KINDS = frozenset({"statute", "session-law"})
SPOUSE_MODES = frozenset({"share_with_child_lines", "child_part_if_elected"})
SPOUSE_APPLIES_TO = frozenset({"either", "widow"})
PARAMETERS_NEEDING_EVIDENCE = (
    "from",
    "spouse.mode",
    "spouse.floor",
    "spouse.requires_election",
    "spouse.applies_to",
    "descendants",
)
# Every share the engine writes cites one of these quotes, so a usable era must carry all three.
SHARE_LINE_QUOTES = {
    "spouse-and-descendants": "the spouse's share when descendants survive",
    "spouse-alone": "the spouse's share when no descendant survives",
    "children-first-degree": "the descendants' shares",
}


@dataclass(frozen=True)
class SpouseRule:
    mode: str
    floor_num: int
    floor_den: int
    requires_election: bool
    applies_to: str


@dataclass(frozen=True)
class Quote:
    id: str
    source: str
    file: str
    text: str
    url: str
    sha256: str


@dataclass(frozen=True)
class RuleEra:
    id: str
    title: str
    start: date
    end: date | None
    note: str
    spouse: SpouseRule | None
    descendants: str | None
    quotes: tuple[Quote, ...]
    verified: bool
    problems: tuple[str, ...] = field(default=())

    def covers(self, died_from: date, died_to: date) -> bool:
        return self.start <= died_from and (self.end is None or died_to < self.end)

    def overlaps(self, died_from: date, died_to: date) -> bool:
        return self.start <= died_to and (self.end is None or died_from < self.end)


@dataclass(frozen=True)
class RuleBook:
    eras: tuple[RuleEra, ...]
    sha256: str

    def era(self, era_id: str) -> RuleEra:
        for era in self.eras:
            if era.id == era_id:
                return era
        raise KeyError(era_id)

    def covering(self, died_from: date, died_to: date) -> list[RuleEra]:
        return [e for e in self.eras if e.covers(died_from, died_to)]

    def overlapping(self, died_from: date, died_to: date) -> list[RuleEra]:
        return [e for e in self.eras if e.overlaps(died_from, died_to)]


def verify_era(raw: dict[str, Any], root: Path) -> tuple[bool, list[str]]:
    """Check an era against its sources. Returns (verified, problems)."""
    problems: list[str] = []
    quotes: list[dict[str, Any]] = raw.get("quotes") or []
    if not quotes:
        problems.append("no quote from a primary source")
    files = manifest_files(root)
    by_id: dict[str, str] = {}
    for quote in quotes:
        entry = files.get(quote["file"])
        if entry is not None and entry.kind not in RULE_SOURCE_KINDS:
            problems.append(f"quote {quote['id']}: {entry.kind} is not a primary source for a rule")
        if entry is not None and entry.span != "statute":
            problems.append(f"quote {quote['id']}: {entry.path} is {entry.span}, not statute text")
        for problem in check_quote(root, quote["file"], quote["source"], quote["text"]):
            problems.append(f"quote {quote['id']}: {problem}")
        by_id[quote["id"]] = normalise(quote["text"])

    spouse = raw.get("spouse")
    if spouse is not None:
        if spouse["mode"] not in SPOUSE_MODES:
            problems.append(f"spouse.mode {spouse['mode']!r} is not a mode the engine applies")
        if spouse["applies_to"] not in SPOUSE_APPLIES_TO:
            problems.append(f"spouse.applies_to {spouse['applies_to']!r} is not understood")
        evidence: dict[str, Any] = raw.get("evidence") or {}
        for parameter in PARAMETERS_NEEDING_EVIDENCE:
            item = evidence.get(parameter)
            if item is None:
                problems.append(f"{parameter}: no evidence quote")
                continue
            quote_text = by_id.get(item["quote"])
            if quote_text is None:
                problems.append(f"{parameter}: names quote {item['quote']}, which the era lacks")
            elif normalise(item["says"]) not in quote_text:
                problems.append(f"{parameter}: quote {item['quote']} does not say {item['says']!r}")
        for quote_id, share in SHARE_LINE_QUOTES.items():
            if quote_id not in by_id:
                problems.append(f"no quote {quote_id} for {share}")
    return (not problems, problems)


def _era_from_raw(raw: dict[str, Any], root: Path) -> RuleEra:
    verified, problems = verify_era(raw, root)
    files = manifest_files(root)
    spouse_raw = raw.get("spouse")
    spouse = None
    if spouse_raw is not None:
        num, den = spouse_raw["floor"]
        spouse = SpouseRule(
            spouse_raw["mode"],
            int(num),
            int(den),
            bool(spouse_raw["requires_election"]),
            spouse_raw["applies_to"],
        )
    quotes = []
    for q in raw.get("quotes") or []:
        entry = files.get(q["file"])
        quotes.append(
            Quote(
                q["id"],
                q["source"],
                q["file"],
                q["text"],
                entry.url if entry else "",
                entry.sha256 if entry else "",
            )
        )
    return RuleEra(
        id=raw["id"],
        title=raw["title"],
        start=date.fromisoformat(raw["from"]),
        end=date.fromisoformat(raw["to"]) if raw.get("to") else None,
        note=raw.get("note") or raw.get("to_reason") or "",
        spouse=spouse,
        descendants=raw.get("descendants"),
        quotes=tuple(quotes),
        verified=verified,
        problems=tuple(problems),
    )


def load_rules(root: Path = REPO_ROOT) -> RuleBook:
    path = root / "rules" / "georgia.json"
    raw_bytes = path.read_bytes()
    data: dict[str, Any] = json.loads(raw_bytes)
    eras = tuple(_era_from_raw(raw, root) for raw in data["eras"])
    return RuleBook(eras=eras, sha256=hashlib.sha256(raw_bytes).hexdigest())
