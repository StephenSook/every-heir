"""What would settle the rest of a family's land when a death is refused.

Every client stops at the first refused death, so that's the one death whose reasons are known.
On the date asked, the owners and their shares are cypher/holdings.cypher's rows
(Graph.holdings). The line names the refused death and how many reasons it is refused for, and
gives the owner rows it holds of all of them, with the share of each tract. It names no code and
doesn't restate why:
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

from everyheir.cypher import query
from everyheir.engine import Graph, Refusal, Settlement, ShareRangeError
from everyheir.families import date_range
from everyheir.refusals import table
from everyheir.rules import RuleBook, load_rules

# The catalog's fix for an unknown election names a widow, which is true where the surviving
# spouse is one (Rachel Norman Reed, J. W. Davis's widow). Where the record names a husband, or
# no sex, the fix names that role instead.
ELECTION_FIX = "Add the {role} election if the record states it."
# Where the era's rule doesn't cover the spouse (spouse_not_covered), a husband has no election,
# so the fix says so rather than ask for one (Jones v. Alexander's 1950 death). A spouse with no
# recorded sex may be a widow, so the fix asks for her election only on that condition.
NO_ELECTION_FIX = "No election applies under this rule era, so adding one won't settle this death."
IF_WIDOW_FIX = "If the record shows the spouse is a widow, add her election too if it states it."
ROLES = {"F": "widow's", "M": "husband's"}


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
    # The fix for each code, index for index (fixes()).
    fixes: tuple[str, ...]
    # The owner rows the refused death holds, of every owner row on the date.
    owners: int
    of_owners: int
    waiting: tuple[Held, ...]


def catalog(book: RuleBook | None = None) -> dict[str, tuple[str, str]]:
    """Every refusal code's (reason, fix), as docs/refusals.json has them."""
    return {r["code"]: (r["reason"], r["fix"]) for r in table(book=book or load_rules())}


def fixes(
    graph: Graph, person: str, refusal: Refusal, wording: dict[str, tuple[str, str]] | None = None
) -> tuple[str, ...]:
    """The fix for each of the refusal's reasons, index for index: the catalog's, except an
    unknown election's, which names the surviving spouse's role as the record gives it
    (cypher/spouses.cypher). Where the era's rule doesn't cover that spouse, a husband's says no
    election applies, and an unrecorded sex's asks for an election only if the record shows a
    widow."""
    words = wording or catalog()
    role: str | None = None
    out = []
    covered = "spouse_not_covered" not in {r.code for r in refusal.reasons}
    for reason in refusal.reasons:
        if reason.code != "election_unknown":
            out.append(words[reason.code][1])
            continue
        if role is None:
            rows = graph.query(query("spouses"), x=person)
            sexes = [row["sex"] for row in rows if row["status"] == "survives"]
            role = ROLES.get(sexes[0], "spouse's") if len(sexes) == 1 else "spouse's"
        if covered:
            out.append(ELECTION_FIX.format(role=role))
        else:
            out.append(NO_ELECTION_FIX if role == "husband's" else IF_WIDOW_FIX)
    return tuple(out)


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
        fixes=fixes(graph, person, refusal),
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
    # Plain words, no code: the holdings command prints each reason just above, in the engine's
    # own message, which names the people.
    count = "1 reason" if n == 1 else f"{n} reasons"
    head = (
        f"To settle the rest, settle the death of {_sentence(name)}"
        f" It is refused for {count}, given above."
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
        "fixes": list(found.fixes),
        "owners": found.owners,
        "of_owners": found.of_owners,
        "holds": parts(found.death),
        "waiting": [{"person": w.person, "holds": parts(w)} for w in found.waiting],
        "lines": lines(found),
    }
