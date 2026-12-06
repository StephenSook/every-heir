"""What would settle the rest of a family's land when a death is refused.

Every client stops at the first refused death, so that's the one death whose reasons are known.
On the date asked, the owners and their shares are cypher/holdings.cypher's rows
(Graph.holdings). The line names the refused death, says why it is refused in the refusal
catalog's own words, and gives the owner rows it holds of all of them, with the share of each
tract. It claims no count of facts: supplying one can uncover another (a spouse's survival, then
her election), and one exact date can answer two reasons. Where the catalog says nothing you
can add changes a reason, or that its case isn't built, it leads with that. Every owner whose
death is over on the date and still unsettled (the holdings rows' died_unsettled) waits on it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from everyheir.engine import Graph, Reason, Refusal, Settlement, ShareRangeError
from everyheir.families import date_range
from everyheir.refusals import NO_FAMILY_FIX, table
from everyheir.rules import RuleBook, load_rules

# The rule era covers widows only and the record names a husband: only a corrected record, never
# an added fact, changes that.
NO_FACT_CODES = frozenset({"spouse_not_covered"})


@dataclass(frozen=True)
class Part:
    tract: str
    num: int
    den: int


@dataclass(frozen=True)
class Held:
    person: str
    name: str
    parts: tuple[Part, ...]


@dataclass(frozen=True)
class ToSettle:
    as_of: date
    death: Held
    codes: tuple[str, ...]
    # True when no fact you can add settles the death: then why_not is the catalog's reason for
    # the first code that says so. Otherwise reasons is the catalog's reason for each code, once,
    # with "(N times)" where the death is refused for it more than once.
    no_fact: bool
    why_not: str | None
    reasons: tuple[str, ...]
    # The owner rows the refused death holds, of every owner row on the date.
    owners: int
    of_owners: int
    waiting: tuple[Held, ...]


def catalog(book: RuleBook | None = None) -> dict[str, tuple[str, str]]:
    """Every refusal code's (reason, fix), as docs/refusals.json has them."""
    rows = table(book=book or load_rules())
    return {r["code"]: (r["reason"], r["fix"]) for r in rows}


def no_fact_settles(reason: Reason, wording: dict[str, tuple[str, str]]) -> bool:
    """Whether the catalog says no fact you can add changes this reason: its fix says so, or its
    case isn't built. A child born after the death is built from 1998 on, where its reason
    carries the after-born rule."""
    if reason.code in NO_FACT_CODES:
        return True
    text, fix = wording[reason.code]
    if reason.code == "posthumous_child":
        return reason.law is None
    return fix.startswith(NO_FAMILY_FIX) or "not built yet" in text


def to_settle(
    graph: Graph,
    raw: dict[str, Any],
    results: Sequence[tuple[str, Settlement | Refusal | None]],
    as_of: date,
    wording: dict[str, tuple[str, str]] | None = None,
) -> ToSettle | None:
    """What settles the rest on `as_of`. None when no death begun by then was refused, when the
    refused death holds nothing yet on that date, or when a share there is too large to read."""
    names = {p["id"]: p["name"] for p in raw["people"]}
    died = {p["id"]: date_range(p.get("died")) for p in raw["people"]}

    def begun(person: str) -> bool:
        span = died.get(person)
        return span is not None and span[0] <= as_of

    refused = next(((p, r) for p, r in results if isinstance(r, Refusal) and begun(p)), None)
    if refused is None:
        return None
    person, refusal = refused

    rows: list[tuple[str, bool, Part]] = []
    try:
        for tract in sorted({h["tract"] for h in raw["holdings"]}):
            for owner in graph.holdings(tract, as_of).owners:
                part = Part(tract, owner.num, owner.den)
                rows.append((owner.owner, owner.died_unsettled, part))
    except ShareRangeError:
        return None

    def held(who: str) -> Held:
        return Held(who, names.get(who, who), tuple(p for o, _, p in rows if o == who))

    death = held(person)
    if not death.parts:
        return None
    words = wording or catalog()
    blocking = next((r for r in refusal.reasons if no_fact_settles(r, words)), None)
    distinct = list(dict.fromkeys(r.code for r in refusal.reasons))
    counts = {c: sum(r.code == c for r in refusal.reasons) for c in distinct}
    waiting_ids = list(dict.fromkeys(o for o, unsettled, _ in rows if unsettled and o != person))
    return ToSettle(
        as_of=as_of,
        death=death,
        codes=tuple(r.code for r in refusal.reasons),
        no_fact=blocking is not None,
        why_not=None if blocking is None else words[blocking.code][0],
        reasons=()
        if blocking is not None
        else tuple(_times(words[c][0], counts[c]) for c in distinct),
        owners=len(death.parts),
        of_owners=len(rows),
        waiting=tuple(held(w) for w in waiting_ids),
    )


def _times(reason: str, n: int) -> str:
    return reason if n == 1 else f"{reason.removesuffix('.')} ({n} times)."


def _parts(parts: tuple[Part, ...]) -> str:
    return " and ".join(
        f"the whole of {p.tract}" if (p.num, p.den) == (1, 1) else f"{p.num}/{p.den} of {p.tract}"
        for p in parts
    )


def _sentence(name: str) -> str:
    """A name that ends a sentence, without a second period (James Payton, Sr.)."""
    return name if name.endswith(".") else f"{name}."


def _clause(text: str) -> str:
    return text[0].lower() + text[1:]


def lines(found: ToSettle) -> list[str]:
    """The holdings command's lines: the death that settles the rest, then each death waiting
    on it."""
    name = found.death.name
    holds = (
        f"It holds {found.owners} of {found.of_owners} owners' shares, {_parts(found.death.parts)}."
    )
    if found.no_fact:
        head = f"No fact you can add settles the death of {name}: {_clause(found.why_not or '')}"
    else:
        n = len(found.codes)
        count = "1 reason" if n == 1 else f"{n} reasons"
        head = (
            f"To settle the rest, settle the death of {_sentence(name)} It is refused for {count}:"
            f" {' '.join(_clause(r) for r in found.reasons)}"
        )
    out = [f"{head} {holds}"]
    out += [
        f"Waiting on the death of {name}: the estate of {w.name}, {_parts(w.parts)}."
        for w in found.waiting
    ]
    return out


def as_json(found: ToSettle) -> dict[str, Any]:
    """The export's to_settle: the same, with numbers as strings."""

    def parts(held: Held) -> list[dict[str, str]]:
        return [{"tract": p.tract, "num": str(p.num), "den": str(p.den)} for p in held.parts]

    return {
        "as_of": found.as_of.isoformat(),
        "death": found.death.person,
        "codes": list(found.codes),
        "no_fact": found.no_fact,
        "why_not": found.why_not,
        "reasons": list(found.reasons),
        "owners": found.owners,
        "of_owners": found.of_owners,
        "holds": parts(found.death),
        "waiting": [{"person": w.person, "holds": parts(w)} for w in found.waiting],
        "lines": lines(found),
    }
