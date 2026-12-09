"""Each refusal code has one plain reason and one fix.

The table reads engine.py for codes passed to Reason, Refused or refuse. It adds codes from
the rule book, client, court check, holdings reads, model tools and phone store check.
It checks that the wording matches those codes. The writer saves the table to docs/refusals.json.

The wording lives here, outside the engine digest, so fixing a sentence does not change the
engine the held-out run was sealed against.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

from everyheir import engine
from everyheir.rules import REPO_ROOT, RuleBook, load_rules
from everyheir.states.refusals import WORDING as STATE_WORDING
from everyheir.states.rules import RuleBook as StateRuleBook

OUTPUT = "docs/refusals.json"
NO_FAMILY_FIX = "Nothing you can add changes this."
ALIVE_FIX = "Add a date when they were known to be alive, if the record shows one."

# The wording the model test was registered with (d897c19), where a code's wording changed since.
# Its prompts and tool replies were sent with these words, so they keep them. Everything else,
# the catalog included, uses WORDING.
REGISTERED_WORDING: dict[str, tuple[str, str]] = {
    "descent_too_deep": (
        "Someone sits more than 30 generations below this person, more than the engine follows.",
        NO_FAMILY_FIX + " The engine stops rather than leave someone out.",
    ),
    "born_after": (
        "A grandchild or later descendant was born after this person died. That case is not"
        " built yet, so the engine does not settle this death.",
        "Check the birth date.",
    ),
    "no_heirs_in_scope": (
        "No spouse or descendant survived. Other relatives, such as parents and siblings, are"
        " not covered yet.",
        NO_FAMILY_FIX + " This case is not built yet.",
    ),
    "not_person_checked": (
        "A person has not checked this rule's quotes yet, so results do not use it.",
        NO_FAMILY_FIX + " A person has to check the rule first.",
    ),
    "posthumous_child": (
        "A child was born after this person died. Children born after a death are not built yet.",
        NO_FAMILY_FIX + " This case is not built yet.",
    ),
    "two_lines_of_descent": (
        "Someone descends from this person by more than one line. That case is not built yet.",
        NO_FAMILY_FIX + " This case is not built yet.",
    ),
}

# code -> (reason, fix)
WORDING: dict[str, tuple[str, str]] = {
    "all_children_predeceased": (
        "Every child died before this person and no spouse survived. The rule for that case,"
        " where the nearest relatives take, is not built yet.",
        NO_FAMILY_FIX + " The engine stops here instead of guessing.",
    ),
    "bad_arguments": (
        "The tool's arguments don't match its schema: they aren't a JSON object, a field is"
        " missing or extra, or a value doesn't fit.",
        "Use the tool schema from tools/list.",
    ),
    "already_linked": (
        "This child is already linked to this parent.",
        "Enter each child link once.",
    ),
    "already_settled": (
        "This death's shares are already worked out.",
        "Edit the fact you want to change. The engine replays every death it already worked out.",
    ),
    "as_of_unclear": (
        "The record gives a range for when a person who held a share died. It does not show"
        " whether the share had passed by the date you asked about.",
        "Ask about a date before the range or from its last day onward.",
    ),
    "bad_date_range": (
        "A date range ends before it starts.",
        "Put the earlier date first.",
    ),
    "bad_value": (
        "A value is not in the form the engine takes.",
        "Check this entry's format.",
    ),
    "birth_unclear": (
        "A descendant's birth dates overlap the death, so the record does not show whether they"
        " were born before it.",
        "Narrow the birth dates if the record supports it. The engine will not guess.",
    ),
    "born_after": (
        "A grandchild, a later descendant or another relative was born after this person died."
        " That case is not built yet, so the engine does not settle this death.",
        "Check the birth date.",
    ),
    "spouse_born_after": (
        "A spouse's recorded birth comes after this person died, so they can't have been married"
        " at the death. The engine does not settle it.",
        "Check the spouse's birth date and the marriage.",
    ),
    "chain_too_deep": (
        "A share would pass through more than 30 deaths in a row, more than the engine follows.",
        NO_FAMILY_FIX + " The engine stops rather than cut a share's path short.",
    ),
    "child_born_before_parent": (
        "The child's birth dates end before the parent's begin.",
        "Check both birth dates.",
    ),
    "cycle": (
        "This link would make a person their own ancestor.",
        "Check which person is the parent.",
    ),
    "deaths_ordered": (
        "The dates already show who died first, so the two deaths are not simultaneous.",
        "Remove the simultaneous-death entry, or check the death dates.",
    ),
    "descent_too_deep": (
        "Someone sits more than 30 generations from this person, below them or above them and"
        " down, more than the engine follows.",
        NO_FAMILY_FIX + " The engine stops rather than leave someone out.",
    ),
    "duplicate_holding": (
        "This person already holds this tract.",
        "Enter each holding once.",
    ),
    "duplicate_person": (
        "A person with this id is already entered.",
        "Use a new id, or edit the person already entered.",
    ),
    "earlier_death_refused": (
        "An earlier death in this family was refused, so this one was not replayed.",
        "Fix the earlier death first.",
    ),
    "inheritance_unconfirmed": (
        "This person isn't confirmed as able to inherit from this parent.",
        "Link them only if they're a birth child of this parent, not adopted out, not born"
        " outside the marriage without proof, and not the parent's killer. The engine can't"
        " check these facts, so it doesn't work out shares through this link.",
    ),
    "already_married": (
        "These two people are already entered as married.",
        "Enter each marriage once.",
    ),
    "unknown_tract": (
        "No first owner was entered for this tract, so there's no share of it to read.",
        "Check the tract's id against the tracts you gave a first owner. To add a tract, start a"
        " new connection and enter the facts again.",
    ),
    "child_not_eligible": (
        "You answered No, so this child isn't counted in the shares.",
        "Remove this child's row to work out the shares without them, or answer Yes if they"
        " can inherit from this parent.",
    ),
    "hidden_characters": (
        "The text holds a character that doesn't show, such as a zero-width space, a direction"
        " mark or a control character.",
        "Enter the text again with only characters that show.",
    ),
    "instruction_like_text": (
        "The text reads like an instruction to a model, not a name, id or date from the facts.",
        "Enter only the name, id or date the facts give.",
    ),
    "text_too_long": (
        "The text is longer than any name, id, tract or date in the facts.",
        "Enter only the name, id or date the facts give.",
    ),
    "election_unknown": (
        "The record does not say whether the widow took dower or a child's part, and this"
        " era's rule depends on that choice.",
        "Add the widow's election if the record states it.",
    ),
    "era_span": (
        "The death dates cross the start of a new rule, so the engine cannot tell which rule"
        " applies.",
        "Narrow the death dates if the record supports it.",
    ),
    "facts_frozen": (
        "Shares are already worked out, so this needs to be an edit.",
        "An edit replays every worked-out death.",
    ),
    "no_death_date": (
        "This person has no recorded date of death.",
        "Add a death date or range from the record.",
    ),
    "no_era": (
        "No rule has been entered for a death on these dates.",
        NO_FAMILY_FIX + " This period is not covered yet.",
    ),
    "no_heirs_in_scope": (
        "No spouse, descendant or other relative in the record survived. For a death before"
        " 1998 the rules here cover only a spouse and descendants.",
        "For a death from 1998 on, add any relative the record shows survived, with the family"
        " links to them. For an earlier death nothing you can add changes this.",
    ),
    "no_living_descendants": (
        "No descendant is shown living, so the equal-split comparison has no one to split among.",
        ALIVE_FIX,
    ),
    "not_person_checked": (
        "This rule's quotes have no recorded check yet, so results do not use it.",
        NO_FAMILY_FIX + " The rule's quotes have to be checked first.",
    ),
    "owner_estate_unsettled": (
        "An owner had died by the date you asked about. The shares from that death are still"
        " unsettled.",
        "Settle that death before asking for shares on that date.",
    ),
    "posthumous_child": (
        "A child was born after this person died. From 1998 on such a child counts when the"
        " record shows the birth before the ten-month anniversary of the death and the child"
        " alive at least seven days after the birth, the engine's test for 120 hours of life."
        " For an earlier death that case is not built yet.",
        "Check the child's birth date, and add a day the child was known to be alive.",
    ),
    "settle_first": (
        "The deaths are not settled yet, so the graph has no owners to read.",
        "Enter every fact, then settle the deaths once.",
    ),
    "share_arithmetic_out_of_range": (
        "A share's numbers grew too large to work out exactly.",
        NO_FAMILY_FIX + " The engine stops rather than round.",
    ),
    "share_out_of_bounds": (
        "A worked-out share is not above 0 and at most 1, so the rule's values cannot be right.",
        NO_FAMILY_FIX + " The rule needs fixing.",
    ),
    "shares_count_unsettled": (
        "The law is not settled on whether the spouse counts as one of the shares here, and the"
        " two readings give different shares.",
        NO_FAMILY_FIX + " The engine will not pick a reading.",
    ),
    "shares_do_not_sum": (
        "The shares for this death do not add up to exactly 1.",
        NO_FAMILY_FIX + " This is the engine checking its own work.",
    ),
    "simultaneous_death_rule_unread": (
        "No evidence shows who died first, and no rule for deaths in that order has been read"
        " for this date.",
        NO_FAMILY_FIX + " A rule for this period has to be read first.",
    ),
    "spouse_not_covered": (
        "This era's rule covers widows only, and this spouse is not recorded as one.",
        "Check the spouse's sex in the record.",
    ),
    "store_not_verified": (
        "The family data that came with the app couldn't be checked against the manifest it"
        " shipped with, so the app won't use it.",
        "Delete the app, install it again, and open it.",
    ),
    "survivorship_unclear": (
        "The record does not show whether someone outlived the person who died.",
        ALIVE_FIX,
    ),
    "tract_over_one": (
        "This tract would be held as more than one whole.",
        "Check the shares entered for this tract.",
    ),
    "two_lines_of_descent": (
        "Someone descends from this person, or from the relatives who would inherit, by more"
        " than one line. That case is not built yet.",
        NO_FAMILY_FIX + " This case is not built yet.",
    ),
    "two_spouses": (
        "More than one spouse survived. That case is not built yet.",
        "Check the marriages in the record.",
    ),
    "unknown_person": (
        "A link names someone who has not been entered.",
        "Add the person first.",
    ),
    "tool_error": (
        "The tool raised an error it didn't expect, so nothing it was asked to do can be trusted.",
        "Start a new connection and enter the facts again.",
    ),
    "unknown_tool": (
        "There is no tool by that name.",
        "Use one of the tools listed.",
    ),
    "married_in_line": (
        "This would marry a person to their own ancestor or descendant.",
        "Check the marriage and the parent links in the record.",
    ),
    "unverified_era": (
        "This rule isn't verified yet. Its quotes don't check against their source, or its"
        " statute wording hasn't been read.",
        NO_FAMILY_FIX + " The rule has to check first.",
    ),
    "unverified_survivorship_rule": (
        "This survivorship rule's quote does not check against its source.",
        NO_FAMILY_FIX + " The rule has to check first.",
    ),
}
GAP_FIX = NO_FAMILY_FIX + " The engine does not settle deaths in this period."
# A gap era's reason comes from its gap_reason in rules/georgia.json unless it is set here.
# Setting it here changes the screen words without changing rules/georgia.json or its hash.
GAP_REASONS: dict[str, str] = {
    "rule_date_disputed": (
        "The start date of this rule is disputed: the 1968 act has no effective date, and"
        " Seymour v. Presley (1977) applies the old rule to deaths before July 1, 1969."
    ),
}


class WordingError(ValueError):
    """The wording and the codes the engine can raise do not match."""


def engine_codes() -> dict[str, set[str]]:
    """Each code engine.py can raise, with when: entry (Refused) or settle (Reason, refuse)."""
    source = Path(engine.__file__).read_text(encoding="utf-8")
    found: dict[str, set[str]] = {}
    for call in ast.walk(ast.parse(source)):
        if not (isinstance(call, ast.Call) and call.args):
            continue
        fn = getattr(call.func, "id", getattr(call.func, "attr", ""))
        if fn not in ("Reason", "Refused", "refuse"):
            continue
        arg = call.args[0]
        code: Any = None
        if isinstance(arg, ast.Constant):
            code = arg.value
        elif isinstance(arg, ast.Name):
            code = getattr(engine, arg.id, None)
        if isinstance(code, str):
            found.setdefault(code, set()).add("entry" if fn == "Refused" else "settle")
    return found


def table(
    wording: dict[str, tuple[str, str]] | None = None,
    book: RuleBook | None = None,
    gap_reasons: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """All supported codes, or only the codes for a given book when one is supplied."""
    include_states = book is None or isinstance(book, StateRuleBook)
    wording = WORDING if wording is None else wording
    gap_reasons = GAP_REASONS if gap_reasons is None else gap_reasons
    book = load_rules() if book is None else book
    when = engine_codes()
    when["earlier_death_refused"] = {"court_check"}
    when["as_of_unclear"] = {"holdings"}
    when["owner_estate_unsettled"] = {"holdings"}
    when["settle_first"] = {"model_tool"}
    when["unknown_tool"] = {"model_tool"}
    # Raised by the entry server (everyheir mcp) around a tool call: bad arguments, a tool that
    # raised, a marriage entered twice, a tract no first owner holds, and text its screen
    # refuses before any tool sees it.
    for code in (
        "bad_arguments",
        "tool_error",
        "already_married",
        "unknown_tract",
        "hidden_characters",
        "instruction_like_text",
        "text_too_long",
    ):
        when[code] = {"model_tool"}
    # Raised by the client, before add_child: unknown or no answer to the eligibility question,
    # and a definite no, which leaves the child out.
    when["inheritance_unconfirmed"] = {"entry"}
    when["child_not_eligible"] = {"entry"}
    when["store_not_verified"] = {"phone_store"}
    gaps = {e.gap_code: e.gap_reason or "" for e in book.eras if e.gap_code}
    missing = sorted(set(when) - set(wording))
    unknown = sorted(set(wording) - set(when))
    if missing or unknown:
        raise WordingError(f"codes with no wording: {missing}; wording for no code: {unknown}")
    not_gaps = sorted(set(gap_reasons) - set(gaps))
    if not_gaps:
        raise WordingError(f"gap wording for codes that are not gap eras: {not_gaps}")
    rows = [
        {"code": code, "when": sorted(when[code]), "reason": reason, "fix": fix}
        for code, (reason, fix) in wording.items()
    ]
    rows += [
        {
            "code": code,
            "when": ["settle"],
            "reason": gap_reasons.get(code, f"The date this rule started is disputed: {reason}."),
            "fix": GAP_FIX,
        }
        for code, reason in gaps.items()
        if code not in wording
    ]
    if include_states:
        rows.extend(
            {"code": code, "when": ["settle"], "reason": reason, "fix": fix}
            for code, (reason, fix) in STATE_WORDING.items()
        )
    return sorted(rows, key=lambda r: r["code"])


def document(root: Path = REPO_ROOT) -> dict[str, Any]:
    return {
        "note": (
            "Generated by scripts/write_refusals.py from the codes in src/everyheir/engine.py,"
            " the gap eras in rules/georgia.json and the wording in src/everyheir/refusals.py."
            " Not legal advice."
        ),
        "refusals": table(book=load_rules(root)),
    }


def render(root: Path = REPO_ROOT) -> str:
    return json.dumps(document(root), indent=2, ensure_ascii=False) + "\n"
