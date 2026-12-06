"""Replay one death at a time under the Georgia rule era in force on the day of the death.

Each death runs in its own Relate transaction. The graph reads (rule era, spouses,
descendants) are the shared Cypher files under cypher/. The split itself is plain exact
arithmetic with fractions. The shares are written as PASSED_TO edges, summed again in Cypher,
and the transaction commits only when they add up to exactly 1. Anything the rules or the
record cannot settle is refused with a reason, and a refusal writes nothing.
What-if reads use the same settlement checks and always roll back their transaction.
"""

from __future__ import annotations

import calendar
import re
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any, Literal, NamedTuple

import relate

from everyheir.cypher import IN_BAND_CONFIG, ONTOLOGY, PREVIEW, query
from everyheir.rules import Quote, RuleBook, RuleEra, SurvivorshipRule, load_rules

DateRange = tuple[date, date]
SEXES = frozenset({"F", "M"})
# A widow's election where the era requires one: she took a child's part, she took dower, or
# the record shows she made no election of a child's part. Unknown is None, and refuses.
ELECTIONS = frozenset({"child_part", "dower", "none"})
# The two an edit can record: a widow took dower or a child's part.
RECORDABLE_ELECTIONS = frozenset({"child_part", "dower"})
# Facts a family has no field for. Each one can change who inherits, so the result says it
# assumed them: once per child link a share passes through, and once per holdings read.
DEEDS_NOT_READ = "no sale or gift by an heir is recorded, and deeds are not read"


def link_assumption(child: str, parent: str) -> str:
    return (
        f"{child} is treated as a birth child able to inherit from {parent}: not adopted out,"
        " not born outside the marriage without proof, not the parent's killer, as entered."
    )


def kin_link_assumption(child: str, parent: str) -> str:
    """The assumption a nearest-degree share rests on for each CHILD_OF link of its path."""
    return (
        f"{child} is treated as a birth child of {parent}: not adopted out, and not born outside"
        " the marriage without proof, as entered."
    )


def survivorship_lines(rule: SurvivorshipRule, together: list[str], decedent: str) -> list[str]:
    """How a simultaneous-death rule treats each person who died with the decedent."""
    return [
        f"no evidence shows whether {kin} or {decedent} died first, so under {rule.cite} {kin}"
        f" is treated as dying before {decedent} in {decedent}'s estate:"
        f' "{rule.quote.text}" ({rule.quote.url})'
        for kin in together
    ]


# "survived 120 hours or more after birth": with only birth and life dates, a child is shown
# alive that long when a day it was alive (or its death day) is at least seven days after its
# latest possible birth day. Six days apart can be 119 hours (born at 23:59, seen at 00:01,
# across a spring clock change), so seven: at least 143 hours, whatever the hours.
AFTER_BIRTH_DAYS = 7


def _add_months(day: date, months: int) -> date:
    """The same day `months` calendar months later, or that month's last day when it's shorter."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def _before_anniversary(day: date, start: date, months: int) -> bool:
    """Is `day` before the `months`-month anniversary of `start`? When the anniversary falls
    past the last date a date can hold, every date is before it."""
    try:
        return day < _add_months(start, months)
    except ValueError:
        return True


SPOUSE_WITH_DESCENDANTS = "spouse-and-descendants"
SPOUSE_ALONE = "spouse-alone"
DESCENDANTS = "children-first-degree"
# The nearest-degree rule, O.C.G.A. 53-2-1(c)(2) and (c)(4) to (c)(8), with the half-blood rule of
# (b)(2). An era that quotes nearest-degree settles a death that left no spouse and no line of
# descent by these classes, in order; an era that doesn't refuses it as no_heirs_in_scope.
NEAREST_DEGREE = "nearest-degree"
PARENTS = "parents-second-degree"
SIBLINGS = "siblings-third-degree"
NIECES_AND_NEPHEWS = "nieces-and-nephews"
GRANDPARENTS = "grandparents-fourth-degree"
UNCLES_AND_AUNTS = "uncles-and-aunts-fifth-degree"
FIRST_COUSINS = "first-cousins"
REMOTE_DEGREES = "remote-degrees"
HALF_BLOOD = "half-blood"
# O.C.G.A. 53-2-1(b)(1): a child born after the death is a child in being at it, if conceived
# before it, born within ten months of it and alive 120 hours or more after birth.
AFTER_BORN = "after-born-children"
# Relate stores integers as 64-bit. A share whose numerator or denominator is larger cannot be
# written exactly, so it is refused by name rather than rounded or raised as a crash.
INT64_MAX = 2**63 - 1
OUT_OF_RANGE = "share_arithmetic_out_of_range"
WIRE_INT = re.compile(r"-?[0-9]+")


def wire_int(value: object) -> int:
    """A numerator or denominator as the shared Cypher returns it: a base-10 string, so a value
    past 2**53 reaches a JavaScript page exactly. Anything else is a broken query, not data."""
    if not isinstance(value, str) or not WIRE_INT.fullmatch(value):
        raise TypeError(f"a share's numerator or denominator came back as {value!r}, not digits")
    return int(value)


# The holdings reads follow at most this many PASSED_TO steps from a holder. Settle refuses a
# death that would pass a share through one more, so no read ever cuts a path short.
CHAIN_BOUND = 30
# The descendant reads follow at most this many CHILD_OF steps down from a decedent. Settle
# refuses a death with anyone further down, so no descendant is ever cut off silently.
DESCENT_BOUND = 30

# The keyless baseline the court check prints beside the engine: the decedent's share split
# equally among every living descendant, with no spouse share, no per stirpes and no era. It is
# not Georgia law. It runs through the same graph and the same sum-to-one transaction, under a
# rule node of its own so its PASSED_TO edges are never mistaken for a rule era's.
BASELINE_ERA = RuleEra(
    id="baseline-equal-split",
    title="Baseline: an equal split among living descendants (not Georgia law)",
    start=date(1600, 1, 1),
    end=date(2200, 1, 1),
    note="A naive split for comparison. It quotes no statute.",
    spouse=None,
    descendants=None,
    quotes=(),
    verified=False,
)
BASELINE_BOOK = RuleBook(eras=(BASELINE_ERA,), sha256="baseline-equal-split")


class Refused(Exception):
    """A family fact that cannot be entered, with a stable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _descent_line(ids: list[str], proposed: tuple[str, str] | None = None) -> str:
    steps = []
    for child, parent in pairwise(ids):
        verb = "would be" if (child, parent) == proposed else "is"
        steps.append(f"{child!r} {verb} a child of {parent!r}")
    return ", and ".join(steps)


@dataclass(frozen=True)
class Law:
    """The one statute that decides a refusal (refusal_law): the era that quotes it, its quote,
    and the sentence of the quote's reading text the refusal turns on, verbatim."""

    era_id: str
    quote: Quote
    sentence: str


@dataclass(frozen=True)
class Reason:
    code: str
    message: str
    # Set only where one statute decides the refusal (REFUSAL_LAW); None everywhere else.
    law: Law | None = None


# Each refusal code one statute decides: the era quotes that can hold it, in order, and a
# phrase that marks the one sentence of that quote the refusal turns on. An unknown election
# turns on the clause that takes the widow's share away if she elects dower; an unsettled
# share count on the clause that counts the shares; a child born after the death, outside the
# quoted terms, on the after-born rule. Every other refusal is a gap in the record, a case the
# engine does not build, or a rule no source has settled, so it carries no law: quoting a
# statute there would point at one that does not decide it.
REFUSAL_LAW: dict[str, tuple[tuple[str, ...], str]] = {
    "election_unknown": ((SPOUSE_WITH_DESCENDANTS,), "elects"),
    "shares_count_unsettled": (("five-shares", SPOUSE_WITH_DESCENDANTS), "shares exceed"),
    "posthumous_child": ((AFTER_BORN,), "born after"),
}
SENTENCE_BREAK = re.compile(r"(?<=\.)\s+")


def refusal_law(era: RuleEra, code: str) -> Law | None:
    """The law that decides a refusal with this code under this era: the first quote in
    REFUSAL_LAW's order that the era holds and whose reading text has the phrase, and the one
    sentence of it with the phrase. None for a code no single statute decides, or an era that
    quotes no such clause."""
    found = REFUSAL_LAW.get(code)
    if found is None:
        return None
    ids, phrase = found
    held = {q.id: q for q in era.quotes}
    for quote in (held[i] for i in ids if i in held):
        if phrase not in quote.reading_text:
            continue
        sentences = [s for s in SENTENCE_BREAK.split(quote.reading_text) if phrase in s]
        if len(sentences) != 1:
            raise ValueError(f"{era.id}/{quote.id} has {phrase!r} in {len(sentences)} sentences")
        return Law(era.id, quote, sentences[0])
    return None


@dataclass(frozen=True)
class Share:
    heir: str
    name: str
    num: int
    den: int
    quote_id: str
    quote_text: str
    source_url: str


@dataclass(frozen=True)
class LeftOut:
    person: str
    name: str
    reason: str
    detail: str


@dataclass(frozen=True)
class Settlement:
    decedent: str
    era_id: str
    era_title: str
    shares: tuple[Share, ...]
    assumptions: tuple[str, ...]
    person_checked: bool


@dataclass(frozen=True)
class Refusal:
    decedent: str
    reasons: tuple[Reason, ...]

    def has_code(self, code: str) -> bool:
        return any(reason.code == code for reason in self.reasons)


@dataclass(frozen=True)
class EditResult:
    """What an edit did. When it is not committed, nothing in the store changed: `codes` says
    why, and `death` names the settled death it would have left unsettled, if that is why.
    When it is committed, `settlements` holds every death settled before the edit, replayed,
    and `unsettled` lists the deaths that were not settled before it, left as they were."""

    committed: bool
    codes: tuple[str, ...] = ()
    message: str = ""
    death: str | None = None
    settlements: tuple[Settlement, ...] = ()
    unsettled: tuple[str, ...] = ()


@dataclass(frozen=True)
class Kin:
    """One spouse or descendant row, as the Cypher reads returned it."""

    id: str
    name: str
    status: str
    parent: str | None = None
    depth: int = 0
    sex: str | None = None
    birth_unrecorded: bool = False
    born: tuple[date, date] | None = None


@dataclass(frozen=True)
class PlannedShare:
    heir: str
    share: Fraction
    quote_id: str


@dataclass(frozen=True)
class Holding:
    owner: str
    name: str
    num: int
    den: int
    paths: int
    died_unsettled: bool


@dataclass(frozen=True)
class Holdings:
    tract: str
    as_of: date
    owners: tuple[Holding, ...]
    unclear: tuple[str, ...]
    total: Fraction
    assumptions: tuple[str, ...]


def unclear_date_message(names: tuple[str, ...], as_of: date) -> str:
    return (
        f"{', '.join(names)} died in a date range that includes {as_of}, so it is not"
        " known whether the share had passed on that date"
    )


class GraphCounts(NamedTuple):
    nodes: int
    relationships: int


@dataclass(frozen=True)
class Hypothetical[T]:
    value: T
    hypothetical: Literal[True] = field(default=True, init=False)


@dataclass(frozen=True)
class Scenario:
    order: tuple[str, ...]
    settlements: tuple[Hypothetical[Settlement], ...] = ()
    refusal: Refusal | None = None
    holdings: Hypothetical[Holdings] | None = None

    @classmethod
    def refused(cls, person: str, code: str, message: str) -> Scenario:
        return cls((person,), refusal=Refusal(person, (Reason(code, message),)))


@dataclass(frozen=True)
class WhatIfResult:
    scenarios: tuple[Scenario, ...]
    before: GraphCounts
    during: GraphCounts
    after: GraphCounts
    hypothetical: Literal[True] = field(default=True, init=False)


def live_lines(parent: str, children: dict[str, list[Kin]]) -> list[Kin]:
    """Children of `parent` who survived, or who died first but left a surviving line."""
    return [
        k
        for k in children.get(parent, [])
        if k.status == "survives" or (k.status == "predeceased" and live_lines(k.id, children))
    ]


# The quote id that names each floor fraction, where an era quotes that clause apart from its
# child's-part sentence. cypher/death_context.cypher applies the same map for the other clients.
FLOOR_QUOTES = {Fraction(1, 4): "one-fourth", Fraction(1, 5): "one-fifth"}


def floor_quote(era: RuleEra) -> str | None:
    """The era's quote that names its floor fraction, or None when the era has none."""
    if era.spouse is None:
        return None
    named = FLOOR_QUOTES.get(Fraction(era.spouse.floor_num, era.spouse.floor_den))
    return named if named in {q.id for q in era.quotes} else None


def plan_shares(
    era: RuleEra, decedent: str, spouse: Kin | None, descendants: list[Kin]
) -> list[PlannedShare]:
    """Split one estate: the spouse's share first, the rest per stirpes down the live lines."""
    children: dict[str, list[Kin]] = {}
    for kin in descendants:
        children.setdefault(kin.parent or "", []).append(kin)
    lines = live_lines(decedent, children)
    planned: list[PlannedShare] = []
    rest = Fraction(1)
    if spouse is not None:
        if not lines:
            return [PlannedShare(spouse.id, Fraction(1), SPOUSE_ALONE)]
        if era.spouse is None:
            raise ValueError(f"era {era.id} has no spouse rule")
        floor = Fraction(era.spouse.floor_num, era.spouse.floor_den)
        childs_part = Fraction(1, len(lines) + 1)
        spouse_share = max(childs_part, floor)
        # When the floor beats a child's part, the share rests on the clause that sets the floor.
        quote = (floor_quote(era) if floor > childs_part else None) or SPOUSE_WITH_DESCENDANTS
        planned.append(PlannedShare(spouse.id, spouse_share, quote))
        rest -= spouse_share

    def give(parent: str, amount: Fraction) -> None:
        heirs = live_lines(parent, children)
        for kin in heirs:
            part = amount / len(heirs)
            if kin.status == "survives":
                planned.append(PlannedShare(kin.id, part, DESCENDANTS))
            else:
                give(kin.id, part)

    give(decedent, rest)
    return planned


def spouse_takes(era: RuleEra, election: str | None, has_lines: bool) -> bool:
    """Does the surviving spouse take a share of the fee?

    With no descendants the spouse is sole heir. Where the era requires an election, a widow
    takes a child's part only if she elected one; after dower, or no election, "she has no
    further interest in the realty" and the fee is the descendants'.
    """
    if not has_lines or era.spouse is None or not era.spouse.requires_election:
        return True
    return election == "child_part"


def by_degree(era: RuleEra) -> bool:
    """Does this era settle a death with no spouse and no line of descent by degree?"""
    return NEAREST_DEGREE in {q.id for q in era.quotes}


@dataclass(frozen=True)
class KinRow:
    """One remote_kin.cypher row: a relative reached by one path up from the decedent to a common
    ancestor and one path down from that ancestor to the relative."""

    id: str
    name: str
    status: str
    up: tuple[str, ...]
    down: tuple[str, ...]
    birth_unrecorded: bool = False

    @property
    def rise(self) -> int:
        return len(self.up) - 1

    @property
    def fall(self) -> int:
        return len(self.down) - 1

    @property
    def chain(self) -> tuple[str, ...]:
        """The people from the decedent up to the common ancestor and down to the relative."""
        return self.up + self.down[1:]


@dataclass(frozen=True)
class DegreePlan:
    """Who takes under the nearest-degree rule, and what the shares rest on."""

    shares: tuple[PlannedShare, ...]
    # The row each heir is reached by: its CHILD_OF links up to the common ancestor and down.
    paths: dict[str, KinRow]
    # Each heir who takes through a half-blood sibling, uncle or aunt: that head, and the person
    # they share one parent with (the decedent, or the decedent's parent).
    half_blood: dict[str, tuple[str, str]]


BLOCKING = ("unclear", "birth_unclear", "born_after")


def _blocked(
    ids: list[str], status: dict[str, str], names: dict[str, str], who: str
) -> list[Reason]:
    """Why these relatives can't be counted: the record doesn't show they outlived the
    decedent, or their birth overlaps or follows the death."""
    found = []
    for kin in ids:
        if status[kin] == "unclear":
            found.append(_unclear(names[kin], who))
        elif status[kin] == "birth_unclear":
            found.append(
                Reason("birth_unclear", f"{names[kin]}'s birth date range overlaps {who}'s death")
            )
        elif status[kin] == "born_after":
            found.append(Reason("born_after", f"{names[kin]} was born after {who} died"))
    return found


def plan_by_degree(decedent: str, who: str, rows: list[KinRow]) -> DegreePlan | list[Reason]:
    """Split an estate that no spouse and no line of descent takes, by O.C.G.A. 53-2-1(c):
    parents, then siblings (the descendants of a dead sibling per stirpes, or, when no sibling
    survives, the nieces and nephews in equal shares), then grandparents, then uncles and aunts
    (the children of a dead one per stirpes, or, when none survives, the first cousins), then
    the surviving relatives with the fewest steps up to a common ancestor and down. The half-blood
    count as the whole-blood (b)(2). Returns the reasons it can't, or one no_heirs_in_scope when
    no relative in the record survived."""
    names = {r.id: r.name for r in rows}
    status = {r.id: r.status for r in rows}
    first: dict[str, KinRow] = {}
    for r in rows:
        first.setdefault(r.id, r)

    def at(rise: int, fall: int) -> list[str]:
        return sorted({r.id for r in rows if r.rise == rise and r.fall == fall})

    def equal(ids: list[str], quote: str) -> list[PlannedShare]:
        return [PlannedShare(kin, Fraction(1, len(ids)), quote) for kin in ids]

    parents = at(1, 0)
    grandparents = at(2, 0)
    parents_of = {
        p: {r.down[0] for r in rows if r.rise == 2 and r.fall == 1 and r.id == p} for p in parents
    }

    def counted(heir: str) -> KinRow:
        """The row a share passes down: the first, in the query's order, whose people between
        the common ancestor and the heir all died first."""
        lines = (r for r in rows if r.id == heir)
        through = (r for r in lines if all(status[p] == "predeceased" for p in r.down[1:-1]))
        return next(through, first[heir])

    def done(shares: list[PlannedShare], half: dict[str, tuple[str, str]]) -> DegreePlan:
        return DegreePlan(tuple(shares), {s.heir: counted(s.heir) for s in shares}, half)

    # (c)(4) parents.
    if blocked := _blocked(parents, status, names, who):
        return blocked
    alive = [p for p in parents if status[p] == "survives"]
    if alive:
        return done(equal(alive, PARENTS), {})

    def tree(
        rise: int, heads: list[str], deepest: int | None = None
    ) -> tuple[dict[str, list[Kin]], list[Reason]]:
        """The heads (siblings, or uncles and aunts) under one root, and the descendants of each
        dead head who could take, keyed by parent, down to `deepest` steps from the root (None:
        no limit). A descendant counts only through people who all died first, since below a
        relative who takes nobody does. Any relative reached by two such lines, a head reached
        below another head included, is a reason."""
        children: dict[str, list[Kin]] = {"": [Kin(h, names[h], status[h]) for h in heads]}
        below: dict[str, set[str]] = {}
        for r in rows:
            if (
                r.rise == rise
                and r.fall >= 2
                and r.down[1] in heads
                and (deepest is None or r.fall <= deepest)
                and all(status[p] == "predeceased" for p in r.down[1:-1])
            ):
                below.setdefault(r.id, set()).add(r.down[-2])
        for kin, seen in below.items():
            if kin in heads:
                seen.add("")

        def reachable(kin: str) -> bool:
            """Could a share reach kin or pass through them: kin isn't known to have died first,
            or, where the tree goes on below kin, someone below them through people who all
            died first isn't either."""
            if status[kin] != "predeceased":
                return True
            if deepest is not None and kin not in heads:
                return False
            return any(
                status[r.id] != "predeceased"
                and all(status[p] == "predeceased" for p in r.down[r.down.index(kin) : -1])
                # Where the tree stops at the heads' children, only a head's own child counts.
                and (deepest is None or r.down[-2] == kin)
                for r in rows
                if kin in r.down[1:-1]
            )

        reasons = [
            Reason("two_lines_of_descent", f"{names[kin]} descends from {who}'s kin by two lines")
            for kin, parents_seen in sorted(below.items())
            if len(parents_seen) > 1 and reachable(kin)
        ]
        for kin, (parent,) in ((k, tuple(p)) for k, p in below.items() if len(p) == 1):
            children.setdefault(parent, []).append(Kin(kin, names[kin], status[kin], parent=parent))
        for kins in children.values():
            kins.sort(key=lambda k: k.id)
        return children, reasons

    def reached(children: dict[str, list[Kin]], parent: str, depth: int | None) -> list[str]:
        """Everyone under `parent` whose share could matter: each child, and, below a child who
        died first, that child's own children, down to `depth` levels (None: no limit)."""
        out: list[str] = []
        for kin in children.get(parent, []):
            out.append(kin.id)
            if kin.status == "predeceased" and (depth is None or depth > 1):
                out += reached(children, kin.id, None if depth is None else depth - 1)
        return out

    def half_heads(heads: list[str], rise: int) -> dict[str, str]:
        """Each head who shares only one parent with the person they're a sibling of."""
        half: dict[str, str] = {}
        for head in heads:
            via = {
                r.up[-2] if rise == 2 else decedent
                for r in rows
                if r.id == head and r.rise == rise and r.fall == 1
            }
            shared = {r.down[0] for r in rows if r.id == head and r.rise == rise and r.fall == 1}
            # In sorted order, so the last one wins whatever Python's hash seed is, as the phones
            # take it: an uncle can be half-blood through both of the decedent's parents.
            for person in sorted(via):
                own = parents_of.get(person, set()) if rise == 2 else set(parents)
                if len(own) == 2 and len(shared & own) == 1:
                    half[head] = person
        return half

    def through(heir: str, heads: list[str], children: dict[str, list[Kin]]) -> str | None:
        """The head an heir takes through."""
        for head in heads:
            if heir == head or heir in reached(children, head, None):
                return head
        return None

    # (c)(5) siblings, then nieces and nephews.
    siblings = at(1, 1)
    children, reasons = tree(1, siblings)
    if reasons:
        return reasons
    if blocked := _blocked(reached(children, "", None), status, names, who):
        return blocked
    lines = live_lines("", children)
    if lines:
        shares: list[PlannedShare] = []

        def give(parent: str, amount: Fraction, quote: str) -> None:
            heirs = live_lines(parent, children)
            for kin in heirs:
                if kin.status == "survives":
                    shares.append(PlannedShare(kin.id, amount / len(heirs), quote))
                else:
                    give(kin.id, amount / len(heirs), quote)

        if any(kin.status == "survives" for kin in children[""]):
            give("", Fraction(1), SIBLINGS)
        else:
            nieces = [
                kin
                for sibling in children[""]
                for kin in children.get(sibling.id, [])
                if kin.status == "survives"
                or (kin.status == "predeceased" and live_lines(kin.id, children))
            ]
            for kin in nieces:
                part = Fraction(1, len(nieces))
                if kin.status == "survives":
                    shares.append(PlannedShare(kin.id, part, NIECES_AND_NEPHEWS))
                else:
                    give(kin.id, part, NIECES_AND_NEPHEWS)
        halves = half_heads(siblings, 1)
        half = {
            s.heir: (head, halves[head])
            for s in shares
            if (head := through(s.heir, siblings, children)) in halves
        }
        return done(shares, half)

    # (c)(6) grandparents.
    if blocked := _blocked(grandparents, status, names, who):
        return blocked
    alive = [g for g in grandparents if status[g] == "survives"]
    if alive:
        return done(equal(alive, GRANDPARENTS), {})

    # (c)(7) uncles and aunts, then first cousins.
    uncles = [u for u in at(2, 1) if u not in parents]
    children, reasons = tree(2, uncles, 2)
    if reasons:
        return reasons
    if blocked := _blocked(reached(children, "", 2), status, names, who):
        return blocked
    halves = half_heads(uncles, 2)
    if any(status[u] == "survives" for u in uncles):
        shares = []
        heads = [
            u
            for u in uncles
            if status[u] == "survives" or any(k.status == "survives" for k in children.get(u, []))
        ]
        for head in heads:
            part = Fraction(1, len(heads))
            if status[head] == "survives":
                shares.append(PlannedShare(head, part, UNCLES_AND_AUNTS))
                continue
            takers = [k.id for k in children.get(head, []) if k.status == "survives"]
            shares += [PlannedShare(k, part / len(takers), UNCLES_AND_AUNTS) for k in takers]
        half = {
            s.heir: (head, halves[head])
            for s in shares
            if (head := through(s.heir, uncles, children)) in halves
        }
        return done(shares, half)
    cousins = sorted({k.id for u in uncles for k in children.get(u, []) if k.status == "survives"})
    if cousins:
        shares = equal(cousins, FIRST_COUSINS)
        half = {
            s.heir: (head, halves[head])
            for s in shares
            if (head := through(s.heir, uncles, children)) in halves
        }
        return done(shares, half)

    # (c)(8) the more remote degrees: the fewest steps up to a common ancestor and down.
    degree: dict[str, int] = {}
    for r in rows:
        degree[r.id] = min(degree.get(r.id, r.rise + r.fall), r.rise + r.fall)
    survivors = [kin for kin in degree if status[kin] == "survives"]
    nearest = min((degree[kin] for kin in survivors), default=None)
    doubtful = sorted(
        kin
        for kin in degree
        if status[kin] in BLOCKING and (nearest is None or degree[kin] <= nearest)
    )
    if blocked := _blocked(doubtful, status, names, who):
        return blocked
    if nearest is None:
        return [
            Reason(
                "no_heirs_in_scope",
                f"no spouse, descendant or other relative in the record survived {who}",
            )
        ]
    takers = sorted(kin for kin in survivors if degree[kin] == nearest)
    paths = {
        kin: min((r for r in rows if r.id == kin), key=lambda r: r.rise + r.fall) for kin in takers
    }
    return DegreePlan(tuple(equal(takers, REMOTE_DEGREES)), paths, {})


def sums_to_one(plan: list[PlannedShare]) -> bool:
    return sum((p.share for p in plan), Fraction(0)) == 1


def deaths_ordered(a: tuple[date, date, date | None], b: tuple[date, date, date | None]) -> bool:
    """Do the dates show which of two people died first? Each is (died_from, died_to, alive_on).
    One outlived the other when they died, or were alive, on a later day than the other's last
    possible death day."""

    def outlived(u: tuple[date, date, date | None], v: tuple[date, date, date | None]) -> bool:
        return u[0] > v[1] or (u[2] is not None and u[2] > v[1])

    return outlived(a, b) or outlived(b, a)


def _check_range(label: str, value: DateRange | None) -> tuple[date | None, date | None]:
    if value is None:
        return None, None
    start, end = value
    if start > end:
        raise Refused("bad_date_range", f"{label} range {start} to {end} runs backwards")
    return start, end


def _json_date(value: Any) -> date | None:
    """An ISO date string from an edit, or None. A malformed one is refused, not raised."""
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise Refused("bad_value", f"{value!r} is not an ISO date") from error


def _json_range(value: Any) -> DateRange | None:
    """A [from, to] pair of ISO date strings from an edit, or None."""
    if value is None:
        return None
    if not isinstance(value, list) or len(value) != 2:
        raise Refused("bad_value", f"a date range is [from, to], not {value!r}")
    start, end = _json_date(value[0]), _json_date(value[1])
    if start is None or end is None:
        raise Refused("bad_value", f"a date range needs both ends, not {value!r}")
    return start, end


class StorePathError(ValueError):
    """A store path Graph.new cannot use."""


def _apply_ontology(db: Any) -> dict[str, Any]:
    db.execute(query("ontology_set"), {"ontology": ONTOLOGY.read_text(encoding="utf-8")})
    applied: dict[str, Any] = db.execute(query("ontology_apply")).data[0]
    return applied


def _open_bundle(target: Path) -> tuple[Any, dict[str, Any]]:
    """Make a single-file .rl store and open it. Relate stores the preview opt-in in-band from
    a relate.yaml in the same folder, so the .rl is made in a private temporary folder that
    holds one, then moved into place: nothing is left beside it, and every later open enforces
    the ontology with no environment variable."""
    if target.is_dir():
        raise StorePathError(f"{target.name} is a folder; a .rl store is one file")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        (Path(tmp) / "relate.yaml").write_text(IN_BAND_CONFIG, encoding="utf-8")
        made = relate.Database(str(Path(tmp) / target.name), preview=PREVIEW)
        applied = _apply_ontology(made)
        made.close()
        shutil.move(Path(tmp) / target.name, target)
    return relate.Database(str(target), preview=PREVIEW), applied


class Graph:
    """A family and its land in one Relate 1.5.0 database."""

    def __init__(self, db: Any, book: RuleBook, development: bool = False) -> None:
        self.db = db
        self.book = book
        # The row db.ontology.apply() returned when this graph was made; None for a store
        # opened read-only, which carries its ontology in-band.
        self.applied: dict[str, Any] | None = None
        # Release (the default) settles only under eras with a recorded check. Development also
        # runs machine-verified eras, and every settlement says when its era has no such check.
        self.development = development

    @classmethod
    def new(
        cls,
        book: RuleBook | None = None,
        path: str | Path | None = None,
        development: bool = False,
    ) -> Graph:
        if path is not None and (Path(path).is_file() or (Path(path) / "manifest.json").exists()):
            raise StorePathError(
                f"{Path(path).name} already holds a store; Graph.new makes a new one and"
                " Graph.open reads one"
            )
        if path is not None and Path(path).suffix == ".rl":
            db, applied = _open_bundle(Path(path))
        else:
            if path is not None and not (Path(path) / "manifest.json").exists():
                # A new store. Its own relate.yaml turns the ontology preview on for every
                # later open (the CLI, MCP, the page and the phones) with no environment
                # variable. A writable open stores it in-band and renames it
                # relate.loaded.yaml.
                Path(path).mkdir(parents=True, exist_ok=True)
                (Path(path) / "relate.yaml").write_text(IN_BAND_CONFIG, encoding="utf-8")
            db = relate.Database(str(path) if path is not None else ":memory:", preview=PREVIEW)
            applied = _apply_ontology(db)
        graph = cls(db, book if book is not None else load_rules(), development)
        graph.applied = applied
        for era in graph.book.eras:
            graph._load_era(era)
        for rule in graph.book.survivorship:
            graph._load_survivorship(rule)
        graph.query(query("quote_text_index"))
        return graph

    @classmethod
    def open(
        cls, path: str | Path, book: RuleBook | None = None, *, writable: bool = False
    ) -> Graph:
        """Open a store read-only, or for writing when asked: a client's own copy of
        data/rules-only.rl, where it enters a family one call at a time."""
        db = relate.Database(str(path), read_only=not writable)
        return cls(db, book if book is not None else load_rules())

    def close(self) -> None:
        self.db.close()

    def flush(self) -> None:
        self.db.flush()

    def query(self, cypher: str, **params: Any) -> list[dict[str, Any]]:
        result = self.db.execute(cypher, params) if params else self.db.execute(cypher)
        rows: list[dict[str, Any]] = result.data
        return rows

    def _load_era(self, era: RuleEra) -> None:
        spouse = era.spouse
        self.query(
            query("load_rule"),
            id=era.id,
            title=era.title,
            start=era.start,
            end_before=era.end,
            verified=era.verified,
            problems=list(era.problems),
            person_checked=era.person_checked,
            person_problems=list(era.person_problems),
            spouse_mode=spouse.mode if spouse else None,
            floor_num=spouse.floor_num if spouse else None,
            floor_den=spouse.floor_den if spouse else None,
            requires_election=spouse.requires_election if spouse else None,
            applies_to=spouse.applies_to if spouse else None,
            unsettled_line_counts=list(spouse.unsettled_line_counts) if spouse else [],
            gap_code=era.gap_code,
            gap_reason=era.gap_reason,
            descendants=era.descendants,
            quotes=[
                {
                    "id": q.id,
                    "key": f"{era.id}/{q.id}",
                    "text": q.text,
                    "url": q.url,
                    "sha256": q.sha256,
                    "file": q.file,
                    "cite": q.cite,
                    "reading_text": q.reading_text,
                }
                for q in era.quotes
            ],
        )

    def _load_survivorship(self, rule: SurvivorshipRule) -> None:
        q = rule.quote
        self.query(
            query("load_survivorship"),
            id=rule.id,
            title=rule.title,
            start=rule.start,
            end_before=rule.end,
            rule=rule.rule,
            cite=rule.cite,
            verified=rule.verified,
            problems=list(rule.problems),
            person_checked=rule.person_checked,
            person_problems=list(rule.person_problems),
            quote={
                "id": q.id,
                "key": f"{rule.id}/{q.id}",
                "text": q.text,
                "url": q.url,
                "sha256": q.sha256,
                "file": q.file,
                "cite": q.cite,
                "reading_text": q.reading_text,
            },
        )

    # Entering a family.

    def _check_open(self) -> None:
        """Facts are frozen once any death is settled. A late-found heir changes every share
        that passed through the death, so the edit belongs in a new graph that replays every
        death from the start, never on top of shares already written."""
        if self.query(query("settled_count"))[0]["n"]:
            raise Refused(
                "facts_frozen",
                "a death is already settled; enter the change in a new graph and replay",
            )

    def add_person(
        self,
        id: str,
        name: str,
        *,
        born: DateRange | None = None,
        died: DateRange | None = None,
        alive_on: date | None = None,
        sex: str | None = None,
        spouse_election: str | None = None,
    ) -> None:
        self._check_open()
        born_from, born_to = _check_range("birth", born)
        died_from, died_to = _check_range("death", died)
        if born_from is not None and died_to is not None and born_from > died_to:
            raise Refused("bad_date_range", f"{name} is born after they died")
        if alive_on is not None and died_to is not None and alive_on > died_to:
            raise Refused("bad_date_range", f"{name} is recorded alive after their death")
        if sex is not None and sex not in SEXES:
            raise Refused("bad_value", f"sex must be F, M or unrecorded, not {sex!r}")
        if spouse_election is not None and spouse_election not in ELECTIONS:
            raise Refused("bad_value", f"unknown election {spouse_election!r}")
        try:
            self.query(
                query("add_person"),
                id=id,
                name=name,
                born_from=born_from,
                born_to=born_to,
                died_from=died_from,
                died_to=died_to,
                alive_on=alive_on,
                sex=sex,
                spouse_election=spouse_election,
            )
        except Exception as error:
            if "ConstraintValidationFailed" in str(error):
                raise Refused("duplicate_person", f"a person with id {id!r} exists") from error
            raise

    def add_child(self, child: str, parent: str) -> None:
        self._check_open()
        rows = self.query(query("guard_add_child"), child=child, parent=parent)
        if not rows:
            raise Refused("unknown_person", f"{child!r} or {parent!r} has not been entered")
        guard = rows[0]
        if guard["cycle"]:
            if child == parent:
                line = _descent_line([child, parent], (child, parent))
            else:
                ids = self.query(query("loop_path"), pairs=[[parent, child]])[0]["ids"]
                line = _descent_line(ids)
            raise Refused("cycle", f"{child!r} would become their own ancestor: {line}")
        if guard["born_before_parent"]:
            raise Refused("child_born_before_parent", f"{child!r} is born before {parent!r}")
        if guard["already_linked"]:
            raise Refused("already_linked", f"{child!r} is already a child of {parent!r}")
        if guard["married_in_line"]:
            ids = self.query(query("married_link_path"), child=child, parent=parent)[0]["ids"]
            line = _descent_line(ids, (child, parent))
            raise Refused(
                "married_in_line",
                f"linking {child!r} to {parent!r} would put a married couple in one line: {line}",
            )
        self.query(query("add_child"), child=child, parent=parent)

    def add_marriage(self, a: str, b: str) -> None:
        self._check_open()
        if a == b:
            raise Refused("bad_value", "a person cannot marry themselves")
        found = self.query(query("count_people"), ids=[a, b])
        if found[0]["n"] != 2:
            raise Refused("unknown_person", f"{a!r} or {b!r} has not been entered")
        if self.query(query("guard_add_marriage"), a=a, b=b)[0]["married_in_line"]:
            ids = self.query(query("loop_path"), pairs=[[a, b], [b, a]])[0]["ids"]
            raise Refused(
                "married_in_line",
                f"{a!r} and {b!r} are in one line of descent: {_descent_line(ids)}",
            )
        self.query(query("add_marriage"), a=a, b=b)

    def add_simultaneous_death(self, a: str, b: str) -> None:
        """Record the opinion's evidence that the order of two deaths cannot be known. Refused
        when the dates already show who died first."""
        self._check_open()
        if a == b:
            raise Refused("bad_value", "a death cannot be simultaneous with itself")
        rows = self.query(query("death_dates"), ids=[a, b])
        if len(rows) != 2:
            raise Refused("unknown_person", f"{a!r} or {b!r} has not been entered")
        if any(r["died_from"] is None for r in rows):
            raise Refused("bad_value", f"{a!r} and {b!r} both need a recorded date of death")
        first, second = ((r["died_from"], r["died_to"], r["alive_on"]) for r in rows)
        if deaths_ordered(first, second):
            raise Refused(
                "deaths_ordered",
                f"the dates show which of {a!r} and {b!r} died first; a simultaneous death"
                " needs dates that cannot",
            )
        self.query(query("add_simultaneous_death"), a=a, b=b)

    def add_holding(self, person: str, tract: str, tract_name: str, num: int, den: int) -> None:
        self._check_open()
        if not 0 < num <= den:
            raise Refused(
                "bad_value", f"a holding must be a fraction above 0 and at most 1, not {num}/{den}"
            )
        if den > INT64_MAX:
            raise Refused(
                "bad_value", f"{num}/{den} has a part past {INT64_MAX}, the most Relate can hold"
            )
        if self.query(query("count_people"), ids=[person])[0]["n"] != 1:
            raise Refused("unknown_person", f"{person!r} has not been entered")
        rows = self.query(query("tract_holders"), tract=tract)
        if any(r["person"] == person for r in rows):
            raise Refused("duplicate_holding", f"{person!r} already holds {tract!r}; enter it once")
        total = sum(
            (Fraction(wire_int(r["num"]), wire_int(r["den"])) for r in rows), Fraction(num, den)
        )
        if total > 1:
            raise Refused(
                "tract_over_one",
                f"{tract!r} would be held {total.numerator}/{total.denominator}, more than whole",
            )
        self.query(
            query("add_holding"),
            person=person,
            tract=tract,
            tract_name=tract_name,
            num=num,
            den=den,
        )

    # Editing facts after a death has settled.

    def edit(self, change: dict[str, Any]) -> EditResult:
        """Apply one fact change after deaths have settled, in one transaction.

        The derived shares are cleared, the change goes through the same guard as entering it,
        and every death settled before the edit is replayed in date order. The edit commits
        only if the guard passes and each of those deaths settles again; otherwise it is rolled
        back whole and the result names why. A death that was not settled before the edit is
        not replayed and stays as it was.

        `change` is JSON-shaped: {"kind": "add_person" | "add_child" | "add_marriage" |
        "move_dates" | "record_election" | "forget_election", ...}, dates as ISO strings and
        date ranges as [from, to]. record_election takes {"id", "election": "child_part" |
        "dower"}, the election recorded at that person's death; forget_election takes {"id"}.
        """
        self.db.begin_transaction()
        try:
            result = self._edit(change)
        except BaseException:
            if self.db.transaction_active():
                self.db.rollback_transaction()
            raise
        if result.committed:
            self.db.commit_transaction()
        else:
            self.db.rollback_transaction()
        return result

    def _edit(self, change: dict[str, Any]) -> EditResult:
        before = self.query(query("deaths"))
        settled = {d["id"] for d in before if d["settled"]}
        self.query(query("clear_derived"))
        try:
            self._apply(change)
        except Refused as refused:
            return EditResult(False, (refused.code,), refused.message)
        after = self.query(query("deaths"))
        settlements: list[Settlement] = []
        for death in after:
            if death["id"] not in settled:
                continue
            result = self._settle(death["id"])
            if isinstance(result, Refusal):
                codes = tuple(r.code for r in result.reasons)
                why = "; ".join(f"{r.code}: {r.message}" for r in result.reasons)
                message = f"the edit would leave {death['name']}'s settled death unsettled: {why}"
                return EditResult(False, codes, message, death["id"])
            settlements.append(result)
        gone = settled - {d["id"] for d in after}
        if gone:
            who = ", ".join(sorted(gone))
            message = f"the edit would remove the settled death of {who}"
            return EditResult(False, ("no_death_date",), message, sorted(gone)[0])
        unsettled = tuple(d["id"] for d in after if d["id"] not in settled)
        return EditResult(True, settlements=tuple(settlements), unsettled=unsettled)

    def _apply(self, change: dict[str, Any]) -> None:
        kind = change.get("kind")
        if kind == "add_person":
            self.add_person(
                change["id"],
                change["name"],
                born=_json_range(change.get("born")),
                died=_json_range(change.get("died")),
                alive_on=_json_date(change.get("alive_on")),
                sex=change.get("sex"),
                spouse_election=change.get("spouse_election"),
            )
        elif kind == "add_child":
            self.add_child(change["child"], change["parent"])
        elif kind == "add_marriage":
            self.add_marriage(change["a"], change["b"])
        elif kind == "move_dates":
            self._move_dates(change)
        elif kind == "record_election":
            self._record_election(change)
        elif kind == "forget_election":
            if not self.query(query("person_dates"), id=change["id"]):
                raise Refused("unknown_person", f"{change['id']!r} has not been entered")
            self.query(query("clear_spouse_election"), id=change["id"])
        else:
            raise Refused("bad_value", f"unknown change kind {kind!r}")

    def _record_election(self, change: dict[str, Any]) -> None:
        """Record the election at a person's death. One already recorded is refused, so an edit
        never replaces a recorded fact without saying so: forget it first."""
        election = change.get("election")
        if election not in RECORDABLE_ELECTIONS:
            raise Refused("bad_value", f"an election is child_part or dower, not {election!r}")
        rows = self.query(query("set_spouse_election"), id=change["id"], election=election)
        if not rows:
            raise Refused("unknown_person", f"{change['id']!r} has not been entered")
        if rows[0]["before"] is not None:
            raise Refused(
                "bad_value",
                f"an election is already recorded for {rows[0]['name']}: forget it first",
            )

    def _move_dates(self, change: dict[str, Any]) -> None:
        """Replace the dates named in `change` (born, died, alive_on); the others stay."""
        rows = self.query(query("person_dates"), id=change["id"])
        if not rows:
            raise Refused("unknown_person", f"{change['id']!r} has not been entered")
        row = rows[0]
        born_from, born_to = (
            _check_range("birth", _json_range(change["born"]))
            if "born" in change
            else (row["born_from"], row["born_to"])
        )
        died_from, died_to = (
            _check_range("death", _json_range(change["died"]))
            if "died" in change
            else (row["died_from"], row["died_to"])
        )
        alive_on = _json_date(change["alive_on"]) if "alive_on" in change else row["alive_on"]
        name = row["name"]
        if born_from is not None and died_to is not None and born_from > died_to:
            raise Refused("bad_date_range", f"{name} is born after they died")
        if alive_on is not None and died_to is not None and alive_on > died_to:
            raise Refused("bad_date_range", f"{name} is recorded alive after their death")
        guard = self.query(
            query("guard_dates"), id=change["id"], born_from=born_from, born_to=born_to
        )[0]
        if guard["born_before_parent"]:
            raise Refused(
                "child_born_before_parent",
                f"the new dates put a child of {name}, or {name}, born before their parent",
            )
        for other in guard["together"]:
            if died_from is None or died_to is None:
                raise Refused(
                    "bad_value", f"{name} died together with {other['id']!r} and needs a date"
                )
            mine = (died_from, died_to, alive_on)
            theirs = (other["died_from"], other["died_to"], other["alive_on"])
            if deaths_ordered(mine, theirs):
                raise Refused(
                    "deaths_ordered",
                    f"the new dates show which of {name} and {other['id']!r} died first;"
                    " their deaths are recorded as simultaneous",
                )
        self.query(
            query("set_dates"),
            id=change["id"],
            born_from=born_from,
            born_to=born_to,
            died_from=died_from,
            died_to=died_to,
            alive_on=alive_on,
        )

    # Settling a death.

    def settle(self, decedent: str) -> Settlement | Refusal:
        """Settle one death in its own transaction. A refusal or an error writes nothing."""
        return self._transact(self._settle, decedent)

    def settle_baseline(self, decedent: str) -> Settlement | Refusal:
        """Settle one death under the equal-split baseline, in its own transaction.

        The graph must be built with BASELINE_BOOK, so the baseline's rule node exists.
        """
        return self._transact(self._settle_baseline, decedent)

    def _transact(
        self, step: Callable[[str], Settlement | Refusal], decedent: str
    ) -> Settlement | Refusal:
        self.db.begin_transaction()
        try:
            result = step(decedent)
        except BaseException:
            if self.db.transaction_active():
                self.db.rollback_transaction()
            raise
        if isinstance(result, Refusal):
            self.db.rollback_transaction()
        else:
            self.db.commit_transaction()
        return result

    def _settle(self, x: str) -> Settlement | Refusal:
        return self._settle_using(x, self._era_for)

    def _settle_using(
        self,
        x: str,
        choose: Callable[[dict[str, Any]], RuleEra | Reason],
        context: str = "death_context",
        **params: Any,
    ) -> Settlement | Refusal:
        """Settle x under the era `choose` picks from the death's context: death_context, or,
        for a what-if question, what_if_death_context with the era it names."""
        rows = self.query(query(context), x=x, **params)
        if not rows:
            raise KeyError(x)
        ctx = rows[0]
        name = ctx["name"]

        def refuse(*reasons: Reason) -> Refusal:
            return Refusal(x, tuple(reasons))

        if ctx["died_from"] is None:
            return refuse(Reason("no_death_date", f"{name} has no recorded date of death"))
        if ctx["settled"]:
            return refuse(Reason("already_settled", f"{name}'s death is already settled"))
        too_deep_descent = self._descent_too_deep(x, name)
        if too_deep_descent is not None:
            return refuse(too_deep_descent)

        era_or_reason = choose(ctx)
        if isinstance(era_or_reason, Reason):
            return refuse(era_or_reason)
        era = era_or_reason

        spouses = [
            Kin(
                r["id"],
                r["name"],
                r["status"],
                sex=r["sex"],
                born=(r["born_from"], r["born_to"]) if r["born_from"] else None,
            )
            for r in self.query(query("spouses"), x=x)
        ]
        descendants = [
            Kin(
                r["id"],
                r["name"],
                r["status"],
                parent=r["parent"],
                depth=r["depth"],
                birth_unrecorded=r["birth_unrecorded"],
            )
            for r in self.query(query("descendants"), x=x)
        ]
        together = {k.id: k for k in [*spouses, *descendants] if k.status == "simultaneous"}
        survivorship: SurvivorshipRule | None = None
        if together:
            found = self._survivorship_for(ctx, name, [k.name for k in together.values()])
            if isinstance(found, Reason):
                return refuse(found)
            survivorship = found
            spouses = [replace(k, status="predeceased") if k.id in together else k for k in spouses]
            descendants = [
                replace(k, status="predeceased") if k.id in together else k for k in descendants
            ]
        after_born: list[str] = []
        if AFTER_BORN in {q.id for q in era.quotes}:
            descendants, after_born = self._after_born(ctx, name, era, descendants)
        spouse, reasons = check_family(era, name, ctx["election"], spouses, descendants, x)
        if reasons:
            return refuse(*reasons)
        dying_together = [k.name for k in together.values()]

        children: dict[str, list[Kin]] = {}
        for kin in descendants:
            children.setdefault(kin.parent or "", []).append(kin)
        has_lines = bool(live_lines(x, children))
        if spouse is None and not has_lines and by_degree(era):
            return self._settle_by_degree(x, name, ctx, era, survivorship, dying_together)
        takes = spouse is not None and spouse_takes(era, ctx["election"], has_lines)
        plan = plan_shares(era, x, spouse if takes else None, descendants)

        names = {k.id: k.name for k in [*spouses, *descendants]}
        unrecorded = {k.id for k in descendants if k.birth_unrecorded}
        assumptions = [
            f"{names[p.heir]}'s birth date is not recorded; treated as born before {name} died"
            for p in plan
            if p.heir in unrecorded
        ]
        parent_of = {k.id: k.parent for k in descendants}
        linked: list[tuple[str, str]] = []
        for p in plan:
            at = p.heir
            while at in parent_of and at != x:
                link = (at, parent_of[at] or x)
                if link not in linked:
                    linked.append(link)
                at = link[1]
        assumptions += [
            link_assumption(names[child], names.get(parent, name)) for child, parent in linked
        ]
        assumptions += after_born
        if spouse is not None:
            assumptions.insert(
                0, f"{spouse.name} is treated as married to {name} at the death, as entered"
            )
        if survivorship is not None:
            assumptions += survivorship_lines(survivorship, dying_together, name)
        if spouse is not None and not takes:
            if ctx["election"] == "dower":
                assumptions.append(
                    f"{spouse.name} took dower, so she has no share of the fee; the land is"
                    " subject to her dower"
                )
            else:
                assumptions.append(
                    f"the record shows {spouse.name} made no election of a child's part, so she"
                    " has no share of the fee"
                )
        checked = era.person_checked and (survivorship is None or survivorship.person_checked)
        return self._finish(x, name, era, plan, names, assumptions, checked)

    def _finish(
        self,
        x: str,
        name: str,
        era: RuleEra,
        plan: list[PlannedShare],
        names: dict[str, str],
        assumptions: list[str],
        person_checked: bool,
    ) -> Settlement | Refusal:
        """Check a plan's shares, write them and read them back, and return the settlement."""

        def refuse(reason: Reason) -> Refusal:
            return Refusal(x, (reason,))

        if not sums_to_one(plan):
            return refuse(_not_one(name))
        if not all(0 < p.share <= 1 for p in plan):
            return refuse(_out_of_bounds(name))
        if not all(_fits(p.share) for p in plan):
            return refuse(_out_of_range(name))
        shares = [
            {
                "heir": p.heir,
                "num": p.share.numerator,
                "den": p.share.denominator,
                "quote": p.quote_id,
            }
            for p in plan
        ]
        try:
            self.query(query("write_shares"), x=x, rule=era.id, shares=shares)
            total = self.query(query("sum_shares"), x=x)
        except relate.RelateNativeError as error:
            if not _is_out_of_range(error):
                raise
            return refuse(_out_of_range(name))
        if not total or (wire_int(total[0]["num"]), wire_int(total[0]["den"])) != (1, 1):
            return refuse(_not_one(name))
        too_deep = self._chain_too_deep(name)
        if too_deep is not None:
            return refuse(too_deep)
        quotes = {q.id: q for q in era.quotes}
        return Settlement(
            decedent=x,
            era_id=era.id,
            era_title=era.title,
            shares=tuple(
                Share(
                    heir=p.heir,
                    name=names[p.heir],
                    num=p.share.numerator,
                    den=p.share.denominator,
                    quote_id=p.quote_id,
                    quote_text=quotes[p.quote_id].text if p.quote_id in quotes else "",
                    source_url=quotes[p.quote_id].url if p.quote_id in quotes else "",
                )
                for p in plan
            ),
            assumptions=tuple(assumptions),
            person_checked=person_checked,
        )

    def _after_born(
        self, ctx: dict[str, Any], name: str, era: RuleEra, descendants: list[Kin]
    ) -> tuple[list[Kin], list[str]]:
        """Treat each child born after the death as a child in being at it, under the era's
        after-born-children quote, when the record shows the birth before the ten-month
        anniversary of the earliest possible death day (whether the anniversary day itself is
        within ten months is not settled, so it's refused) and the child alive 120 hours or
        more after the latest possible birth day. A family has no field for conception before
        the death, so it's assumed, and the result says so."""
        quote = next(q for q in era.quotes if q.id == AFTER_BORN)
        if not any(k.status == "born_after" and k.depth == 1 for k in descendants):
            return descendants, []
        # A day the decedent was alive inside the death range moves the earliest death day.
        (own,) = self.query(query("person_dates"), id=ctx["id"])
        earliest = max(d for d in (ctx["died_from"], own["alive_on"]) if d is not None)
        out: list[Kin] = []
        lines: list[str] = []
        for kin in descendants:
            if kin.status != "born_after" or kin.depth != 1:
                out.append(kin)
                continue
            (dates,) = self.query(query("person_dates"), id=kin.id)
            born_to = dates["born_to"]
            alive_until = max(
                (d for d in (dates["died_from"], dates["alive_on"]) if d is not None), default=None
            )
            if (
                born_to is not None
                and _before_anniversary(born_to, earliest, 10)
                and alive_until is not None
                and (alive_until - born_to).days >= AFTER_BIRTH_DAYS
            ):
                out.append(replace(kin, status="survives"))
                lines.append(
                    f"{kin.name} was born after {name} died. The record shows the birth before the"
                    f" ten-month anniversary of the death and {kin.name} alive at least seven days"
                    " after the birth, so 120 hours of life with every date on one clock, and"
                    " conception before the death is assumed, which a family has no field to"
                    f" record. So under {quote.cite} {kin.name} is treated as a child in being at"
                    f' the death: "{quote.text}" ({quote.url})'
                )
            else:
                out.append(kin)
        return out, lines

    def _settle_by_degree(
        self,
        x: str,
        name: str,
        ctx: dict[str, Any],
        era: RuleEra,
        survivorship: SurvivorshipRule | None,
        dying_together: list[str],
    ) -> Settlement | Refusal:
        """Settle a death that left no spouse and no line of descent by the nearest-degree rule."""
        if too_deep := self._kin_too_deep(x, name):
            return Refusal(x, (too_deep,))
        rows = [
            KinRow(
                r["id"],
                r["name"],
                r["status"],
                tuple(r["up_path"]),
                tuple(r["down_path"]),
                r["birth_unrecorded"],
            )
            for r in self.query(query("remote_kin"), x=x)
        ]
        together = sorted({r.id: r.name for r in rows if r.status == "simultaneous"}.items())
        if together:
            # Whichever died first, the same shares: then no simultaneous-death rule is needed.
            first = [
                replace(r, status="predeceased") if r.status == "simultaneous" else r for r in rows
            ]
            after = [
                replace(r, status="survives") if r.status == "simultaneous" else r for r in rows
            ]
            either = plan_by_degree(x, name, first)
            if either == plan_by_degree(x, name, after):
                rows, together = first, []
        if together:
            if survivorship is None:
                found = self._survivorship_for(ctx, name, [n for _, n in together])
                if isinstance(found, Reason):
                    return Refusal(x, (found,))
                survivorship = found
            rows = [
                replace(r, status="predeceased") if r.status == "simultaneous" else r for r in rows
            ]
            dying_together = [*dying_together, *(n for _, n in together)]
        outcome = plan_by_degree(x, name, rows)
        if isinstance(outcome, list):
            return Refusal(x, tuple(outcome))
        plan = list(outcome.shares)
        names = {r.id: r.name for r in rows}
        names[x] = name
        quotes = {q.id: q for q in era.quotes}
        assumptions = [
            f"{names[p.heir]}'s birth date is not recorded; treated as born before {name} died"
            for p in plan
            if outcome.paths[p.heir].birth_unrecorded
        ]
        linked: list[tuple[str, str]] = []
        for p in plan:
            path = outcome.paths[p.heir]
            links = list(zip(path.up, path.up[1:], strict=False))
            links += [
                (child, parent) for parent, child in zip(path.down, path.down[1:], strict=False)
            ]
            linked += [link for link in links if link not in linked]
        assumptions += [kin_link_assumption(names[c], names[p]) for c, p in linked]
        assumptions += [
            f"{names[p.heir]} is treated as not having lost the right to inherit from {name} by"
            f" abandoning {name} as a minor child, which a family has no field to record"
            for p in plan
            if p.quote_id == PARENTS
        ]
        half = quotes.get(HALF_BLOOD)
        for head, other in dict.fromkeys(outcome.half_blood.values()):
            if half is not None:
                assumptions.append(
                    f"{names[head]} has one parent in common with {names[other]} in the record;"
                    f" under {half.cite} the half-blood are treated equally with the whole-blood,"
                    f' so the share is the same either way: "{half.text}" ({half.url})'
                )
        if survivorship is not None:
            assumptions += survivorship_lines(survivorship, dying_together, name)
        checked = era.person_checked and (survivorship is None or survivorship.person_checked)
        return self._finish(x, name, era, plan, names, assumptions, checked)

    def _survivorship_for(
        self, ctx: dict[str, Any], name: str, others: list[str]
    ) -> SurvivorshipRule | Reason:
        """The simultaneous-death rule for this death, or the reason there is none to apply."""
        died_from: date = ctx["died_from"]
        died_to: date = ctx["died_to"]
        span = f"{died_from}" if died_from == died_to else f"{died_from} to {died_to}"
        who = ", ".join(sorted(others))
        found = self.book.survivorship_covering(died_from, died_to)
        if len(found) != 1:
            return Reason(
                "simultaneous_death_rule_unread",
                f"no evidence shows whether {who} or {name} died first, and no single"
                f" simultaneous-death rule has been read for a death on {span}",
            )
        rule = found[0]
        if not rule.verified:
            problems = "; ".join(rule.problems) or "not verified"
            return Reason(
                "unverified_survivorship_rule", f"rule {rule.id} is not verified: {problems}"
            )
        if not rule.person_checked and not self.development:
            problems = "; ".join(rule.person_problems) or "no recorded check"
            return Reason(
                "not_person_checked",
                f"rule {rule.id} has no recorded check that still counts: {problems}",
            )
        return rule

    def _settle_baseline(self, x: str) -> Settlement | Refusal:
        rows = self.query(query("death_context"), x=x)
        if not rows:
            raise KeyError(x)
        ctx = rows[0]
        name = ctx["name"]

        def refuse(code: str, message: str) -> Refusal:
            return Refusal(x, (Reason(code, message),))

        if ctx["died_from"] is None:
            return refuse("no_death_date", f"{name} has no recorded date of death")
        if ctx["settled"]:
            return refuse("already_settled", f"{name}'s death is already settled")
        too_deep_descent = self._descent_too_deep(x, name)
        if too_deep_descent is not None:
            return Refusal(x, (too_deep_descent,))
        kin = self.query(query("baseline_descendants"), x=x)
        unclear = sorted({r["name"] for r in kin if r["status"] in ("unclear", "birth_unclear")})
        if unclear:
            who = ", ".join(unclear)
            return refuse(
                "survivorship_unclear", f"the record does not show whether {who} survived {name}"
            )
        living = {r["id"]: r["name"] for r in kin if r["status"] == "survives"}
        if not living:
            return refuse("no_living_descendants", f"no descendant of {name} is shown living")
        part = Fraction(1, len(living))
        try:
            self.query(
                query("write_shares"),
                x=x,
                rule=BASELINE_ERA.id,
                shares=[
                    {"heir": h, "num": part.numerator, "den": part.denominator, "quote": ""}
                    for h in sorted(living)
                ],
            )
            total = self.query(query("sum_shares"), x=x)
        except relate.RelateNativeError as error:
            if not _is_out_of_range(error):
                raise
            return Refusal(x, (_out_of_range(name),))
        if not total or (wire_int(total[0]["num"]), wire_int(total[0]["den"])) != (1, 1):
            return Refusal(x, (_not_one(name),))
        too_deep = self._chain_too_deep(name)
        if too_deep is not None:
            return Refusal(x, (too_deep,))
        return Settlement(
            decedent=x,
            era_id=BASELINE_ERA.id,
            era_title=BASELINE_ERA.title,
            shares=tuple(
                Share(h, living[h], part.numerator, part.denominator, "", "", "")
                for h in sorted(living)
            ),
            assumptions=(),
            person_checked=False,
        )

    def _descent_too_deep(self, x: str, name: str) -> Reason | None:
        """Asked before the descendant reads, which follow DESCENT_BOUND generations."""
        if not self.query(query("descent_over_bound"), x=x)[0]["over"]:
            return None
        return Reason(
            "descent_too_deep",
            f"{name} has a descendant more than {DESCENT_BOUND} generations down, more than the"
            " descendant reads follow",
        )

    def _kin_too_deep(self, x: str, name: str) -> Reason | None:
        """Asked before the relative reads, which follow DESCENT_BOUND generations up from the
        decedent and DESCENT_BOUND down from each ancestor."""
        if not self.query(query("kin_over_bound"), x=x)[0]["over"]:
            return None
        return Reason(
            "descent_too_deep",
            f"{name} has a relative more than {DESCENT_BOUND} generations up, or more than"
            f" {DESCENT_BOUND} down from a common ancestor, more than the relative reads follow",
        )

    def _chain_too_deep(self, name: str) -> Reason | None:
        """Asked after a death's shares are written, inside its transaction."""
        if not self.query(query("chain_over_bound"))[0]["over"]:
            return None
        return Reason(
            "chain_too_deep",
            f"settling {name}'s estate would pass a share through more than {CHAIN_BOUND}"
            " deaths in a row from its first holder, more than the holdings reads follow",
        )

    def _era_for(self, ctx: dict[str, Any]) -> RuleEra | Reason:
        died_from: date = ctx["died_from"]
        died_to: date = ctx["died_to"]
        span = f"{died_from}" if died_from == died_to else f"{died_from} to {died_to}"
        eras: list[dict[str, Any]] = ctx["eras"]
        if not eras:
            return Reason("no_era", f"no rule era has been entered for a death on {span}")
        if len(eras) > 1:
            ids = ", ".join(sorted(e["id"] for e in eras))
            return Reason("era_span", f"the death date range {span} crosses rule eras ({ids})")
        found = eras[0]
        end = found["end_before"]
        if not (found["start"] <= died_from and (end is None or died_to < end)):
            return Reason("era_span", f"the death date range {span} runs outside {found['id']}")
        return self._checked_era(found, span)

    def _checked_era(self, found: dict[str, Any], span: str) -> RuleEra | Reason:
        era = self.book.era(found["id"])
        if era.gap_code is not None:
            return Reason(era.gap_code, f"{span} falls in {era.title}: {era.gap_reason}")
        stored = sorted((q["id"], q["sha256"], q["text"]) for q in found["quotes"])
        if stored != sorted((q.id, q.sha256, q.text) for q in era.quotes):
            return Reason(
                "unverified_era",
                f"rule era {era.id} in this store quotes other text than rules/georgia.json, so"
                " the store has to be rebuilt",
            )
        if not era.verified or not found["verified"]:
            problems = "; ".join(era.problems) or "not verified"
            return Reason("unverified_era", f"rule era {era.id} is not verified: {problems}")
        if not (era.person_checked and found["person_checked"]) and not self.development:
            problems = "; ".join(era.person_problems) or "no recorded check"
            return Reason(
                "not_person_checked",
                f"rule era {era.id} has no recorded check that still counts: {problems}",
            )
        return era if found["person_checked"] else replace(era, person_checked=False)

    def what_if(
        self,
        *,
        both_orders: str | None = None,
        dies_tomorrow: str | None = None,
        tract: str | None = None,
        on: date | None = None,
        death: str | None = None,
        era: str | None = None,
        prior_deaths: tuple[str, ...] = (),
    ) -> WhatIfResult:
        """Read a possible outcome on a writable graph. Always roll back the transaction.

        Give a pair member, a living owner with a tract and date, or a death with an era.
        For a living owner, prior_deaths gives the family's replay order if needed.
        """
        if (
            sum(p is not None for p in (both_orders, dies_tomorrow, death)) != 1
            or (tract is not None) != (dies_tomorrow is not None)
            or (on is not None) != (dies_tomorrow is not None)
            or (era is not None) != (death is not None)
            or (prior_deaths and dies_tomorrow is None)
        ):
            raise ValueError(
                "give one pair member, one owner with a tract and date, or one death with an era"
            )
        if self.db.transaction_active():
            raise RuntimeError("what-if needs its own transaction")

        def counts() -> GraphCounts:
            return GraphCounts(self.db.node_count(), self.db.relationship_count())

        before = counts()
        self.db.begin_transaction()
        try:
            # Someone who isn't entered gets the same refusal on every question, as
            # _owner_dies gives it.
            named = both_orders if both_orders is not None else death
            if named is not None and not self.query(query("person_dates"), id=named):
                refused = Scenario.refused(named, "unknown_person", f"{named} has not been entered")
                scenarios: tuple[Scenario, ...] = (refused,)
            elif both_orders is not None:
                scenarios = self._both_orders(both_orders)
            elif dies_tomorrow is not None and tract is not None and on is not None:
                scenarios = (self._owner_dies(dies_tomorrow, tract, on, prior_deaths),)
            else:
                assert death is not None and era is not None
                self.query(query("what_if_clear_estates"), ids=[death])

                def named_era(ctx: dict[str, Any]) -> RuleEra | Reason:
                    if not ctx["eras"]:
                        return Reason("no_era", f"no rule era has the id {era!r}")
                    return self._checked_era(ctx["eras"][0], f"the assumed era for {ctx['name']}")

                result = self._settle_using(death, named_era, "what_if_death_context", era=era)
                scenarios = (_scenario(death, result),)
        finally:
            try:
                during = counts()
            finally:
                if self.db.transaction_active():
                    self.db.rollback_transaction()
                after = counts()
                if after != before:
                    raise RuntimeError(f"graph counts changed after rollback: {before} to {after}")
        return WhatIfResult(scenarios, before, during, after)

    def _owner_dies(
        self, person: str, tract: str, day: date, prior_deaths: tuple[str, ...]
    ) -> Scenario:
        for prior in prior_deaths:
            (record,) = self.query(query("death_context"), x=prior)
            if record["settled"] or (record["died_from"] and record["died_from"] > day):
                continue
            result = self._settle(prior)
            if isinstance(result, Refusal):
                return _scenario(prior, result)
        rows = self.query(query("person_dates"), id=person)
        if not rows:
            return Scenario.refused(person, "unknown_person", f"{person} has not been entered")
        held = self.holdings(tract, day)
        if held.unclear:
            return Scenario.refused(
                person,
                "as_of_unclear",
                f"a death date is unclear on {day}: {', '.join(held.unclear)}",
            )
        if rows[0]["died_from"] is not None or person not in {h.owner for h in held.owners}:
            return Scenario.refused(
                person, "bad_value", f"{person} must be a living owner of {tract} on {day}"
            )
        newest = max(self.book.eras, key=lambda era: era.start, default=None)
        if newest is None:
            return Scenario.refused(person, "no_era", "no rule era has been entered")
        if newest.end is not None and day >= newest.end:
            last = newest.end - timedelta(days=1)
            return Scenario.refused(
                person,
                "no_era",
                f"no rule era covers deaths after {last:%B %Y} yet (the newest, {newest.id},"
                f" ends before {newest.end}), so a death on {day} can't be settled",
            )
        try:
            self._apply({"kind": "move_dates", "id": person, "died": [day.isoformat()] * 2})
        except Refused as error:
            return Scenario.refused(person, error.code, error.message)
        scenario = _scenario(person, self._settle(person))
        if scenario.refusal:
            return scenario
        return replace(scenario, holdings=Hypothetical(self.holdings(tract, day)))

    def _simultaneous_kin(self, person: str) -> set[str]:
        kin = self.query(query("spouses"), x=person) + self.query(query("descendants"), x=person)
        return {k["id"] for k in kin if k["status"] == "simultaneous"}

    def _both_orders(self, person: str) -> tuple[Scenario, ...]:
        original = self._settle(person)
        # Every estate that needs this person's order of death. A pair of two people counts once
        # from either side; an estate tied to more people is its own entry.
        pairs: dict[object, tuple[Refusal, set[str]]] = {}
        if isinstance(original, Refusal) and original.has_code("simultaneous_death_rule_unread"):
            kin = self._simultaneous_kin(person)
            pairs[_pair_key(person, kin)] = (original, kin)
        for row in self.query(query("death_partners"), x=person):
            partner = row["id"]
            kin = self._simultaneous_kin(partner)
            if person not in kin:
                continue
            estate = self._settle(partner)
            if isinstance(estate, Refusal) and estate.has_code("simultaneous_death_rule_unread"):
                pairs.setdefault(_pair_key(partner, kin), (estate, kin))
        if len(pairs) == 1:
            ((estate, kin),) = pairs.values()
            return self._replay_pair(estate, kin)
        if pairs:
            # In two pairs with no known order, no one pair answers for this person.
            return tuple(_scenario(estate.decedent, estate) for estate, _ in pairs.values())
        if isinstance(original, Refusal):
            return (_scenario(person, original),)
        return (
            Scenario.refused(person, "bad_value", f"the rule already settles {person}'s death"),
        )

    def _replay_pair(self, original: Refusal, partners: set[str]) -> tuple[Scenario, ...]:
        person = original.decedent
        if len(partners) != 1:
            return (_scenario(person, original),)
        other = partners.pop()
        dates = {r["id"]: r for r in self.query(query("death_dates"), ids=[person, other])}
        record = dates[person]
        if self.book.survivorship_covering(record["died_from"], record["died_to"]):
            return (_scenario(person, original),)
        self.query(query("what_if_separate_pair"), a=person, b=other)
        return tuple(
            self._death_order(order, dates) for order in ((person, other), (other, person))
        )

    def _death_order(self, order: tuple[str, str], dates: dict[str, dict[str, Any]]) -> Scenario:
        # Change only the other person's dates for each estate's read. Both estates keep
        # their actual dates for the rule, the other heirs and the shares written to the graph.
        self.query(query("what_if_clear_estates"), ids=list(order))
        settlements: list[Hypothetical[Settlement]] = []
        for person, other in (order, order[::-1]):
            actual = dates[other]
            change = {"kind": "move_dates", "id": other}
            first = person == order[0]
            boundary = dates[person]["died_to" if first else "died_from"]
            try:
                if boundary == (date.max if first else date.min):
                    raise Refused("bad_value", f"cannot order {person}'s open-ended death date")
                day = boundary + timedelta(days=1 if first else -1)
                self._apply({**change, "died": [day.isoformat()] * 2, "alive_on": None})
            except Refused as error:
                refusal = Refusal(person, (Reason(error.code, error.message),))
                return Scenario(order, tuple(settlements), refusal)
            outcome = self._settle(person)
            self._apply(
                {
                    **change,
                    "died": [actual["died_from"].isoformat(), actual["died_to"].isoformat()],
                    "alive_on": actual["alive_on"].isoformat() if actual["alive_on"] else None,
                }
            )
            if isinstance(outcome, Refusal):
                return Scenario(order, tuple(settlements), outcome)
            settlements.append(Hypothetical(outcome))
        return Scenario(order, tuple(settlements))

    # Reading ownership.

    def left_out(self, decedent: str) -> list[LeftOut]:
        """Relatives who took no share at this settled death, with the reason for each."""
        return [
            LeftOut(r["person"], r["name"] or r["person"], r["reason"], ", ".join(r["details"]))
            for r in self.query(query("left_out"), x=decedent)
        ]

    def holdings(self, tract: str, as_of: date) -> Holdings:
        """Owners of a tract on a date. Raises ShareRangeError if a path's product or a sum
        cannot be held in 64 bits."""
        try:
            rows = self.query(query("holdings"), tract=tract, as_of=as_of)
        except relate.RelateNativeError as error:
            if not _is_out_of_range(error):
                raise
            raise ShareRangeError(
                f"a share of {tract} on {as_of} does not fit in 64 bits"
            ) from error
        owners = tuple(
            Holding(
                r["owner"],
                r["name"],
                wire_int(r["num"]),
                wire_int(r["den"]),
                r["paths"],
                r["died_unsettled"],
            )
            for r in rows
        )
        unclear = self._unclear_deaths(tract, as_of)
        total = sum((Fraction(h.num, h.den) for h in owners), Fraction(0))
        parts = self.query(query("held_total"), tract=tract)[0]["parts"]
        held = sum((Fraction(wire_int(n), wire_int(d)) for n, d in parts), Fraction(0))
        if total != held:
            raise RuntimeError(f"holdings of {tract} add up to {total}, but {held} was held")
        return Holdings(tract, as_of, owners, unclear, total, (DEEDS_NOT_READ,))

    def _unclear_deaths(self, tract: str, as_of: date) -> tuple[str, ...]:
        return tuple(
            r["name"] for r in self.query(query("holdings_unclear"), tract=tract, as_of=as_of)
        )

    def owner_paths(
        self, tract: str, as_of: date, owner: str | None = None
    ) -> dict[str, list[list[str]]]:
        """Group paths by owner id. Each path runs from its first holder to the owner."""
        unclear = self._unclear_deaths(tract, as_of)
        if unclear:
            raise Refused("as_of_unclear", unclear_date_message(unclear, as_of))
        paths: dict[str, list[list[str]]] = {}
        for row in self.query(query("owner_paths"), tract=tract, as_of=as_of, owner=owner):
            paths.setdefault(row["owner"], []).append(row["path"])
        return paths


def _pair_key(decedent: str, kin: set[str]) -> object:
    """Two people whose order is unknown are one pair, named from either side. An estate whose
    order is unknown against more people keeps its own entry, so no estate is dropped."""
    return frozenset({decedent, *kin}) if len(kin) == 1 else (decedent, frozenset(kin))


def _scenario(person: str, outcome: Settlement | Refusal) -> Scenario:
    if isinstance(outcome, Refusal):
        return Scenario((person,), refusal=outcome)
    return Scenario((person,), (Hypothetical(outcome),))


class ShareRangeError(RuntimeError):
    """A holding's exact share does not fit in Relate's 64-bit integers."""

    code = OUT_OF_RANGE


def _fits(share: Fraction) -> bool:
    return share.numerator <= INT64_MAX and share.denominator <= INT64_MAX


def _is_out_of_range(error: Exception) -> bool:
    return "integer out of range" in str(error)


def _out_of_range(name: str) -> Reason:
    return Reason(
        OUT_OF_RANGE,
        f"a share in {name}'s estate is too small to write exactly in 64-bit integers",
    )


def _out_of_bounds(name: str) -> Reason:
    return Reason(
        "share_out_of_bounds",
        f"a share in {name}'s estate is not above 0 and at most 1, so the era's rule values "
        "cannot be right",
    )


def _not_one(name: str) -> Reason:
    return Reason("shares_do_not_sum", f"the shares for {name}'s death do not add up to exactly 1")


def check_family(
    era: RuleEra,
    name: str,
    election: str | None,
    spouses: list[Kin],
    descendants: list[Kin],
    decedent: str,
) -> tuple[Kin | None, list[Reason]]:
    """Every reason the record cannot be settled under this era. Empty means it can be."""
    reasons: list[Reason] = []
    for s in spouses:
        if s.status == "born_after":
            first, last = s.born or (None, None)
            when = f"on {first}" if first == last else f"between {first} and {last}"
            reasons.append(
                Reason("spouse_born_after", f"{s.name} was born {when}, after {name} died")
            )
        elif s.status == "unclear":
            reasons.append(_unclear(s.name, name))
    surviving = [s for s in spouses if s.status == "survives"]
    if len(surviving) > 1:
        who = ", ".join(s.name for s in surviving)
        reasons.append(Reason("two_spouses", f"more than one spouse survived {name}: {who}"))

    seen: dict[str, int] = {}
    for kin in descendants:
        seen[kin.id] = seen.get(kin.id, 0) + 1
    for kin_id, count in sorted(seen.items()):
        if count > 1:
            who = next(k.name for k in descendants if k.id == kin_id)
            reasons.append(
                Reason("two_lines_of_descent", f"{who} descends from {name} by {count} lines")
            )
    after_born = AFTER_BORN in {q.id for q in era.quotes}
    for kin in descendants:
        if kin.status == "born_after" and kin.depth == 1 and after_born:
            reasons.append(
                Reason(
                    "posthumous_child",
                    f"{kin.name} was born after {name} died, and the record does not show the birth"
                    f" before the ten-month anniversary of the death and a day {kin.name} was alive"
                    " at least seven days after the birth, the engine's test for 120 hours of life",
                    refusal_law(era, "posthumous_child"),
                )
            )
        elif kin.status == "born_after" and kin.depth == 1:
            reasons.append(
                Reason("posthumous_child", f"{kin.name} was born after {name} died; not modeled")
            )
        elif kin.status == "born_after":
            reasons.append(Reason("born_after", f"{kin.name} was born after {name} died"))
        elif kin.status == "birth_unclear":
            reasons.append(
                Reason("birth_unclear", f"{kin.name}'s birth date range overlaps {name}'s death")
            )
        elif kin.status == "unclear":
            reasons.append(_unclear(kin.name, name))
    if reasons:
        return None, reasons

    spouse = surviving[0] if surviving else None
    children: dict[str, list[Kin]] = {}
    for kin in descendants:
        children.setdefault(kin.parent or "", []).append(kin)
    lines = live_lines(decedent, children)
    if spouse is None and not lines and by_degree(era):
        # Settled by degree (plan_by_degree), or refused there.
        pass
    elif spouse is None and not lines:
        reasons.append(
            Reason(
                "no_heirs_in_scope",
                f"no spouse or descendant survived {name}; other relatives are not covered",
            )
        )
    elif spouse is None and not any(k.status == "survives" for k in children.get(decedent, [])):
        reasons.append(
            Reason(
                "all_children_predeceased",
                f"every child of {name} died first and no spouse survived; the statute's"
                " nearest-degree rule for that case is not modeled",
            )
        )
    rule = era.spouse
    if spouse is not None and rule is not None:
        # A widow-only rule quotes a widow's share and her election. For a spouse it doesn't
        # cover, those clauses don't decide anything, so the refusals below carry no law.
        covered = True
        if rule.applies_to == "widow" and spouse.sex != "F":
            covered = False
            reasons.append(
                Reason(
                    "spouse_not_covered",
                    f"this rule era covers widows only; {spouse.name} is not recorded as one",
                )
            )
        if rule.requires_election and lines and election is None:
            # The code stays as sealed. For a spouse the rule doesn't cover, the sentence says
            # only a widow chooses here, instead of asking whether that spouse took dower.
            reasons.append(
                Reason(
                    "election_unknown",
                    f"the record does not say whether {spouse.name} took dower or a child's part"
                    if covered
                    else "only a widow chooses dower or a child's part under this rule era, and"
                    f" {spouse.name} is not recorded as one",
                    refusal_law(era, "election_unknown") if covered else None,
                )
            )
        if (
            lines
            and len(lines) in rule.unsettled_line_counts
            and spouse_takes(era, election, bool(lines))
        ):
            reasons.append(
                Reason(
                    "shares_count_unsettled",
                    f"{name} left a spouse and exactly {len(lines)} child lines; whether the"
                    " statute's count of shares includes the spouse is not settled, and the two"
                    " readings give different shares",
                    refusal_law(era, "shares_count_unsettled") if covered else None,
                )
            )
    return spouse, reasons


def _unclear(who: str, decedent: str) -> Reason:
    return Reason(
        "survivorship_unclear",
        f"the record does not show whether {who} outlived {decedent}: no date places them alive,"
        f" or dead, on a day after {decedent}'s last possible death day",
    )
