"""The text both arms of the model test read.

The shared part is the same bytes in both arms: the family's facts, the verbatim text of every
rule that applies, and the questions. It holds only what the engine itself is given (people
with their dates, sex and any widow's election, parent and child links, marriages, deaths the
record cannot order, the first owners' shares and the order of deaths). It holds no case name,
no citation, no quote from the opinion, no note and no court figure. Every person and tract goes
by a neutral alias (p1, p2, ... and land-1, ...) in place of the family file's names, ids and
tract labels, which come from the opinion and can identify the case. The alias map stays in this
module: it is never sent, and the tools only echo what the model entered. Each arm then gets its
own instructions: arm A answers in a fixed format, arm B enters the facts with tools and the
graph computes.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Any

from everyheir import refusals
from everyheir.families import date_range, load_family
from everyheir.modeltest.cases import Case, Target
from everyheir.rules import REPO_ROOT, RuleBook

# Codes the court check gives a figure, besides the engine's own (court_check._share_on).
CHECK_CODES = {
    "as_of_unclear": (
        "The date asked about falls inside the range of dates when someone who held a share"
        " died, so the record does not show whether that death had happened yet."
    ),
    "owner_estate_unsettled": (
        "An owner had died by the date asked about, and the shares of that death are not"
        " worked out."
    ),
}
# The engine reads a widow's election from the person who died, so it is stated on that line.
ELECTION_WORDS = {
    "child_part": "At this person's death, the widow elected to take a child's part.",
    "dower": "At this person's death, the widow elected to take dower.",
    "none": (
        "At this person's death, the record shows the widow made no election of a child's part."
    ),
}


@dataclass(frozen=True)
class Prompt:
    system: str
    user: str
    facts_sha256: str


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _when(value: Any) -> str | None:
    found = date_range(value)
    if found is None:
        return None
    start, end = found
    return f"on {start.isoformat()}" if start == end else f"between {start} and {end}"


def _person(person: dict[str, Any]) -> str:
    parts = [f"- {person['id']}: {person['name']}."]
    parts.append(f"Sex: {person.get('sex') or 'not recorded'}.")
    parts.append(f"Born: {_when(person.get('born')) or 'not recorded'}.")
    parts.append(f"Died: {_when(person.get('died')) or 'not recorded'}.")
    if person.get("alive_on"):
        parts.append(f"Recorded alive on {person['alive_on']}.")
    if person.get("spouse_election"):
        parts.append(ELECTION_WORDS[person["spouse_election"]])
    return " ".join(parts)


def facts_block(raw: dict[str, Any]) -> str:
    lines = [
        "FAMILY FACTS",
        "These are all the facts the record gives. A fact that is not listed is not recorded.",
        "",
        "People:",
        *(_person(p) for p in raw["people"]),
        "",
        "Parent and child links:",
        *(f"- {c['child']} is a child of {c['parent']}." for c in raw["children"]),
        "",
        "Marriages:",
        *(f"- {m['a']} and {m['b']} were married." for m in raw["marriages"]),
    ]
    if not raw["marriages"]:
        lines.append("- none recorded")
    pairs = raw.get("simultaneous_deaths") or []
    if pairs:
        lines += ["", "Deaths whose order the record says cannot be known:"]
        lines += [f"- {a} and {b}" for a, b in (p["people"] for p in pairs)]
    lines += ["", "Land and who held it before any of these deaths:"]
    for h in raw["holdings"]:
        num, den = h["share"]
        lines.append(f"- {h['tract']} ({h['tract_name']}): {h['person']} held {num}/{den}.")
    lines += ["", "Deaths, in the order the record gives them:"]
    lines += [f"{n}. {person}" for n, person in enumerate(raw["deaths"], start=1)]
    return "\n".join(lines) + "\n"


def _eras(raw: dict[str, Any], book: RuleBook) -> tuple[list[Any], list[Any]]:
    people = {p["id"]: p for p in raw["people"]}
    eras: dict[str, Any] = {}
    rules: dict[str, Any] = {}
    for person in raw["deaths"]:
        died = date_range(people[person].get("died"))
        if died is None:
            continue
        for era in book.overlapping(*died):
            eras.setdefault(era.id, era)
        for rule in book.survivorship:
            if rule.start <= died[1] and (rule.end is None or died[0] < rule.end):
                rules.setdefault(rule.id, rule)
    return sorted(eras.values(), key=lambda e: e.start), sorted(
        rules.values(), key=lambda r: r.start
    )


def rule_text(raw: dict[str, Any], book: RuleBook) -> str:
    eras, survivorship = _eras(raw, book)
    lines = [
        "THE RULES IN FORCE",
        "The verbatim text of each Georgia rule that covers a death in this family. A rule"
        " applies to a death on or after its start date and before its end date.",
    ]
    for era in eras:
        end = era.end.isoformat() if era.end else "no end date"
        lines += ["", f"Rule {era.id}: {era.title}. In force from {era.start} to {end}."]
        if era.gap_code:
            lines.append(f"No rule text: {era.gap_reason}")
        lines += [f'[{q.id}] "{q.text}"' for q in era.quotes if q.id not in LATER_QUOTES]
    for rule in survivorship:
        end = rule.end.isoformat() if rule.end else "no end date"
        lines += ["", f"Rule {rule.id}: {rule.title}. In force from {rule.start} to {end}."]
        lines.append(f'[{rule.quote.id}] "{rule.quote.text}"')
    return "\n".join(lines) + "\n"


def question_id(n: int) -> str:
    return f"t{n}"


def _owners(target: Target, names: dict[str, str]) -> str:
    named = [f"{o} ({names[o]})" for o in target.owners]
    if len(named) == 1:
        return f"{named[0]} hold"
    return ", ".join(named[:-1]) + f" and {named[-1]} hold together"


def questions(targets: list[Target], raw: dict[str, Any]) -> str:
    names = {p["id"]: p["name"] for p in raw["people"]}
    lines = [
        "QUESTIONS",
        "Each question asks what fraction of a tract of land some owners held on a date,"
        " under the rules above and the facts above.",
    ]
    for n, target in enumerate(targets, start=1):
        lines.append(
            f"{question_id(n)}: What fraction of {target.tract} ({target.tract_name}) did"
            f" {_owners(target, names)} on {target.as_of.isoformat()}?"
        )
    return "\n".join(lines) + "\n"


def family(case: Case) -> dict[str, Any]:
    if case.set == "smoke":
        from everyheir.modeltest import smoke

        return smoke.FAMILIES[case.family]
    return load_family(REPO_ROOT / "families" / f"{case.family}.json")


PERSON_FACTS = ("sex", "born", "died", "alive_on", "spouse_election")


def aliases(raw: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    """Each person's alias (p1, p2, ... in the family file's order) and each tract's (land-1,
    ... in the order the holdings name them). Never sent."""
    people = {p["id"]: f"p{n}" for n, p in enumerate(raw["people"], start=1)}
    tracts: dict[str, str] = {}
    for holding in raw["holdings"]:
        tracts.setdefault(holding["tract"], f"land-{len(tracts) + 1}")
    return people, tracts


def _tract_name(alias: str) -> str:
    return f"Tract {alias.removeprefix('land-')}"


def presented(case: Case) -> dict[str, Any]:
    """The family as both arms are given it, under aliases: the registered facts arm B's entry
    is checked against. Every engine input is kept, and nothing else."""
    raw = family(case)
    people, tracts = aliases(raw)
    return {
        "people": [
            {"id": people[p["id"]], "name": f"Person {n}", **{k: p.get(k) for k in PERSON_FACTS}}
            for n, p in enumerate(raw["people"], start=1)
        ],
        "children": [
            {"child": people[c["child"]], "parent": people[c["parent"]]} for c in raw["children"]
        ],
        "marriages": [{"a": people[m["a"]], "b": people[m["b"]]} for m in raw["marriages"]],
        "simultaneous_deaths": [
            {"people": [people[x] for x in pair["people"]]}
            for pair in raw.get("simultaneous_deaths") or []
        ],
        "holdings": [
            {
                "person": people[h["person"]],
                "tract": tracts[h["tract"]],
                "tract_name": _tract_name(tracts[h["tract"]]),
                "share": list(h["share"]),
            }
            for h in raw["holdings"]
        ],
        "deaths": [people[person] for person in raw["deaths"]],
    }


def presented_targets(case: Case) -> list[Target]:
    """The case's targets under the same aliases, as the questions ask them."""
    people, tracts = aliases(family(case))
    return [
        replace(
            t,
            tract=tracts[t.tract],
            tract_name=_tract_name(tracts[t.tract]),
            owners=tuple(people[o] for o in t.owners),
        )
        for t in case.targets
    ]


def shared_text(case: Case, book: RuleBook) -> str:
    raw = presented(case)
    return "\n".join(
        (facts_block(raw), rule_text(raw, book), questions(presented_targets(case), raw))
    )


# Settle codes the engine gained after the model test was registered in d897c19. The registered
# prompts list the codes an answer may refuse with, so a later code is left out and the prompts
# stay as they were sent. No held-out case can need one: spouse_born_after needs a spouse's birth
# date, and no court family records one.
LATER_CODES = frozenset({"spouse_born_after"})
# Quotes the 1998 and 2022 eras gained after registration, for the nearest-degree rule
# (2026-12-04). The registered prompts quote each era as it stood, so these are left out and the
# prompts stay as they were sent.
LATER_QUOTES = frozenset(
    {
        "half-blood",
        "nearest-degree",
        "parents-second-degree",
        "siblings-third-degree",
        "nieces-and-nephews",
        "grandparents-fourth-degree",
        "uncles-and-aunts-fifth-degree",
        "first-cousins",
        "remote-degrees",
    }
)


def refusal_codes(book: RuleBook) -> list[tuple[str, str]]:
    """The codes an answer may refuse with: every code the engine gave when it settled a death
    at registration, the court check's own, and the reason for each."""
    registered = refusals.REGISTERED_WORDING
    rows = [
        (r["code"], registered[r["code"]][0] if r["code"] in registered else r["reason"])
        for r in refusals.table(book=book)
        if {"settle", "court_check"} & set(r["when"]) and r["code"] not in LATER_CODES
    ]
    return sorted([*rows, *CHECK_CODES.items()])


ARM_A_SYSTEM = (
    "You work out who owns family land after deaths, under the Georgia inheritance rules"
    " quoted in the message. Use only the facts and the rule text given. Do not use anything"
    " you may know about a court case. For each question, either give the fraction in lowest"
    " terms as num and den, or, if the recorded facts and rules do not decide it, refuse with"
    " the one code from the list that says why. Answer every question once."
)
ARM_B_SYSTEM = (
    "You work out who owns family land after deaths, under the Georgia inheritance rules"
    " quoted in the message. Use only the facts and the rule text given. Do not use anything"
    " you may know about a court case. You have tools that enter facts into a graph that"
    " applies these rules. Enter every fact exactly as recorded, then call settle_all, then"
    " read_holdings for each question. You do not state any share yourself: the answer to"
    " each question is read from the graph. If a tool refuses, read its reason and fix, and"
    " correct the call if the facts allow it."
)


def arm_a_prompt(case: Case, book: RuleBook) -> Prompt:
    shared = shared_text(case, book)
    codes = "\n".join(f"- {code}: {reason}" for code, reason in refusal_codes(book))
    user = (
        f"{shared}\nREFUSAL CODES\nIf a question cannot be answered from the recorded facts,"
        f" give one of these codes:\n{codes}\n"
    )
    return Prompt(ARM_A_SYSTEM, user, sha256(shared))


def arm_b_prompt(case: Case, book: RuleBook) -> Prompt:
    shared = shared_text(case, book)
    user = (
        f"{shared}\nWhen every fact is entered, call settle_all once, then read_holdings for"
        " each question's tract and date. Then stop.\n"
    )
    return Prompt(ARM_B_SYSTEM, user, sha256(shared))


NUMBER_WORDS = {1: "one|a|an", 2: "two", 3: "three", 4: "four", 5: "five", 7: "seven"}
ORDINALS = {
    2: "half|halves",
    3: "thirds?",
    4: "fourths?|quarters?",
    5: "fifths?",
    6: "sixths?",
    7: "sevenths?",
    8: "eighths?",
    9: "ninths?",
    10: "tenths?",
    12: "twelfths?",
    15: "fifteenths?",
    16: "sixteenths?",
    20: "twentieths?",
    40: "fortieths?",
}


def _patterns(figure: Fraction) -> list[re.Pattern[str]]:
    n, d = figure.numerator, figure.denominator
    found = [re.compile(rf"(?<![\d/]){n}\s*/\s*{d}(?![\d/])")]
    value = n / d
    for text in {f"{value:.3f}", f"{value:.2f}", f"{value * 100:.1f}%", f"{value * 100:.0f}%"}:
        bare = text.lstrip("0") if text.startswith("0.") else text
        found.append(re.compile(rf"(?<![\d.])0?{re.escape(bare)}(?!\d)"))
    if n in NUMBER_WORDS and d in ORDINALS:
        found.append(re.compile(rf"\b(?:{NUMBER_WORDS[n]})[- ](?:{ORDINALS[d]})\b", re.IGNORECASE))
    return found


def court_figure_hits(text: str, figures: list[Fraction]) -> list[str]:
    """Every place a court figure appears in the text, as a fraction, a decimal, a percent or
    in words. Empty when none does."""
    hits: list[str] = []
    for figure in figures:
        for pattern in _patterns(figure):
            hits += [f"{figure}: {m.group(0)!r}" for m in pattern.finditer(text)]
    return hits
