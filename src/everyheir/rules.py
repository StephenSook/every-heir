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
    # Child-line counts at which the statute's share count reads two ways (does "the shares"
    # count the spouse?). The engine refuses these counts until a court settles the reading.
    unsettled_line_counts: tuple[int, ...] = ()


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
    person_checked: bool = False
    person_problems: tuple[str, ...] = field(default=())
    # A gap era holds no rule: every death inside it is refused with this code and reason,
    # because the sources disagree about which rule applies there.
    gap_code: str | None = None
    gap_reason: str = ""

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
    gap = raw.get("gap")
    if gap is not None:
        if not (gap.get("code") and gap.get("reason")):
            problems.append("gap: needs a code and a reason")
        if raw.get("spouse") is not None or raw.get("descendants") is not None:
            problems.append("gap: a gap era holds no rule")
    elif not quotes:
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
        needed = list(PARAMETERS_NEEDING_EVIDENCE)
        if spouse.get("unsettled_line_counts"):
            needed.append("spouse.unsettled_line_counts")
        for parameter in needed[len(PARAMETERS_NEEDING_EVIDENCE) :]:
            item = evidence.get(parameter)
            if item is None:
                problems.append(f"{parameter}: no evidence quote")
            elif normalise(item["says"]) not in by_id.get(item["quote"], ""):
                problems.append(f"{parameter}: quote {item['quote']} does not say {item['says']!r}")
        for quote_id, share in SHARE_LINE_QUOTES.items():
            if quote_id not in by_id:
                problems.append(f"no quote {quote_id} for {share}")
    return (not problems, problems)


PERSON_CHECK_FIELDS = ("checked_by", "checked_at", "method", "quotes", "quotes_sha256")


def quotes_digest(quotes: list[dict[str, Any]], ids: list[str]) -> str:
    """SHA-256 over the listed quotes' id, file and text, each part length-prefixed."""
    by_id = {q["id"]: q for q in quotes}
    digest = hashlib.sha256()
    for quote_id in ids:
        quote = by_id[quote_id]
        for part in (quote["id"], quote["file"], quote["text"]):
            data = part.encode("utf-8")
            digest.update(f"{len(data)}:".encode())
            digest.update(data)
    return digest.hexdigest()


def check_people(raw: dict[str, Any]) -> tuple[bool, list[str]]:
    """Has a person checked every quote of this era, against the text it carries now?

    A check names who, when, how, in whose words, which quotes, and the digest of those quotes
    at the time. A check whose digest no longer matches does not count, so editing a quote
    after it was checked takes the era off the release path until it is checked again.
    """
    quotes: list[dict[str, Any]] = raw.get("quotes") or []
    if not quotes:
        return False, ["no quotes to check"]
    known = {q["id"] for q in quotes}
    problems: list[str] = []
    covered: set[str] = set()
    for number, check in enumerate(raw.get("person_checks") or [], start=1):
        who = check.get("checked_by", f"check {number}")
        missing = [f for f in PERSON_CHECK_FIELDS if not check.get(f)]
        if not (check.get("words") or check.get("delegation_words")):
            missing.append("words")
        if missing:
            problems.append(f"person check by {who} lacks {', '.join(missing)}")
            continue
        unknown = [q for q in check["quotes"] if q not in known]
        if unknown:
            problems.append(f"person check by {who} names unknown quotes {unknown}")
            continue
        if quotes_digest(quotes, check["quotes"]) != check["quotes_sha256"]:
            problems.append(f"person check by {who}: the quotes changed since it was recorded")
            continue
        covered.update(check["quotes"])
    uncovered = sorted(known - covered)
    if uncovered:
        problems.append(f"no person has checked quotes {uncovered}")
    return not problems, problems


def _era_from_raw(raw: dict[str, Any], root: Path) -> RuleEra:
    verified, problems = verify_era(raw, root)
    person_checked, person_problems = check_people(raw)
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
            tuple(int(n) for n in spouse_raw.get("unsettled_line_counts") or ()),
        )
    gap = raw.get("gap") or {}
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
        person_checked=person_checked,
        person_problems=tuple(person_problems),
        gap_code=gap.get("code"),
        gap_reason=gap.get("reason", ""),
    )


def load_rules(root: Path = REPO_ROOT) -> RuleBook:
    path = root / "rules" / "georgia.json"
    raw_bytes = path.read_bytes()
    data: dict[str, Any] = json.loads(raw_bytes)
    eras = tuple(_era_from_raw(raw, root) for raw in data["eras"])
    return RuleBook(eras=eras, sha256=hashlib.sha256(raw_bytes).hexdigest())
