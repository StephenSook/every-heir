"""docs/law.md: the Georgia rules the engine applies, written from rules/georgia.json.

Each rule era gets a row (its dates, what the engine does under it and its status) and a section
with its note and every quote word for word, with the cite, the source URL and the source file's
SHA-256. The words describing what the engine does follow engine.plan_shares, spouse_takes and
the refusal reasons, and every refusal code named is one docs/refusals.json lists.
"""

from __future__ import annotations

import hashlib
import json
import re
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any

from everyheir.quotes import manifest_files
from everyheir.rules import (
    PERSON_CHECK_FIELDS,
    REPO_ROOT,
    Quote,
    RuleBook,
    RuleEra,
    SpouseRule,
    SurvivorshipRule,
    quotes_digest,
    rule_digest,
)

OUTPUT = "docs/law.md"
HEADER = (
    "<!-- Written by scripts/write_law.py from rules/georgia.json. Don't edit it by hand:"
    " run `uv run python scripts/write_law.py`. -->"
)
# A note in the rules file can name research kept outside the repo. The page leaves that out.
OUTSIDE = re.compile(r" \([^()]*kept outside the repo\)")


def public_note(note: str) -> str:
    return OUTSIDE.sub("", note)


def _fraction(num: int, den: int) -> str:
    return str(Fraction(num, den))


def spouse_words(rule: SpouseRule) -> str:
    floor = _fraction(rule.floor_num, rule.floor_den)
    words = [
        "With descendants, the spouse counts as one more child line and takes that share, but"
        f" never less than {floor}."
    ]
    if rule.requires_election:
        words.append(
            "A widow takes it only when the record shows she elected a child's part. After"
            " dower, or with no election, the land goes to the descendants. An unknown election"
            " is refused (`election_unknown`)."
        )
    if rule.applies_to == "widow":
        words.append("The rule covers widows only, so a husband is refused (`spouse_not_covered`).")
    for count in rule.unsettled_line_counts:
        words.append(
            f"With exactly {count} child lines and a spouse who takes, the death is refused"
            " (`shares_count_unsettled`): whether the statute's count of shares includes the"
            " spouse isn't settled, and the two readings give different shares."
        )
    return " ".join(words)


def does(era: RuleEra) -> str:
    if era.gap_code:
        return f"Refuses every death in these dates (`{era.gap_code}`)."
    if not era.verified or era.spouse is None:
        return "Refuses every death in these dates (`unverified_era`)."
    if NEAREST_DEGREE not in {q.id for q in era.quotes}:
        return spouse_words(era.spouse)
    return (
        f"{spouse_words(era.spouse)} With no spouse and no line of descent, the nearest relatives"
        " take by degree: the parents, then the siblings and their lines, then the grandparents,"
        " then the uncles and aunts and their children, then the fewest steps up and down."
    )


def status(era: RuleEra) -> str:
    if era.gap_code:
        return f"Refused: {era.gap_reason}."
    if not era.verified:
        return f"Not verified: {', '.join(era.problems)}."
    if not era.person_checked:
        return UNCHECKED
    return "Verified, with a recorded check."


NEAREST_DEGREE = "nearest-degree"
UNCHECKED = "Verified, but no check is recorded yet, so it's refused on the release path."
DELEGATED_BY = "a Claude session Stephen delegated the check to"


@cache
def _raw_rules() -> tuple[str, dict[str, dict[str, Any]]]:
    """(SHA-256, each era and survivorship rule by id) as rules/georgia.json writes it."""
    raw_bytes = (REPO_ROOT / "rules" / "georgia.json").read_bytes()
    data = json.loads(raw_bytes)
    by_id = {r["id"]: r for r in [*data["eras"], *(data.get("survivorship") or [])]}
    return hashlib.sha256(raw_bytes).hexdigest(), by_id


def counted_checks(raw: dict[str, Any], root: Path = REPO_ROOT) -> list[dict[str, Any]]:
    """The recorded checks of one era or survivorship rule that still count, by the same test
    as rules.check_people: every field there, known quotes, and both digests still matching."""
    quotes: list[dict[str, Any]] = raw.get("quotes") or []
    known = {q["id"] for q in quotes}
    current = rule_digest(raw, manifest_files(root))
    return [
        c
        for c in raw.get("person_checks") or []
        if not c.get("superseded")
        and all(c.get(f) for f in PERSON_CHECK_FIELDS)
        and (c.get("words") or c.get("delegation_words"))
        and set(c["quotes"]) <= known
        and quotes_digest(quotes, c["quotes"]) == c["quotes_sha256"]
        and c["rule_sha256"] == current
    ]


def _which(quotes: list[dict[str, Any]], checked: list[str]) -> str:
    left = list(dict.fromkeys(q["cite"] for q in quotes if q["id"] not in checked))
    if not left:
        return "every quote"
    if len(left) == 1:
        return f"every quote except the {left[0]} one"
    named = list(dict.fromkeys(q["cite"] for q in quotes if q["id"] in checked))
    return "the " + ", ".join(named) + " quotes"


def checked_words(raw: dict[str, Any], root: Path = REPO_ROOT) -> str:
    """Who checked this era's quotes and when, from the checks that still count."""
    quotes: list[dict[str, Any]] = raw.get("quotes") or []
    said: list[str] = []
    for check in counted_checks(raw, root):
        which, when = _which(quotes, check["quotes"]), check["checked_at"]
        if check.get("delegation_words"):
            verb = "was also cross-checked" if said else "was cross-checked"
            said.append(f"{which} {verb} by {DELEGATED_BY}, on {when}.")
        else:
            verb = "also read" if said else "read"
            said.append(f"{check['checked_by']} {verb} {which}, on {when}.")
    if not said:
        return UNCHECKED
    first = said[0]
    return " ".join([f"Verified, and {first}", *said[1:], *earlier_words(raw)])


def earlier_words(raw: dict[str, Any]) -> list[str]:
    """Who read or cross-checked this era's quotes before its quotes changed: the checks marked
    superseded, which no longer count."""
    quotes: list[dict[str, Any]] = raw.get("quotes") or []
    earlier = [c for c in raw.get("person_checks") or [] if c.get("superseded")]
    out = []
    for when in sorted({c["superseded"] for c in earlier}):
        parts = []
        for check in (c for c in earlier if c["superseded"] == when):
            named = list(dict.fromkeys(q["cite"] for q in quotes if q["id"] in check["quotes"]))
            which = "the " + ", ".join(named) + " quotes"
            if check.get("delegation_words"):
                parts.append(
                    f"{which} were cross-checked by {DELEGATED_BY}, on {check['checked_at']}"
                )
            else:
                parts.append(f"{check['checked_by']} read {which}, on {check['checked_at']}")
        out.append(f"Before the era's quotes changed on {when}, " + ", and ".join(parts) + ".")
    return out


def _status_line(era: RuleEra) -> str:
    if era.gap_code or not era.verified or not era.person_checked:
        return status(era)
    return checked_words(_raw_rules()[1][era.id])


def _blockquote(value: str) -> list[str]:
    return [f"> {line}" if line.strip() else ">" for line in value.strip().splitlines()]


def _quote(q: Quote) -> list[str]:
    return [
        *_blockquote(q.reading_text),
        "",
        f"[{q.cite}]({q.url}), source file `{q.file}`, SHA-256 `{q.sha256}`.",
        "",
    ]


def _dates(start: object, end: object) -> str:
    return f"from {start}" + (f" until {end}" if end is not None else ", still in force")


def _era_section(era: RuleEra) -> list[str]:
    said = _status_line(era)
    lines = [f"## {era.title}", "", f"`{era.id}`, {_dates(era.start, era.end)}. {said}", ""]
    note = public_note(era.note)
    if note:
        lines += [note, ""]
    lines += [does(era), ""]
    for q in era.quotes:
        lines += _quote(q)
    return lines


def _survivorship_section(rule: SurvivorshipRule) -> list[str]:
    said = (
        checked_words(_raw_rules()[1][rule.id])
        if rule.verified and rule.person_checked
        else "No check is recorded yet, so it's refused on the release path."
    )
    return [
        f"## {rule.title}",
        "",
        f"`{rule.id}`, {_dates(rule.start, rule.end)}. {said}",
        "",
        "When the record shows two people died and no evidence shows who died first, each"
        " estate is settled as if its owner outlived the other. A death in dates no single"
        " read rule covers is refused (`simultaneous_death_rule_unread`). When the record"
        " doesn't show whether an heir outlived the person who died, that death is refused"
        " (`survivorship_unclear`).",
        "",
        *_quote(rule.quote),
    ]


def render(book: RuleBook) -> str:
    if _raw_rules()[0] != book.sha256:
        raise ValueError("rules/georgia.json is not the file this rule book was read from")
    degree = ", ".join(f"`{e.id}`" for e in book.eras if NEAREST_DEGREE in {q.id for q in e.quotes})
    lines = [
        HEADER,
        "",
        "# The Georgia law Every Heir applies",
        "",
        "Georgia only. This is information, not legal advice.",
        "",
        "Every Heir settles each death under the Georgia rule in force on the day of death. This"
        " page lists each rule era the engine knows, what it does under that era, and the"
        " statute text the era rests on, quoted word for word from the source. It's written"
        f" from `rules/georgia.json`, SHA-256 `{book.sha256}`.",
        "",
        "Under every era the engine works the same way:",
        "",
        "- With no descendants, a surviving spouse takes the whole estate when the era's rule"
        " covers them. An era that covers widows only refuses a husband (`spouse_not_covered`).",
        "- What's left after the spouse's share splits equally among the child lines. A child"
        " who died first but left descendants is still a line, and that line's share passes"
        " down to them the same way.",
        "- When every child died first and no spouse survived: if a child's descendants survive,"
        " the death is refused (`all_children_predeceased`), because the statute's rule for that"
        " case isn't modeled. If no descendant survives, an era that quotes the nearest-degree"
        f" rule ({degree}) settles it on the nearest relatives by degree ([one page per"
        " rule](remote-heirs/README.md)), and an earlier era that settles deaths refuses it"
        " (`no_heirs_in_scope`),"
        " because it covers only a spouse and descendants.",
        "- The shares of each death must add up to exactly 1, or the death rolls back.",
        "",
        "Every refusal code, with a plain reason and a fix, is on [refusals.md](refusals.md)"
        " (data: [refusals.json](refusals.json)).",
        "",
        "| Era | From | Before | What the engine does | Status |",
        "| --- | --- | --- | --- | --- |",
    ]
    for era in book.eras:
        end = str(era.end) if era.end is not None else "still in force"
        lines.append(f"| `{era.id}` | {era.start} | {end} | {does(era)} | {status(era)} |")
    lines.append("")
    for era in book.eras:
        lines += _era_section(era)
    for rule in book.survivorship:
        lines += _survivorship_section(rule)
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines) + "\n"
