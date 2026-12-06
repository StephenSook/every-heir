"""What would settle the rest of a family's land when a death is refused.

Every client stops at the first refused death, and a death settles only once every fact it is
missing is supplied, so there is one death to name and no single fact to rank. On the date
asked, the owners and their shares are cypher/holdings.cypher's rows (Graph.holdings). The
refused death holds some of those rows, and each later death the replay never reached holds its
own rows and waits on it. The facts it needs are the reasons a fact you can add would answer.
Any other reason means no fact you can add settles it, and the refusal catalog says why.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from everyheir.engine import Graph, Refusal, Settlement
from everyheir.families import date_range
from everyheir.refusals import WORDING, table
from everyheir.rules import load_rules


def _each(one: str, many: str) -> Callable[[int, str], str]:
    return lambda n, who: one.format(who=who) if n == 1 else many.format(n=n, who=who)


# A reason a fact you can add would answer, by code: how to name that fact, given how many of
# the death's reasons have the code and whose death it is. A posthumous child counts only under
# the after-born rule (its reason carries that law); before it, the case isn't built.
FACTS: dict[str, Callable[[int, str], str]] = {
    "election_unknown": lambda n, who: "the widow's election",
    "survivorship_unclear": _each(
        "whether one person outlived {who}", "whether each of {n} people outlived {who}"
    ),
    "birth_unclear": _each(
        "whether one person was born before {who} died",
        "whether each of {n} people was born before {who} died",
    ),
    "posthumous_child": _each(
        "a day one child born after the death was known alive, seven days or more after the birth",
        "a day each of {n} children born after the death was known alive, seven days or more"
        " after the birth",
    ),
    "era_span": lambda n, who: "a narrower date of death",
    "no_death_date": lambda n, who: "a date of death",
}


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
    # Set when every reason is one a fact would answer: how many facts, and each named once.
    addable: bool
    facts: tuple[str, ...]
    fact_count: int
    # Otherwise the catalog's reason for the first code no fact you can add answers.
    why_not: str | None
    # The owner rows the refused death holds, of every owner row on the date.
    owners: int
    of_owners: int
    waiting: tuple[Held, ...]


def _is_fact(code: str, has_law: bool) -> bool:
    return code in FACTS and (code != "posthumous_child" or has_law)


def to_settle(
    graph: Graph,
    raw: dict[str, Any],
    results: Sequence[tuple[str, Settlement | Refusal | None]],
    as_of: date,
) -> ToSettle | None:
    """What settles the rest on `as_of`, or None when no death begun by then was refused."""
    names = {p["id"]: p["name"] for p in raw["people"]}
    died = {p["id"]: date_range(p.get("died")) for p in raw["people"]}

    def begun(person: str) -> bool:
        span = died.get(person)
        return span is not None and span[0] <= as_of

    refused = next(((p, r) for p, r in results if isinstance(r, Refusal) and begun(p)), None)
    if refused is None:
        return None
    person, refusal = refused
    waiting_ids = [p for p, r in results if r is None and begun(p)]

    rows: list[tuple[str, Part]] = []
    for tract in sorted({h["tract"] for h in raw["holdings"]}):
        for owner in graph.holdings(tract, as_of).owners:
            rows.append((owner.owner, Part(tract, owner.num, owner.den)))

    def held(who: str) -> Held:
        return Held(who, names[who], tuple(part for owner, part in rows if owner == who))

    death = held(person)
    reasons = refusal.reasons
    addable = all(_is_fact(r.code, r.law is not None) for r in reasons)
    counts: dict[str, int] = {}
    for r in reasons:
        counts[r.code] = counts.get(r.code, 0) + 1
    facts = tuple(FACTS[code](n, names[person]) for code, n in counts.items()) if addable else ()
    blocking = next((r.code for r in reasons if not _is_fact(r.code, r.law is not None)), None)
    why_not = None if blocking is None else _reason(blocking)
    return ToSettle(
        as_of=as_of,
        death=death,
        codes=tuple(r.code for r in reasons),
        addable=addable,
        facts=facts,
        fact_count=len(reasons) if addable else 0,
        why_not=why_not,
        owners=len(death.parts),
        of_owners=len(rows),
        waiting=tuple(held(w) for w in waiting_ids if any(o == w for o, _ in rows)),
    )


def _reason(code: str) -> str:
    """The refusal catalog's reason for a code, as the clause after a colon."""
    if code in WORDING:
        text = WORDING[code][0]
    else:
        text = next(r["reason"] for r in table(book=load_rules()) if r["code"] == code)
    return text[0].lower() + text[1:]


def _parts(parts: tuple[Part, ...]) -> str:
    return " and ".join(
        f"the whole of {p.tract}" if (p.num, p.den) == (1, 1) else f"{p.num}/{p.den} of {p.tract}"
        for p in parts
    )


def lines(found: ToSettle) -> list[str]:
    """The holdings command's lines: the death that settles the rest, then each death waiting
    on it."""
    name = found.death.name
    holds = (
        f"It holds {found.owners} of {found.of_owners} owners' shares, {_parts(found.death.parts)}."
    )
    if found.addable:
        n = found.fact_count
        needs = f"{n} fact" if n == 1 else f"{n} facts together"
        head = (
            f"To settle the rest: the death of {name} needs {needs} ({' and '.join(found.facts)})."
        )
    else:
        head = f"No fact you can add settles the death of {name}: {found.why_not}"
    out = [f"{head} {holds}"]
    out += [
        f"Waiting on the death of {name}: the estate of {w.name}, {_parts(w.parts)}."
        for w in found.waiting
    ]
    return out


def as_json(found: ToSettle) -> dict[str, Any]:
    """The export's to_settle: the same, with numbers as strings."""
    return {
        "as_of": found.as_of.isoformat(),
        "death": found.death.person,
        "codes": list(found.codes),
        "addable": found.addable,
        "facts": list(found.facts),
        "fact_count": found.fact_count,
        "why_not": found.why_not,
        "owners": found.owners,
        "of_owners": found.of_owners,
        "holds": [
            {"tract": p.tract, "num": str(p.num), "den": str(p.den)} for p in found.death.parts
        ],
        "waiting": [
            {
                "person": w.person,
                "holds": [
                    {"tract": p.tract, "num": str(p.num), "den": str(p.den)} for p in w.parts
                ],
            }
            for w in found.waiting
        ],
        "lines": lines(found),
    }
