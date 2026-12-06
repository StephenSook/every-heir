"""What would settle the rest of a family's land when a death is refused.

Every client stops at the first refused death, so that's the one death whose reasons are known.
On the date asked, the owners and their shares are cypher/holdings.cypher's rows
(Graph.holdings). The line names the refused death and the codes it is refused for, and gives
the owner rows it holds of all of them, with the share of each tract. It doesn't restate why:
the refusal catalog's sentences are written for any family and can misstate this one (a widow's
election for a surviving husband), so the export carries the engine's own message for each code,
which names the people, and the holdings command prints those just above the line. It claims no
count of facts, and never that no fact settles it: supplying one fact can
uncover another (a spouse's survival, then her election), one exact date can answer two reasons,
and an added fact can change the family itself (a recorded sex, a sixth child). Every other
listed death that is over on the date and still unsettled (the holdings rows' died_unsettled)
waits on it, since the replay stops at the refused death.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from everyheir.engine import Graph, Refusal, Settlement, ShareRangeError
from everyheir.families import date_range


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
    # The engine's message for each code, index for index: it names the people (Reason.message).
    messages: tuple[str, ...]
    # The owner rows the refused death holds, of every owner row on the date.
    owners: int
    of_owners: int
    waiting: tuple[Held, ...]


def to_settle(
    graph: Graph,
    raw: dict[str, Any],
    results: Sequence[tuple[str, Settlement | Refusal | None]],
    as_of: date,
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
    # A death the family file lists waits on the refused one: the replay stops there. A death it
    # doesn't list is never replayed at all, so it isn't waiting on this one.
    listed = set(raw["deaths"])
    waiting_ids = list(
        dict.fromkeys(o for o, unsettled, _ in rows if unsettled and o != person and o in listed)
    )
    return ToSettle(
        as_of=as_of,
        death=death,
        codes=tuple(r.code for r in refusal.reasons),
        messages=tuple(r.message for r in refusal.reasons),
        owners=len(death.parts),
        of_owners=len(rows),
        waiting=tuple(held(w) for w in waiting_ids),
    )


def _parts(parts: tuple[Part, ...]) -> str:
    return " and ".join(
        f"the whole of {p.tract}" if (p.num, p.den) == (1, 1) else f"{p.num}/{p.den} of {p.tract}"
        for p in parts
    )


def _sentence(name: str) -> str:
    """A name that ends a sentence, without a second period (James Payton, Sr.)."""
    return name if name.endswith(".") else f"{name}."


def lines(found: ToSettle) -> list[str]:
    """The holdings command's lines: the death that settles the rest, then each death waiting
    on it."""
    name = found.death.name
    holds = (
        f"It holds {found.owners} of {found.of_owners} owners' shares, {_parts(found.death.parts)}."
    )
    n = len(found.codes)
    count = "1 reason" if n == 1 else f"{n} reasons"
    distinct = list(dict.fromkeys(found.codes))
    named = " and ".join(
        code if found.codes.count(code) == 1 else f"{code} ({found.codes.count(code)} times)"
        for code in distinct
    )
    head = (
        f"To settle the rest, settle the death of {_sentence(name)}"
        f" It is refused for {count}: {named}."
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
        "messages": list(found.messages),
        "owners": found.owners,
        "of_owners": found.of_owners,
        "holds": parts(found.death),
        "waiting": [{"person": w.person, "holds": parts(w)} for w in found.waiting],
        "lines": lines(found),
    }
