"""Made-up families for the nearest-degree rule and the after-born rule, in the export format, for
parity tests: vectors/remote-heirs.json.

    uv run python -m everyheir.remote_vectors            # write vectors/remote-heirs.json
    uv run python -m everyheir.remote_vectors --check    # exit 1 if the committed file is stale

Test data, not evidence. Each family is built by hand, named by role, to exercise one rule
(docs/remote-heirs/ has one page per rule, naming the families that exercise it). The expected
values are the Python engine's own output in release mode, written by the same code as
data/export: the page's worker and both phones replay each family and must agree with it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from everyheir import export
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

OUT = REPO_ROOT / "vectors" / "remote-heirs.json"
DIED = ["2010-05-01", "2010-05-01"]
BEFORE = ["2001-03-01", "2001-03-01"]
ALIVE_ON = "2015-01-01"
NOTE = (
    "Test data, not evidence. Made-up families built by everyheir.remote_vectors to exercise the"
    " nearest-degree rule (O.C.G.A. 53-2-1(b)(2), (c)(2) and (c)(4) to (c)(8)) and the after-born"
    " rule ((b)(1)), in the export format, with the Python engine's own outcomes in release mode."
    " The page and the phones replay each one and must agree. Not real families and not legal"
    " advice."
)
VECTOR_NOTE = (
    "Test data, not evidence. A made-up family built to exercise {what}, not a real family."
    " Expected values are the Python engine's own output in release mode."
)


class Family:
    """One made-up family: the person who held the land dies, then any listed later deaths."""

    def __init__(self, died: list[str] = DIED) -> None:
        self.people: list[dict[str, Any]] = [
            {"id": "a", "name": "the person who held the land", "sex": "M", "died": died}
        ]
        self.children: list[dict[str, str]] = []
        self.marriages: list[dict[str, str]] = []
        self.together: list[dict[str, list[str]]] = []
        self.later: list[str] = []

    def person(self, pid: str, *parents: str, **facts: Any) -> Family:
        self.people.append({"id": pid, "name": pid.replace("-", " "), "sex": None, **facts})
        self.children += [{"child": pid, "parent": parent} for parent in parents]
        return self

    def alive(self, pid: str, *parents: str) -> Family:
        return self.person(pid, *parents, alive_on=ALIVE_ON)

    def dead(self, pid: str, *parents: str) -> Family:
        return self.person(pid, *parents, died=BEFORE)

    def parent_of(self, child: str, *parents: str) -> Family:
        self.children += [{"child": child, "parent": parent} for parent in parents]
        return self

    def raw(self) -> dict[str, Any]:
        return {
            "people": self.people,
            "children": self.children,
            "marriages": self.marriages,
            "simultaneous_deaths": self.together,
            "holdings": [
                {"person": "a", "tract": "land", "tract_name": "the land", "share": [1, 1]}
            ],
            "deaths": ["a", *self.later],
        }


def _parents(f: Family, alive: bool = False) -> Family:
    (f.alive if alive else f.dead)("mother")
    (f.alive if alive else f.dead)("father")
    return f.parent_of("a", "mother", "father")


def _grandmother(f: Family) -> Family:
    _parents(f).dead("grandmother")
    return f.parent_of("father", "grandmother")


def families() -> list[tuple[str, str, Family]]:
    """(id, what it exercises, family), in the order the file lists them."""
    out: list[tuple[str, str, Family]] = []

    def add(fid: str, what: str, f: Family) -> None:
        out.append((fid, what, f))

    add("parents-both", "both parents surviving, (c)(4)", _parents(Family(), alive=True))
    f = Family().alive("mother").dead("father").parent_of("a", "mother", "father")
    add("parents-one", "one parent surviving, (c)(4)", f)
    f = Family().person("mother").parent_of("a", "mother")
    add("parent-unclear", "a parent the record can't place, refused", f)
    f = _parents(Family()).alive("s1", "mother", "father").dead("s2", "mother", "father")
    f.alive("n1", "s2").alive("n2", "s2")
    add("siblings-per-stirpes", "a surviving sibling and a dead sibling's children, (c)(5)", f)
    f = _parents(Family()).dead("s1", "mother", "father").dead("s2", "mother", "father")
    f.alive("n1", "s1").alive("n2", "s2").alive("n3", "s2")
    add("nieces-per-capita", "no sibling surviving, nieces and nephews equally, (c)(5)", f)
    f = _parents(Family()).dead("s1", "mother", "father").alive("n1", "s1").dead("n2", "s1")
    f.alive("g1", "n2").alive("g2", "n2")
    add("niece-descendants", "a dead niece's descendants per stirpes, (c)(5)", f)
    f = _parents(Family()).dead("stepmother")
    f.alive("full", "mother", "father").alive("half", "father", "stepmother")
    add("half-blood-sibling", "a half-blood sibling counted as whole-blood, (b)(2)", f)
    f = _parents(Family()).alive("grandmother").alive("grandfather")
    f.parent_of("father", "grandmother", "grandfather")
    add("grandparents", "surviving grandparents, (c)(6)", f)
    f = _parents(Family()).dead("grandmother").dead("grandfather")
    f.parent_of("father", "grandmother", "grandfather")
    f.alive("u1", "grandmother", "grandfather").dead("u2", "grandmother", "grandfather")
    f.alive("c1", "u2").alive("c2", "u2").dead("c3", "u2").alive("c3-child", "c3")
    add("uncles-and-aunts", "an uncle, and a dead uncle's children only, (c)(7)", f)
    f = _grandmother(Family()).dead("u1", "grandmother").dead("u2", "grandmother")
    f.alive("c1", "u1").alive("c2", "u2").alive("c3", "u2")
    add("first-cousins", "no uncle or aunt surviving, first cousins equally, (c)(7)", f)
    f = (
        _grandmother(Family())
        .alive("great-grandmother")
        .parent_of("grandmother", "great-grandmother")
    )
    f.dead("u1", "grandmother").dead("c1", "u1").alive("c1-child", "c1")
    add("remote-fewest-steps", "the fewest steps up and down, (c)(8)", f)
    f = (
        _grandmother(Family())
        .dead("great-grandmother")
        .parent_of("grandmother", "great-grandmother")
    )
    f.dead("great-uncle", "great-grandmother").dead("c1", "great-uncle")
    f.alive("second-1", "c1").alive("second-2", "c1")
    add("remote-tie", "two relatives at the same remote degree, (c)(8)", f)
    f = _parents(Family()).dead("s1", "mother", "father").dead("s2", "mother", "father")
    f.alive("n", "s1", "s2")
    add("two-lines", "a relative reached by two lines, refused", f)
    f = Family().alive("mother").person("father", died=DIED).parent_of("a", "mother", "father")
    f.together.append({"people": ["a", "father"]})
    add("parent-died-together", "a parent who died with the decedent, simultaneous deaths", f)
    add("no-relative", "no relative at all, refused", Family())
    f = Family(died=["1990-05-01", "1990-05-01"]).alive("mother").parent_of("a", "mother")
    add("older-era-parent", "an era that doesn't quote the nearest-degree rule", f)
    f = Family(died=["2023-05-01", "2023-05-01"])
    f.person("mother", alive_on="2024-01-01").parent_of("a", "mother")
    add("era-2022-parent", "the 2022 era's nearest-degree rule", f)
    add("later-death", "a parent who inherits and dies later, by descent", _later_death())
    f = _grandmother(Family()).alive("aunt", "grandmother").dead("uncle", "grandmother")
    f.person("cousin", "uncle")
    add("cousin-unclear", "a dead uncle's child the record can't place, refused", f)
    f = _grandmother(Family()).alive("aunt", "grandmother")
    f.dead("u1", "grandmother").dead("u2", "grandmother").dead("c1", "u1").dead("c2", "u2")
    f.alive("kid", "c1", "c2")
    add("cousins-two-lines-below", "two lines below the first cousins, which don't count", f)
    f = _parents(Family()).dead("stepfather").alive("t", "mother", "father")
    f.dead("d", "mother", "stepfather").alive("s", "father", "d")
    add("sibling-also-niece", "a sibling who is also a dead sibling's child, refused", f)
    f = _parents(Family()).dead("stepmother").dead("stepfather")
    f.alive("s1", "mother", "stepfather").alive("s2", "father", "stepmother")
    f.alive("n", "s1", "s2")
    add("half-siblings-child", "two lines below siblings who take, which don't count", f)
    f = Family()
    child = "a"
    for n in range(1, 32):
        (f.alive if n == 31 else f.dead)(f"ancestor-{n}")
        f.parent_of(child, f"ancestor-{n}")
        child = f"ancestor-{n}"
    add("relative-past-the-bound", "a relative 31 generations up, refused", f)
    for links in (30, 31):
        f = _parents(Family()).alive("b", "mother", "father").dead("line-1", "mother", "father")
        for n in range(2, links):
            f.dead(f"line-{n}", f"line-{n - 1}")
        f.alive("h", "b", f"line-{links - 1}")
        add(f"long-line-{links}", f"a share carried down a line {links} links long", f)
    f = Family(died=["2010-06-01", "2010-06-01"])
    f.person("c", "a", born=["2010-05-31", "2010-06-02"], alive_on="2010-05-01")
    f.people[-1]["died"] = ["2010-06-03", "2010-06-03"]
    add("sighting-before-birth", "a day alive before every possible birth, refused", f)
    f = Family().alive("mother").parent_of("a", "mother")
    f.person("s", "mother", died=DIED, born=["1980-01-01", "1980-01-01"])
    f.together.append({"people": ["a", "s"]})
    add("died-together-same-either-way", "a sibling who died together, the same either way", f)
    f = _grandmother(Family()).alive("aunt", "grandmother").dead("u1", "grandmother")
    f.dead("u", "grandmother", "u1").dead("u-child", "u").alive("u-grandchild", "u-child")
    add("uncle-grandchild", "a dead uncle's grandchild, not a second line", f)
    f = Family().dead("p").dead("q").parent_of("a", "p", "q")
    for parent, grand in (("p", ("gp1", "gp2")), ("q", ("gq1", "gq2"))):
        for g in grand:
            f.dead(g)
        f.parent_of(parent, *grand)
    f.alive("u", "gp1", "gq1")
    add("half-uncle-both-parents", "an uncle half-blood through both parents, (b)(2)", f)
    # The q links are entered first, so only the sorted path lists pick the chain through p.
    f = Family()
    for pid in ("q", "p", "q1", "p1", "g"):
        f.dead(pid)
    f.parent_of("a", "q", "p").parent_of("q", "q1").parent_of("p", "p1")
    f.parent_of("q1", "g").parent_of("p1", "g")
    f.alive("u", "g")
    add("equal-chains", "two equally short chains to one relative, (c)(8)", f)
    f = Family()
    f.person("s", alive_on=ALIVE_ON, sex="F")
    f.marriages.append({"a": "a", "b": "s"})
    f.alive("c1", "a", "s")
    f.person("c2", "a", "s", born=["2010-09-01", "2010-09-01"], alive_on=ALIVE_ON)
    add("after-born-within", "a child born within ten months and alive after, (b)(1)", f)
    f = Family()
    f.person("s", alive_on=ALIVE_ON, sex="F")
    f.marriages.append({"a": "a", "b": "s"})
    f.alive("c1", "a", "s")
    f.person("c2", "a", "s", born=["2011-04-01", "2011-04-01"], alive_on=ALIVE_ON)
    add("after-born-outside", "a child born eleven months after, refused, (b)(1)", f)
    for days, fid in ((19, "after-born-six-days"), (20, "after-born-seven-days")):
        f = Family(died=["2010-01-01", "2010-01-01"])
        f.person("s", alive_on=ALIVE_ON, sex="F")
        f.marriages.append({"a": "a", "b": "s"})
        f.alive("c1", "a", "s")
        died = [f"2010-03-{days}", f"2010-03-{days}"]
        f.person("c2", "a", "s", born=["2010-03-13", "2010-03-13"], died=died)
        add(fid, f"a child born after the death who died {days - 13} days after birth, (b)(1)", f)
    f = Family(died=["2010-01-31", "2010-01-31"])
    f.person("s", alive_on=ALIVE_ON, sex="F")
    f.marriages.append({"a": "a", "b": "s"})
    f.alive("c1", "a", "s")
    f.person("c2", "a", "s", born=["2010-11-30", "2010-11-30"], alive_on=ALIVE_ON)
    add("after-born-on-the-anniversary", "a birth on the ten-month anniversary, refused, (b)(1)", f)
    return out


def _later_death() -> Family:
    """The mother inherits from the person who held the land and dies in 2012, leaving that
    person's surviving sibling as her own child."""
    f = Family()
    f.person("mother", died=["2012-06-01", "2012-06-01"])
    f.dead("father")
    f.parent_of("a", "mother", "father")
    f.alive("s1", "mother", "father")
    f.later.append("mother")
    return f


def generate(book: RuleBook) -> list[dict[str, Any]]:
    return [
        export.document(
            f.raw(),
            book,
            note=VECTOR_NOTE.format(what=what),
            family_id=f"remote-{fid}",
            title=f"Remote heirs vector: {fid}",
            set_name="test-vector",
        )
        for fid, what, f in families()
    ]


def render(book: RuleBook) -> str:
    """One vector per line, so a change shows up as the vectors it touched."""
    lines = [json.dumps(v, ensure_ascii=False, separators=(",", ":")) for v in generate(book)]
    return (
        "{\n"
        f'  "note": {json.dumps(NOTE, ensure_ascii=False)},\n'
        f'  "count": {len(lines)},\n'
        '  "vectors": [\n    ' + ",\n    ".join(lines) + "\n  ]\n}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m everyheir.remote_vectors")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args(argv)
    text = render(load_rules())
    if args.check:
        current = args.out.is_file() and args.out.read_text(encoding="utf-8") == text
        print(f"{args.out.name} is current" if current else f"{args.out.name} is stale")
        return 0 if current else 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {len(families())} vectors to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
