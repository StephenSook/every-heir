"""A second method for the engine's shares: a plain recursive split of a family tree, worked out
in Python straight from the tree, without the graph.

Each family is a person who died in 2010 under O.C.G.A. 53-2-1, with or without a surviving
spouse, and up to 20 children. Each child either survives or died first leaving up to three
children of their own, four generations down. The family is entered into Relate and settled
through the engine's Cypher reads, and the shares must equal the walk's exactly, or the engine
must refuse with the one code the walk names: no spouse and no surviving line, or no spouse and
no surviving child. tests/test_properties.py runs the same walk on Hypothesis-drawn trees, and
`uv run python scripts/split_check.py` runs it on a pinned seed for the published count.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

from everyheir.engine import Graph, Refusal, Settlement

DEATH = (date(2010, 5, 1), date(2010, 5, 1))
EARLIER = (date(2004, 2, 1), date(2004, 2, 1))
ALIVE = date(2016, 1, 1)
# The published run: this seed, this many families.
SEED = 20261207
COUNT = 1000
MAX_CHILDREN = 20
DEPTH = 4
MAX_KIDS = 3


@dataclass
class Node:
    survives: bool
    kids: list[Node] = field(default_factory=list)


def is_live(node: Node) -> bool:
    return node.survives or any(is_live(k) for k in node.kids)


def expected(spouse: bool, children: list[Node], tag: str = "") -> dict[str, Fraction] | str:
    """The walk: each share by plain recursion over the tree, or the refusal code it names. Ids
    carry `tag` as a prefix, as enter() writes them."""
    lines = [(i, c) for i, c in enumerate(children) if is_live(c)]
    if not spouse and not lines:
        return "no_heirs_in_scope"
    if not spouse and not any(c.survives for c in children):
        return "all_children_predeceased"
    out: dict[str, Fraction] = {}
    rest = Fraction(1)
    if spouse:
        if not lines:
            return {f"{tag}s": Fraction(1)}
        share = max(Fraction(1, len(lines) + 1), Fraction(1, 3))
        out[f"{tag}s"] = share
        rest -= share

    def give(prefix: str, kids: list[tuple[int, Node]], amount: Fraction) -> None:
        for i, kid in kids:
            kid_id = f"{prefix}.{i}"
            part = amount / len(kids)
            if kid.survives:
                out[kid_id] = part
            else:
                give(kid_id, [(j, k) for j, k in enumerate(kid.kids) if is_live(k)], part)

    give(f"{tag}d", lines, rest)
    return out


def enter(g: Graph, parent: str, prefix: str, kids: list[Node]) -> None:
    for i, kid in enumerate(kids):
        kid_id = f"{prefix}.{i}"
        if kid.survives:
            g.add_person(kid_id, kid_id, alive_on=ALIVE)
        else:
            g.add_person(kid_id, kid_id, died=EARLIER)
        g.add_child(kid_id, parent)
        # Only the descendants of someone who died first can inherit; others are not entered,
        # because a person born to a survivor after the death would need a birth date.
        if not kid.survives:
            enter(g, kid_id, kid_id, kid.kids)


def enter_family(g: Graph, spouse: bool, children: list[Node], tag: str = "") -> str:
    """Enter one family under `tag` and return its decedent's id. Families under different tags
    share no person and no link, so each settles on its own."""
    x = f"{tag}x"
    g.add_person(x, "decedent", died=DEATH)
    # The decedent holds one whole tract, so the shares can be read back from the graph.
    g.add_holding(x, f"{tag}t", "tract", 1, 1)
    if spouse:
        g.add_person(f"{tag}s", "spouse", alive_on=ALIVE, sex="F")
        g.add_marriage(x, f"{tag}s")
    enter(g, x, f"{tag}d", children)
    return x


def _once(pairs: list[tuple[str, Fraction]]) -> dict[str, Fraction] | None:
    """The pairs as a dict, or None when a name comes twice, which a dict would hide."""
    found = dict(pairs)
    return found if len(found) == len(pairs) else None


def settled_as_walked(g: Graph, x: str, spouse: bool, children: list[Node], tag: str = "") -> bool:
    """Settle the family's death through the graph: whether the engine gives exactly the walk's
    shares, each heir once, and holdings.cypher reads the same owners back from the graph on a
    later date. A refusal must give the walk's one reason, and leave the tract with the
    decedent."""
    want = expected(spouse, children, tag)
    got = g.settle(x)
    held = g.holdings(f"{tag}t", ALIVE)
    owners = _once([(h.owner, Fraction(h.num, h.den)) for h in held.owners])
    if owners is None or held.unclear or held.total != 1:
        return False
    if isinstance(want, str):
        reasons = [r.code for r in got.reasons] if isinstance(got, Refusal) else []
        return reasons == [want] and owners == {x: Fraction(1)}
    if not isinstance(got, Settlement):
        return False
    shares = _once([(s.heir, Fraction(s.num, s.den)) for s in got.shares])
    return shares is not None and shares == want == owners and sum(shares.values()) == 1


def tree(rng: random.Random, depth: int) -> Node:
    node = Node(survives=rng.random() < 0.5)
    if depth > 0:
        node.kids = [tree(rng, depth - 1) for _ in range(rng.randint(0, MAX_KIDS))]
    return node


def families(seed: int = SEED, count: int = COUNT) -> list[tuple[bool, list[Node]]]:
    """The published families: the same ones on every run of the same seed."""
    rng = random.Random(seed)
    return [
        (rng.random() < 0.5, [tree(rng, DEPTH) for _ in range(rng.randint(0, MAX_CHILDREN))])
        for _ in range(count)
    ]


def run(seed: int = SEED, count: int = COUNT, *, first: int | None = None) -> tuple[int, int]:
    """How many of the families the engine matched, and how many it settled: all of them, or
    only the first `first`. Each family gets its own graph, which is faster here than many in
    one."""
    found = families(seed, count)[:first]
    matched = 0
    for spouse, children in found:
        g = Graph.new()
        try:
            x = enter_family(g, spouse, children)
            matched += settled_as_walked(g, x, spouse, children)
        finally:
            g.close()
    return matched, len(found)


def outcomes(seed: int = SEED, count: int = COUNT) -> dict[str, int]:
    """What the walk alone says of the families, without the graph: how many settle, with how
    many heir shares in all, and how many it refuses."""
    settled = refused = shares = 0
    for spouse, children in families(seed, count):
        want = expected(spouse, children)
        if isinstance(want, str):
            refused += 1
        else:
            settled += 1
            shares += len(want)
    return {"settled": settled, "shares": shares, "refused": refused}


RECORD = Path("results/split-check.json")
MODULE = Path("src/everyheir/split_check.py")
RULES = Path("rules/georgia.json")


def module_sha256(root: Path) -> str:
    return hashlib.sha256((root / MODULE).read_bytes()).hexdigest()


def rules_sha256(root: Path) -> str:
    """The rules file every family settles under, as its bytes."""
    return hashlib.sha256((root / RULES).read_bytes()).hexdigest()


def sources_sha256(root: Path) -> str:
    """The source manifest and every source file it names, each length-prefixed by path: a
    rule is used only while its quotes are still in these files."""
    from everyheir.quotes import manifest_files

    digest = hashlib.sha256()
    for path in ["sources/manifest.json", *sorted(manifest_files(root))]:
        for part in (path.encode("utf-8"), (root / path).read_bytes()):
            digest.update(f"{len(part)}:".encode())
            digest.update(part)
    return digest.hexdigest()


def record_problems(doc: dict[str, Any], root: Path) -> list[str]:
    """Why a results/split-check.json no longer speaks for this checkout, or nothing: the
    engine, the rules, Relate or this module changed since it was written, its seed or count
    isn't this module's, or its counts aren't the walk's own or can't be true."""
    from importlib.metadata import version

    from everyheir import court_check as cc

    out = []
    if doc.get("engine_sha256") != cc.engine_sha256(root):
        out.append("the engine changed since it was written")
    if doc.get("rules_sha256") != rules_sha256(root):
        out.append(f"{RULES.as_posix()} changed since it was written")
    if doc.get("sources_sha256") != sources_sha256(root):
        out.append("a source file the rules quote changed since it was written")
    if doc.get("relate_version") != version("relate-db"):
        out.append("it was written with another Relate version")
    if doc.get("split_check_sha256") != module_sha256(root):
        out.append(f"{MODULE.as_posix()} changed since it was written")
    if doc.get("seed") != SEED or doc.get("families") != COUNT:
        out.append("its seed or count isn't the module's")
    matched = doc.get("matched")
    if not isinstance(matched, int) or isinstance(matched, bool) or not 0 <= matched <= COUNT:
        out.append("its matched count isn't a count of its families")
    # The walk's own outcomes come from the seed alone, without the graph, so they're
    # recounted here rather than trusted.
    if {k: doc.get(k) for k in ("settled", "shares", "refused")} != outcomes(SEED, COUNT):
        out.append("its settled, shares and refused aren't the walk's own counts")
    return out


def line(matched: int, total: int) -> str:
    return (
        f"{total} generated families: the graph matched a plain recursive split"
        f" {matched} of {total}"
    )
