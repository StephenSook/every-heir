"""docs/law.md: the Georgia rules the engine applies, written from rules/georgia.json.

Each rule era gets a row (its dates, what the engine does under it and its status) and a section
with its note and every quote word for word, with the cite, the source URL and the source file's
SHA-256. The words describing what the engine does follow engine.plan_shares, spouse_takes and
the refusal reasons, and every refusal code named is one docs/refusals.json lists.
"""

from __future__ import annotations

import re
from fractions import Fraction

from everyheir.rules import Quote, RuleBook, RuleEra, SpouseRule, SurvivorshipRule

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
    return spouse_words(era.spouse)


def status(era: RuleEra) -> str:
    if era.gap_code:
        return f"Refused: {era.gap_reason}."
    if not era.verified:
        return f"Not verified: {', '.join(era.problems)}."
    if not era.person_checked:
        return "Verified, not yet checked by a person, so refused on the release path."
    return "Verified, and each quote checked by a person."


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
    lines = [f"## {era.title}", "", f"`{era.id}`, {_dates(era.start, era.end)}. {status(era)}", ""]
    note = public_note(era.note)
    if note:
        lines += [note, ""]
    lines += [does(era), ""]
    for q in era.quotes:
        lines += _quote(q)
    return lines


def _survivorship_section(rule: SurvivorshipRule) -> list[str]:
    return [
        f"## {rule.title}",
        "",
        f"`{rule.id}`, {_dates(rule.start, rule.end)}. "
        + (
            "Verified, and checked by a person."
            if rule.verified and rule.person_checked
            else "Not yet checked by a person, so refused on the release path."
        ),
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
        "- With no descendants, a surviving spouse takes the whole estate.",
        "- What's left after the spouse's share splits equally among the child lines. A child"
        " who died first but left descendants is still a line, and that line's share passes"
        " down to them the same way.",
        "- When every child died first and no spouse survived, the death is refused"
        " (`all_children_predeceased`), because the statute's nearest-degree rule for that case"
        " isn't modeled.",
        "- The shares of each death must add up to exactly 1, or the death rolls back.",
        "",
        "Every refusal code, with a plain reason and a fix, is in [refusals.json](refusals.json).",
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
