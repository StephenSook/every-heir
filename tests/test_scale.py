"""A real-sized family settles fast. The descendant and holdings reads list every path through
the family, so a dense made-up graph can grow exponentially; a real family stays small.
Test fixtures, not evidence."""

from __future__ import annotations

import time
from datetime import date

from everyheir.engine import Graph, Settlement

SECONDS = 5.0
YEARS = (1999, 2002, 2005, 2008, 2011)


def six_generations() -> tuple[Graph, list[str]]:
    """x and five generations below, three children each. Every generation dies a few years
    after its parent, and the fifth is alive: 121 deaths, 243 living heirs."""
    g = Graph.new(development=True)
    g.add_person("x", "generation 0", died=(date(YEARS[0], 5, 1),) * 2)
    level, deaths = ["x"], ["x"]
    for gen in range(1, 6):
        below = []
        for parent in level:
            for k in range(3):
                pid = f"{parent}-{k}"
                if gen < 5:
                    g.add_person(pid, f"generation {gen}", died=(date(YEARS[gen], 5, 1),) * 2)
                    deaths.append(pid)
                else:
                    g.add_person(pid, f"generation {gen}", alive_on=date(2020, 1, 1))
                g.add_child(pid, parent)
                below.append(pid)
        level = below
    g.add_holding("x", "t", "tract", 1, 1)
    return g, deaths


def test_a_six_generation_family_settles_every_death_within_the_stated_time() -> None:
    start = time.perf_counter()
    g, deaths = six_generations()
    assert len(deaths) == 121
    for death in deaths:
        assert isinstance(g.settle(death), Settlement), death
    held = g.holdings("t", date(2020, 1, 1))
    elapsed = time.perf_counter() - start
    assert len(held.owners) == 243
    assert {(o.num, o.den) for o in held.owners} == {(1, 243)}
    assert elapsed < SECONDS, f"{elapsed:.2f}s"
