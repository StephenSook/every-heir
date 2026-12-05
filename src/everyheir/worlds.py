"""Explore death orders on fresh graphs, using the same replay and shares as holdings."""

from collections import defaultdict
from collections.abc import Sequence
from contextlib import closing
from datetime import date, timedelta
from graphlib import CycleError, TopologicalSorter
from itertools import combinations, permutations
from typing import Any

from everyheir.court_check import settle_listed
from everyheir.cypher import query
from everyheir.engine import Graph, Reason, Refusal, Refused, Settlement, ShareRangeError
from everyheir.families import build_graph, date_range
from everyheir.refusals import WORDING
from everyheir.rules import RuleBook

MAX_AMBIGUOUS_DEATHS = 6
PLAIN_PUNCTUATION = str.maketrans("\u2013\u2014\u2018\u2019\u201c\u201d", "--''\"\"")
type Order = tuple[str, ...]
type Pair = tuple[str, str]
type Spans = dict[str, tuple[date, date]]
# An owner's share, and whether it sits in an estate this family file doesn't settle.
type Shares = dict[str, tuple[int, int, bool]]
UNSETTLED = " (estate not settled in this family file)"


def plain(text: str) -> str:
    return text.translate(PLAIN_PUNCTUATION)


def feasible(order: Order, spans: Spans) -> bool:
    """Whether real days inside each person's range can fall in this order. A range includes its
    last day, and either order can occur on a shared day."""
    latest: date | None = None
    for person in order:
        first, last = spans[person]
        latest = first if latest is None else max(latest, first)
        if latest > last:
            return False
    return True


def windows(order: Order, spans: Spans) -> Spans:
    """Each death's range inside one world: no earlier than any death before it starts, no later
    than any death after it ends. Only the order narrows a range here, never a birth or a
    sighting, so the engine reads the same facts it reads outside the world."""
    out: Spans = {}
    latest_start: date | None = None
    for person in order:
        first, last = spans[person]
        latest_start = first if latest_start is None else max(latest_start, first)
        out[person] = (latest_start, last)
    earliest_end: date | None = None
    for person in reversed(order):
        first, last = out[person]
        earliest_end = last if earliest_end is None else min(earliest_end, last)
        out[person] = (first, earliest_end)
    return out


def _overlap(a: tuple[date, date], b: tuple[date, date]) -> bool:
    return a[0] <= b[1] and b[0] <= a[1]


def _orders(spans: Spans, together: set[frozenset[str]]) -> list[tuple[Order, tuple[Pair, ...]]]:
    """Every order the ranges allow. A date range includes its last day. Either order can occur
    on a shared day. An order no real days can meet is not a world."""
    before: dict[str, set[str]] = {person: set() for person in spans}
    unresolved: list[Pair] = []
    for a, b in combinations(spans, 2):
        if spans[a][1] < spans[b][0]:
            before[b].add(a)
        elif spans[b][1] < spans[a][0]:
            before[a].add(b)
        elif frozenset((a, b)) not in together:
            unresolved.append((a, b))

    ambiguous = {person for pair in unresolved for person in pair}
    if len(ambiguous) > MAX_AMBIGUOUS_DEATHS:
        _, fix = WORDING["too_many_worlds"]
        raise Refused(
            "too_many_worlds",
            f"{len(ambiguous)} deaths have an unclear order. The limit is {MAX_AMBIGUOUS_DEATHS}."
            f" {fix}",
        )

    worlds: dict[tuple[Pair, ...], Order] = {}
    for permutation in permutations(person for person in spans if person in ambiguous):
        rank = {person: i for i, person in enumerate(permutation)}
        assumed = tuple((a, b) if rank[a] < rank[b] else (b, a) for a, b in unresolved)
        if assumed in worlds:
            continue
        sorter = TopologicalSorter(before)
        for earlier, later in assumed:
            sorter.add(later, earlier)
        try:
            order = tuple(sorter.static_order())
        except CycleError:
            # These pair choices disagree with each other or with the record.
            continue
        if feasible(order, spans):
            worlds[assumed] = order
    return [(order, assumed) for assumed, order in worlds.items()]


def _after_birth_guard(
    graph: Graph, decedent: str, neighbors: list[tuple[str, bool]]
) -> Refusal | None:
    """A refusal when an assumed date would land on a child born on or after the decedent's
    earliest death. Whether such a child counts depends on how long they lived after birth,
    read from their own dates (the engine's after-birth check), so one assumed day would decide
    it. Every other read of an assumed person's dates is about order alone."""
    died_from = graph.query(query("person_dates"), id=decedent)[0]["died_from"]
    children = {
        row["id"] for row in graph.query(query("descendants"), x=decedent) if row["depth"] == 1
    }
    for other, died_earlier in neighbors:
        # A child assumed to die first is predeceased, and the after-birth check never runs.
        if died_earlier or other not in children:
            continue
        born_to = graph.query(query("person_dates"), id=other)[0]["born_to"]
        if born_to is not None and died_from is not None and born_to >= died_from:
            message = (
                f"{other} may have been born on or after the earliest day {decedent} could have"
                f" died, so whether {other} counts depends on how long {other} lived after birth."
                " This world would have to assume that date, so it gives no figure."
            )
            return Refusal(decedent, (Reason("posthumous_child", message),))
    return None


def _settle_in_world(
    graph: Graph, person: str, neighbors: list[tuple[str, bool]]
) -> Settlement | Refusal:
    if not neighbors:
        return graph.settle(person)
    refused = _after_birth_guard(graph, person, neighbors)
    if refused is not None:
        return refused

    def settle_with_order(decedent: str) -> Settlement | Refusal:
        # Like what-if, expose the assumed order only to this estate's kin reads. The
        # estate keeps its own dates for choosing the rule and writing its shares.
        own = graph.query(query("person_dates"), id=decedent)[0]
        saved: dict[str, dict[str, Any]] = {}
        for other, died_earlier in neighbors:
            edge = own["died_from"] if died_earlier else own["died_to"]
            try:
                day = edge + timedelta(days=-1 if died_earlier else 1)
            except OverflowError:
                return Refusal(
                    decedent,
                    (Reason("bad_value", f"{decedent} has an open death date. Narrow the range."),),
                )
            old = graph.query(query("person_dates"), id=other)[0]
            del old["name"]
            saved[other] = old
            graph.query(
                query("set_dates"),
                id=other,
                **{**old, "died_from": day, "died_to": day, "alive_on": None},
            )
        result = graph._settle(decedent)
        if isinstance(result, Settlement):
            for other, old in saved.items():
                graph.query(query("set_dates"), id=other, **old)
        return result

    # A refusal rolls back both the temporary dates and any shares written for this death.
    return graph._transact(settle_with_order, person)


def _holdings_lines(
    graph: Graph,
    tract: str,
    as_of: date,
    settlements: Sequence[Settlement],
) -> tuple[list[str], Shares]:
    held = graph.holdings(tract, as_of)
    if held.unclear:
        raise Refused("as_of_unclear", f"Date unclear for {', '.join(held.unclear)}.")
    lines = [f"  Tract {tract}"]
    quotes = {(s.era_id, share.quote_id): share for s in settlements for share in s.shares}
    paths: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for path in graph.query(query("owner_path_steps"), tract=tract, as_of=as_of, owner=None):
        paths[path["owner"]].append(path)
    for owner in held.owners:
        pending = " (estate not settled in this family file)" if owner.died_unsettled else ""
        lines.append(f"    {owner.owner} {owner.num}/{owner.den} {owner.name}{pending}")
        for path in paths[owner.owner]:
            lines.append(
                f"      Original holding: {path['start']} {path['held_num']}/{path['held_den']}"
            )
            for i, step in enumerate(path["steps"]):
                share = quotes[step["rule"], step["quote"]]
                parent, heir = path["ids"][i : i + 2]
                lines.append(
                    f"      {parent} to {heir}, {step['num']}/{step['den']} of the estate"
                    f' [{share.quote_id}]: "{share.quote_text}"'
                )
                lines.append(f"      {share.source_url}")
    if not held.owners:
        lines.append("    No owners recorded.")
    lines.append(f"  Total: {held.total.numerator}/{held.total.denominator}")
    return lines, {o.owner: (o.num, o.den, o.died_unsettled) for o in held.owners}


def _summary(shares: dict[str, list[Shares]]) -> None:
    print("\nSummary")
    for tract, worlds in shares.items():
        print(plain(f"  Tract {tract}"))
        same = []
        differs = []
        for owner in sorted({owner for world in worlds for owner in world}):
            parts = (world.get(owner) for world in worlds)
            values = [
                f"{part[0]}/{part[1]}{UNSETTLED if part[2] else ''}"
                if part is not None
                else "absent"
                for part in parts
            ]
            if len(set(values)) == 1:
                same.append(f"    {owner} {values[0]}")
            else:
                differs.append(f"    {owner} {', '.join(values)}")
        print("  Same in every world")
        print(plain("\n".join(same) or "    None."))
        print("  Differs across worlds (in world order)")
        print(plain("\n".join(differs) or "    None."))


def _replay_world(
    graph: Graph,
    raw: dict[str, Any],
    order: Order,
    assumed: tuple[Pair, ...],
    window: Spans,
) -> list[tuple[str, Settlement | Refusal | None]]:
    # Every death keeps only the days this world allows it, so each rule the engine checks
    # against a death's own range (the era, a spouse's or child's birth) sees this world.
    for person, (first, last) in window.items():
        row = graph.query(query("person_dates"), id=person)[0]
        del row["name"]
        graph.query(query("set_dates"), id=person, **{**row, "died_from": first, "died_to": last})
    # An assumed pair whose ranges still share days needs its order told to the engine.
    open_pairs = [(a, b) for a, b in assumed if _overlap(window[a], window[b])]
    if not open_pairs:
        return settle_listed(raw if not assumed else {**raw, "deaths": order}, graph.settle)
    neighbors: dict[str, list[tuple[str, bool]]] = defaultdict(list)
    for earlier, later in open_pairs:
        neighbors[earlier].append((later, False))
        neighbors[later].append((earlier, True))
    # The file's replay list can omit a person who could not be shown to inherit.
    # In a world where they do inherit, their recorded death must also be replayed.
    return settle_listed(
        {**raw, "deaths": order},
        lambda p: _settle_in_world(graph, p, neighbors[p]),
    )


def show_worlds(raw: dict[str, Any], book: RuleBook, tracts: list[str]) -> int:
    recorded: Spans = {}
    effective: Spans = {}
    for person in raw["people"]:
        if (span := date_range(person.get("died"))) is not None:
            pid = person["id"]
            recorded[pid] = span
            alive = date.fromisoformat(person["alive_on"]) if person.get("alive_on") else span[0]
            # A death comes after the birth, so the earliest birth day bounds the range too.
            born = date_range(person.get("born"))
            earliest = max(span[0], alive, born[0] if born is not None else span[0])
            effective[pid] = (earliest, span[1])

    pairs = raw.get("simultaneous_deaths") or []
    # Keep the recorded link wherever the engine has a rule to check. A check that fails
    # remains a refusal. A pair no read rule covers is refused as the engine refuses it, never
    # opened to both orders.
    governed = []
    for pair in pairs:
        if not any(book.survivorship_covering(*recorded[x]) for x in pair["people"]):
            a, b = pair["people"]
            raise Refused(
                "simultaneous_death_rule_unread",
                f"no evidence shows whether {a} or {b} died first, and no single"
                " simultaneous-death rule has been read for those deaths",
            )
        governed.append(pair)
    together = {frozenset(p["people"]) for p in governed}
    # Enter the family once before any world, so a fact the engine refuses (a birth after the
    # death, say) stops here instead of leaving no world to show.
    with closing(build_graph({**raw, "simultaneous_deaths": governed}, book)):
        pass
    worlds = _orders(effective, together)
    if not worlds:
        raise Refused("bad_date_range", "no order of the recorded deaths fits their dates")

    print("Every Heir worlds. Georgia only. Not legal advice.")
    print(plain(raw["opinion"]["cite"]))
    print(f"{len(worlds)} {'world' if len(worlds) == 1 else 'worlds'}.")
    for pair in governed:
        a, b = pair["people"]
        print(plain(f"{a} and {b} are recorded as simultaneous. No order is assumed for them."))

    # The latest day the record names, so no holder or heir shows before a recorded birth.
    named = [last for _, last in recorded.values()]
    for person in raw["people"]:
        if (born := date_range(person.get("born"))) is not None:
            named.append(born[1])
        if person.get("alive_on"):
            named.append(date.fromisoformat(person["alive_on"]))
    as_of = max(named, default=date.today())
    print(f"Shares on {as_of}.")
    shares: dict[str, list[Shares]] = {tract: [] for tract in tracts}
    refused = 0
    for index, (order, assumed) in enumerate(worlds, 1):
        print(f"\nWorld {index} of {len(worlds)}")
        label = "Replay order" if governed else "Order"
        print(plain(f"  {label}: {', '.join(order) or 'no recorded deaths'}"))
        with closing(build_graph({**raw, "simultaneous_deaths": governed}, book)) as graph:
            results = _replay_world(graph, raw, order, assumed, windows(order, recorded))
            failure = next((r for _, r in results if isinstance(r, Refusal)), None)
            if failure is not None:
                refused += 1
                for reason in failure.reasons:
                    print(plain(f"  {failure.decedent}: {reason.code}: {reason.message}"))
                continue
            settled = [r for _, r in results if isinstance(r, Settlement)]
            for result in settled:
                for assumption in result.assumptions:
                    if assumption.startswith("no evidence shows whether "):
                        print(plain(f"  {assumption}"))
            try:
                holdings = {t: _holdings_lines(graph, t, as_of, settled) for t in tracts}
            except ShareRangeError as error:
                refused += 1
                print(plain(f"  share_arithmetic_out_of_range: {error}"))
                continue
            except Refused as error:
                refused += 1
                print(plain(f"  {error}"))
                continue
            for tract, (lines, owners) in holdings.items():
                print(plain("\n".join(lines)))
                shares[tract].append(owners)

    if refused:
        print(
            f"\nSummary unavailable. The engine could not give shares in {refused} of"
            f" {len(worlds)} worlds."
        )
    else:
        _summary(shares)
    return int(bool(refused))
