"""Georgia intestacy rule eras, each proved by its own verbatim quotes when it loads."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from everyheir.quotes import (
    SNIPPET_LABEL,
    SourceFile,
    check_quote,
    is_pin,
    manifest_files,
    normalise,
    reading_text,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
RULE_SOURCE_KINDS = frozenset({"statute", "session-law"})
SPOUSE_MODES = frozenset({"share_with_child_lines", "child_part_if_elected"})
SPOUSE_APPLIES_TO = frozenset({"either", "widow"})
# Where an era's start date comes from: the statute's own effective date (the default), the
# date the verified sources begin although the rule is older ("coverage"), or the date the
# courts applied ("court"). Only the last two may rest on a date quote from a note or opinion.
START_BASES = frozenset({"statute", "coverage", "court"})
QUOTE_USES = frozenset({"rule", "date"})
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
    # The rules file's own label for the quote, used as link text. The URL is the link target.
    cite: str
    # The text with scan line-break hyphens joined (quotes.reading_text). Never checked against
    # the source: `text` is.
    reading_text: str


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


SURVIVORSHIP_RULES = frozenset({"each_as_if_survived"})


@dataclass(frozen=True)
class SurvivorshipRule:
    """A dated rule for two deaths whose order the record cannot show (simultaneous deaths)."""

    id: str
    title: str
    start: date
    end: date | None
    rule: str
    quote: Quote
    cite: str
    verified: bool
    problems: tuple[str, ...] = field(default=())
    person_checked: bool = False
    person_problems: tuple[str, ...] = field(default=())

    def covers(self, died_from: date, died_to: date) -> bool:
        return self.start <= died_from and (self.end is None or died_to < self.end)


@dataclass(frozen=True)
class RuleBook:
    eras: tuple[RuleEra, ...]
    sha256: str
    survivorship: tuple[SurvivorshipRule, ...] = ()

    def era(self, era_id: str) -> RuleEra:
        for era in self.eras:
            if era.id == era_id:
                return era
        raise KeyError(era_id)

    def covering(self, died_from: date, died_to: date) -> list[RuleEra]:
        return [e for e in self.eras if e.covers(died_from, died_to)]

    def overlapping(self, died_from: date, died_to: date) -> list[RuleEra]:
        return [e for e in self.eras if e.overlaps(died_from, died_to)]

    def survivorship_covering(self, died_from: date, died_to: date) -> list[SurvivorshipRule]:
        return [r for r in self.survivorship if r.covers(died_from, died_to)]


def _evidence_items(item: Any) -> list[dict[str, Any]]:
    """One evidence entry, or several (one per edition of the Code the era spans)."""
    if isinstance(item, list):
        return item
    return [item] if isinstance(item, dict) else []


def _check_evidence(
    parameter: str, items: list[dict[str, Any]], usable: dict[str, str], date_text: dict[str, str]
) -> list[str]:
    """Each evidence item must name a usable quote and a non-empty phrase that quote states."""
    problems: list[str] = []
    if not items:
        problems.append(f"{parameter}: no evidence quote")
    for item in items:
        if not normalise(item.get("says") or ""):
            problems.append(f"{parameter}: evidence from quote {item['quote']} says nothing")
            continue
        quote_text = usable.get(item["quote"])
        if quote_text is None:
            why = "a date quote" if item["quote"] in date_text else "which the era lacks"
            problems.append(f"{parameter}: names quote {item['quote']}, {why}")
        elif normalise(item["says"]) not in quote_text:
            problems.append(f"{parameter}: quote {item['quote']} does not say {item['says']!r}")
    return problems


def _pinned_file_problems(root: Path, entry: SourceFile, label: str) -> list[str]:
    """A file an era rests on must be readable, match its pin, and, for a PDF source, carry the
    PDF's own pinned hash too."""
    problems = []
    if entry.is_pdf_text and not is_pin(entry.origin_sha256):
        problems.append(f"{label} has no pinned origin hash for its PDF")
    path = root / entry.path
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return [*problems, f"{label} file {entry.path} is missing"]
    except OSError as error:
        return [*problems, f"{label} file {entry.path} can't be read: {error.strerror}"]
    if not entry.sha256 or hashlib.sha256(data).hexdigest() != entry.sha256:
        problems.append(f"{label} file {entry.path} does not match its pin")
    return problems


def verify_era(raw: dict[str, Any], root: Path) -> tuple[bool, list[str]]:
    """Check an era against its sources. Returns (verified, problems).

    A quote's `use` is `rule` (the default) or `date`. A rule quote must be statute text from a
    statute or session-law source. A date quote may come from an editor's note or a court
    opinion, and it can only date the era's start, and only when `start_basis` says the start
    is not a statute's own effective date. One exception: a date quote printed in the official
    session laws (an act's approval line) may date a statute start, because a default
    effective-date rule needs the approval date it counts from.
    """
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
    start_basis = raw.get("start_basis", "statute")
    if start_basis not in START_BASES:
        problems.append(f"start_basis {start_basis!r} is not one of {sorted(START_BASES)}")
    elif start_basis != "statute" and not raw.get("start_note"):
        problems.append(f"start_basis {start_basis}: needs a start_note saying why")
    files = manifest_files(root)
    listed = raw.get("coverage_sources")
    named_sources = set(listed) if isinstance(listed, list) else set()
    rule_text: dict[str, str] = {}
    date_text: dict[str, str] = {}
    session_dates: dict[str, str] = {}
    for quote in quotes:
        use = quote.get("use", "rule")
        if use not in QUOTE_USES:
            problems.append(f"quote {quote['id']}: use {use!r} is not one of {sorted(QUOTE_USES)}")
        entry = files.get(quote["file"])
        if use == "rule" and entry is not None:
            if entry.kind not in RULE_SOURCE_KINDS:
                problems.append(
                    f"quote {quote['id']}: {entry.kind} is not a primary source for a rule"
                )
            if entry.span != "statute":
                problems.append(
                    f"quote {quote['id']}: {entry.path} is {entry.span}, not statute text"
                )
        if entry is not None and entry.is_pdf_text:
            if not is_pin(entry.origin_sha256):
                problems.append(
                    f"quote {quote['id']}: {entry.source_id} has no pinned origin hash for its PDF"
                )
            # A PDF source's pins reach the digest through coverage_sources, which hashes every
            # listed source the same way whatever its store.
            if entry.source_id not in named_sources:
                problems.append(
                    f"quote {quote['id']}: {entry.source_id} is a PDF source, so coverage_sources"
                    " must name it"
                )
        for problem in check_quote(root, quote["file"], quote["source"], quote["text"]):
            problems.append(f"quote {quote['id']}: {problem}")
        cite = quote.get("cite")
        if (
            entry
            and entry.is_snippet
            and not (isinstance(cite, str) and cite.endswith(SNIPPET_LABEL))
        ):
            problems.append(f"quote {quote['id']}: cite must end with {SNIPPET_LABEL}")
        others = quote.get("also_in", [])
        if not isinstance(others, list):
            problems.append(f"quote {quote['id']}: also_in must be a list of snippet files")
        else:
            for path in others:
                other = files.get(path) if isinstance(path, str) else None
                if other is None or not other.is_snippet or other == entry:
                    problems.append(f"quote {quote['id']}: {path!r} must name another snippet file")
                    continue
                for problem in check_quote(root, path, other.source_id, quote["text"]):
                    problems.append(f"quote {quote['id']}: {problem}")
        (date_text if use == "date" else rule_text)[quote["id"]] = normalise(quote["text"])
        if use == "date" and entry is not None and entry.kind == "session-law":
            session_dates[quote["id"]] = normalise(quote["text"])

    spouse = raw.get("spouse")
    if spouse is not None:
        if spouse["mode"] not in SPOUSE_MODES:
            problems.append(f"spouse.mode {spouse['mode']!r} is not a mode the engine applies")
        if spouse["applies_to"] not in SPOUSE_APPLIES_TO:
            problems.append(f"spouse.applies_to {spouse['applies_to']!r} is not understood")
        evidence: dict[str, Any] = raw.get("evidence") or {}
        needed = list(PARAMETERS_NEEDING_EVIDENCE)
        if spouse.get("unsettled_line_counts"):
            needed.append("spouse.unsettled_line_counts")
        for parameter in needed:
            usable = dict(rule_text)
            if parameter == "from":
                usable.update(date_text if start_basis != "statute" else session_dates)
            items = _evidence_items(evidence.get(parameter))
            problems.extend(_check_evidence(parameter, items, usable, date_text))
        for quote_id, share in SHARE_LINE_QUOTES.items():
            if quote_id not in rule_text:
                problems.append(f"no quote {quote_id} for {share}")
    # Statute text an era's dates rest on beyond its own section, such as the act that left it
    # unchanged. Each phrase must be in its quote, like any other evidence.
    coverage = (raw.get("evidence") or {}).get("coverage")
    if coverage is not None:
        problems.extend(
            _check_evidence("coverage", _evidence_items(coverage), rule_text, date_text)
        )
    # An era whose dates rest on other documents names them. They must be manifest sources, the
    # coverage evidence must quote them, and rule_digest binds their pinned files.
    named = raw.get("coverage_sources")
    if named is not None:
        known_sources = {f.source_id for f in files.values()}
        if not (isinstance(named, list) and named):
            problems.append("coverage_sources: must list the sources the era's dates rest on")
            named = []
        for source_id in named:
            if source_id not in known_sources:
                problems.append(
                    f"coverage_sources: {source_id} is not a source in sources/manifest.json"
                )
                continue
            # The dates rest on these files, so each must be present and match its pin.
            for entry in (f for f in files.values() if f.source_id == source_id):
                problems.extend(
                    _pinned_file_problems(root, entry, f"coverage_sources: {source_id}")
                )
        if coverage is None:
            problems.append("coverage: no evidence quote")
        quote_sources = {q["id"]: q.get("source") for q in quotes}
        for item in _evidence_items(coverage):
            if quote_sources.get(item.get("quote")) not in named:
                problems.append(
                    f"coverage: quote {item.get('quote')} is not from a coverage source"
                )
    return (not problems, problems)


def verify_survivorship(raw: dict[str, Any], root: Path) -> tuple[bool, list[str]]:
    """Check a survivorship rule the way an era is checked: every quote is statute text found
    verbatim in its pinned source, and both the start date and the rule rest on a phrase their
    quote states. Returns (verified, problems)."""
    _, problems = verify_era({"quotes": raw.get("quotes") or []}, root)
    rule = raw.get("rule")
    if rule not in SURVIVORSHIP_RULES:
        problems.append(f"rule {rule!r} is not a survivorship rule the engine applies")
    quotes: list[dict[str, Any]] = raw.get("quotes") or []
    for quote in quotes:
        if quote.get("use", "rule") != "rule":
            problems.append(f"quote {quote['id']}: a survivorship rule quotes statute text only")
    usable = {q["id"]: normalise(q["text"]) for q in quotes}
    evidence: dict[str, Any] = raw.get("evidence") or {}
    for parameter in ("from", "rule"):
        items = _evidence_items(evidence.get(parameter))
        problems.extend(_check_evidence(parameter, items, usable, {}))
    return not problems, problems


PERSON_CHECK_FIELDS = (
    "checked_by",
    "checked_at",
    "method",
    "quotes",
    "quotes_sha256",
    "rule_sha256",
)
# Era fields a person check is NOT bound to: prose, and the checks themselves. Every other
# field is bound, so a field added later is bound until someone decides otherwise.
UNBOUND_ERA_FIELDS = frozenset({"title", "note", "to_reason", "start_note", "person_checks"})


def rule_digest(raw: dict[str, Any], files: dict[str, SourceFile]) -> str:
    """SHA-256 of the era as the engine runs it: every bound field (dates, spouse rule,
    descendants rule, evidence, quotes), the pinned digest of each quoted source file, and the
    pinned digest of each source named in coverage_sources. For a PDF source both the text's
    digest and the PDF's own are bound.

    A person check records this digest, so changing a rule value under unchanged quotes (a
    spouse floor of 4/3, say) or re-pinning a quoted file takes the era off the release path.
    """
    body = {k: v for k, v in raw.items() if k not in UNBOUND_ERA_FIELDS}
    body["quotes"] = [
        {**q, "file_sha256": files[q["file"]].sha256 if q["file"] in files else None}
        for q in raw.get("quotes") or []
    ]
    for q in body["quotes"]:
        # A quote from a PDF source binds the PDF's own hash too. Other quotes add no key, so
        # their eras keep the digest their person checks recorded.
        entry = files.get(q["file"])
        if entry is not None and entry.is_pdf_text:
            # Always present for a PDF source, even blank, so blanking it can't rebuild a digest
            # from before origin hashes were bound.
            q["file_origin_sha256"] = entry.origin_sha256
        others = q.get("also_in")
        if isinstance(others, list):
            q["also_in_sha256"] = [
                files[p].sha256 for p in others if isinstance(p, str) and p in files
            ]
    named = raw.get("coverage_sources")
    if isinstance(named, list):
        body["coverage_sources_sha256"] = {
            # Always the pair, whatever the source's store, so rewriting a PDF source as a
            # plain file can't rebuild a digest from before origin hashes were bound.
            source_id: sorted(
                [f.sha256, f.origin_sha256] for f in files.values() if f.source_id == source_id
            )
            for source_id in named
            if isinstance(source_id, str)
        }
    data = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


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


def _iso_day(value: object) -> bool:
    """Is this a YYYY-MM-DD date string?"""
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def check_people(raw: dict[str, Any], root: Path = REPO_ROOT) -> tuple[bool, list[str]]:
    """Does a recorded check cover every quote of this era, against the era it carries now?

    A check names who, when, how, in whose words, which quotes, the digest of those quotes, and
    the digest of the whole executable era (rule_digest) at the time. A check whose digests no
    longer match does not count, so editing a quote or a rule value after it was checked takes
    the era off the release path until it is checked again.

    A check marked "superseded" (the date its era changed under it) is kept as a record of who
    read what before, and neither counts nor blocks, as long as it still says who read which of
    the era's quotes, when, and in whose words: the law page names them.
    """
    quotes: list[dict[str, Any]] = raw.get("quotes") or []
    if not quotes:
        return False, ["no quotes to check"]
    current_rule = rule_digest(raw, manifest_files(root))
    known = {q["id"] for q in quotes}
    problems: list[str] = []
    covered: set[str] = set()
    for number, check in enumerate(raw.get("person_checks") or [], start=1):
        who = check.get("checked_by", f"check {number}")
        named = check.get("quotes")
        if named is not None and not (
            isinstance(named, list) and all(isinstance(q, str) for q in named)
        ):
            kind = "superseded check" if check.get("superseded") else "check"
            problems.append(f"the {kind} by {who} names its quotes as something other than a list")
            continue
        if "superseded" in check and not _iso_day(check["superseded"]):
            problems.append(f"the superseded check by {who} gives no date it was superseded")
            continue
        if check.get("superseded"):
            lacking = [f for f in ("checked_by", "checked_at", "quotes") if not check.get(f)]
            if not (check.get("words") or check.get("delegation_words")):
                lacking.append("words")
            if lacking:
                problems.append(f"the superseded check by {who} lacks {', '.join(lacking)}")
            elif not set(check["quotes"]) <= known:
                problems.append(f"the superseded check by {who} names quotes the era lacks")
            continue
        missing = [f for f in PERSON_CHECK_FIELDS if not check.get(f)]
        if not (check.get("words") or check.get("delegation_words")):
            missing.append("words")
        if missing:
            problems.append(f"the check by {who} lacks {', '.join(missing)}")
            continue
        unknown = [q for q in check["quotes"] if q not in known]
        if unknown:
            problems.append(f"the check by {who} names unknown quotes {unknown}")
            continue
        if quotes_digest(quotes, check["quotes"]) != check["quotes_sha256"]:
            problems.append(f"the check by {who}: the quotes changed since it was recorded")
            continue
        if check["rule_sha256"] != current_rule:
            problems.append(
                f"the check by {who}: the era's rule values changed since it was recorded"
            )
            continue
        covered.update(check["quotes"])
    uncovered = sorted(known - covered)
    if uncovered:
        problems.append(f"no recorded check covers quotes {uncovered}")
    return not problems, problems


def _era_from_raw(raw: dict[str, Any], root: Path) -> RuleEra:
    verified, problems = verify_era(raw, root)
    person_checked, person_problems = check_people(raw, root)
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
    quotes = [_quote(q, files) for q in raw.get("quotes") or []]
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


def _quote(q: dict[str, Any], files: dict[str, SourceFile]) -> Quote:
    entry = files.get(q["file"])
    return Quote(
        q["id"],
        q["source"],
        q["file"],
        q["text"],
        entry.url if entry else "",
        entry.sha256 if entry else "",
        q.get("cite") or "",
        reading_text(q["text"], entry.reading if entry else ""),
    )


def _survivorship_from_raw(raw: dict[str, Any], root: Path) -> SurvivorshipRule:
    verified, problems = verify_survivorship(raw, root)
    person_checked, person_problems = check_people(raw, root)
    files = manifest_files(root)
    named = ((raw.get("evidence") or {}).get("rule") or {}).get("quote")
    stated = next((q for q in raw.get("quotes") or [] if q["id"] == named), None)
    if stated is None:
        verified = False
        problems.append("rule: no quote states the rule")
        stated = {"id": "", "source": "", "file": "", "text": ""}
    return SurvivorshipRule(
        id=raw["id"],
        title=raw["title"],
        start=date.fromisoformat(raw["from"]),
        end=date.fromisoformat(raw["to"]) if raw.get("to") else None,
        rule=raw.get("rule") or "",
        quote=_quote(stated, files),
        cite=stated.get("cite") or "",
        verified=verified,
        problems=tuple(problems),
        person_checked=person_checked,
        person_problems=tuple(person_problems),
    )


def load_rules(root: Path = REPO_ROOT) -> RuleBook:
    path = root / "rules" / "georgia.json"
    raw_bytes = path.read_bytes()
    data: dict[str, Any] = json.loads(raw_bytes)
    eras = tuple(_era_from_raw(raw, root) for raw in data["eras"])
    survivorship = tuple(_survivorship_from_raw(r, root) for r in data.get("survivorship") or [])
    return RuleBook(
        eras=eras, sha256=hashlib.sha256(raw_bytes).hexdigest(), survivorship=survivorship
    )
