"""Georgia shares and refusal boundaries under the 1982 Code and the 1985 amendment."""

import json
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

import pytest

from everyheir.cypher import query
from everyheir.engine import Graph, Refusal, Settlement
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

CODE = "ga-1982-ocga-53-4-2"
AMENDMENT = "ga-1985-ocga-53-4-2"
# The quote a floor share cites, written out here and not read from the engine. The 1985 era's
# one-fourth sits inside its spouse-and-descendants sentence, so it has no entry.
FLOOR_QUOTE_BY_ERA = {CODE: "one-fifth"}


@pytest.fixture(scope="module")
def book() -> RuleBook:
    return load_rules()


@contextmanager
def family(
    book: RuleBook,
    day: str,
    *,
    decedent: str = "husband",
    spouse: bool = True,
    children: int = 2,
    development: bool = True,
) -> Iterator[Graph]:
    died = date.fromisoformat(day)
    sexes = {"wife": "F", "husband": "M"}
    with closing(Graph.new(book=book, development=development)) as graph:
        graph.add_person(decedent, decedent, died=(died, died), sex=sexes[decedent])
        graph.add_holding(decedent, "tract", "tract", 1, 1)
        if spouse:
            survivor = "wife" if decedent == "husband" else "husband"
            graph.add_person(
                survivor, survivor, alive_on=died + timedelta(days=1), sex=sexes[survivor]
            )
            graph.add_marriage(decedent, survivor)
        for n in range(1, children + 1):
            child = f"child-{n}"
            graph.add_person(child, child, alive_on=died + timedelta(days=1))
            graph.add_child(child, decedent)
        yield graph


def assert_shares(
    result: Settlement | Refusal, book: RuleBook, era_id: str, expected: dict[str, Fraction]
) -> None:
    assert isinstance(result, Settlement), result
    assert result.era_id == era_id
    assert {s.heir: Fraction(s.num, s.den) for s in result.shares} == expected
    quotes = {q.id: q for q in book.era(era_id).quotes}
    for share in result.shares:
        line = "children-first-degree"
        if share.heir in {"wife", "husband"}:
            line = "spouse-alone" if len(expected) == 1 else "spouse-and-descendants"
            # A share above a child's part is the floor, and rests on the clause that sets it.
            if len(expected) > 1 and expected[share.heir] > Fraction(1, len(expected)):
                line = FLOOR_QUOTE_BY_ERA.get(era_id, line)
        assert share.quote_id == line
        assert share.quote_text == quotes[line].text
        assert share.source_url == quotes[line].url
        assert quotes[line].cite and share.quote_text and share.source_url


@pytest.mark.parametrize(
    ("day", "era", "decedent", "children", "spouse_share", "child_share"),
    [
        ("1982-11-01", CODE, "husband", 2, Fraction(1, 3), Fraction(1, 3)),
        ("1985-06-30", CODE, "husband", 6, Fraction(1, 5), Fraction(2, 15)),
        ("1985-07-01", AMENDMENT, "husband", 2, Fraction(1, 3), Fraction(1, 3)),
        ("1997-12-31", AMENDMENT, "wife", 2, Fraction(1, 3), Fraction(1, 3)),
        ("1990-01-01", AMENDMENT, "husband", 5, Fraction(1, 4), Fraction(3, 20)),
    ],
)
def test_spouse_and_children(
    book: RuleBook,
    day: str,
    era: str,
    decedent: str,
    children: int,
    spouse_share: Fraction,
    child_share: Fraction,
) -> None:
    survivor = "wife" if decedent == "husband" else "husband"
    expected = {
        survivor: spouse_share,
        **{f"child-{n}": child_share for n in range(1, children + 1)},
    }
    with family(book, day, decedent=decedent, children=children) as graph:
        assert_shares(graph.settle(decedent), book, era, expected)


@pytest.mark.parametrize(("day", "era"), [("1984-01-01", CODE), ("1990-01-01", AMENDMENT)])
def test_grandchildren_take_their_parents_share(book: RuleBook, day: str, era: str) -> None:
    died = date.fromisoformat(day)
    before = died - timedelta(days=1)
    with family(book, day, spouse=False, children=1) as graph:
        graph.add_person("child-2", "child-2", died=(before, before))
        graph.add_child("child-2", "husband")
        for role in ("grandchild-1", "grandchild-2"):
            graph.add_person(role, role, alive_on=died + timedelta(days=1))
            graph.add_child(role, "child-2")
        assert_shares(
            graph.settle("husband"),
            book,
            era,
            {
                "child-1": Fraction(1, 2),
                "grandchild-1": Fraction(1, 4),
                "grandchild-2": Fraction(1, 4),
            },
        )


@pytest.mark.parametrize(
    ("day", "era"),
    [
        ("1982-10-31", "ga-1969-widow-takes"),
        ("1982-11-01", CODE),
        ("1985-06-30", CODE),
        ("1985-07-01", AMENDMENT),
        ("1997-12-31", AMENDMENT),
        ("1998-01-01", "ga-ocga-53-2-1"),
    ],
)
def test_spouse_alone_on_each_side_of_each_boundary(book: RuleBook, day: str, era: str) -> None:
    with family(book, day, children=0) as graph:
        assert_shares(graph.settle("husband"), book, era, {"wife": Fraction(1)})


def snapshot(graph: Graph) -> list[str]:
    rows = graph.query(query("store_nodes")) + graph.query(query("store_relationships"))
    return sorted(repr(sorted(row.items())) for row in rows)


@pytest.mark.parametrize(
    ("day", "decedent", "children", "development", "code"),
    [
        ("1983-01-01", "husband", 5, True, "shares_count_unsettled"),
        ("1983-01-01", "wife", 2, True, "spouse_not_covered"),
        ("1986-01-01", "husband", 4, True, "shares_count_unsettled"),
        ("1983-01-01", "wife", 2, False, "spouse_not_covered"),
        ("1986-01-01", "husband", 4, False, "shares_count_unsettled"),
    ],
)
def test_refused_death_leaves_the_graph_unchanged(
    book: RuleBook, day: str, decedent: str, children: int, development: bool, code: str
) -> None:
    with family(book, day, decedent=decedent, children=children, development=development) as graph:
        before = snapshot(graph)
        result = graph.settle(decedent)
        assert isinstance(result, Refusal)
        assert snapshot(graph) == before
        assert [r.code for r in result.reasons] == [code]


def test_both_eras_are_person_checked_for_release(book: RuleBook) -> None:
    for era_id in ("ga-1982-ocga-53-4-2", "ga-1985-ocga-53-4-2"):
        era = book.era(era_id)
        assert era.verified and era.person_checked, era.person_problems


def death_blocks(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        if "era" in node and "shares" in node:
            yield node
        for value in node.values():
            yield from death_blocks(value)
    elif isinstance(node, list):
        for value in node:
            yield from death_blocks(value)


def test_no_committed_share_in_the_1982_era_cites_surviving_husband() -> None:
    """53-4-3 goes on past the quoted clause, and the engine refuses every husband in this era,
    so no share anywhere may rest on that clause."""
    files = [
        *(p for p in sorted((REPO_ROOT / "data/export").glob("*.json")) if p.name != "schema.json"),
        *sorted((REPO_ROOT / "vectors").glob("*.json")),
        *sorted((REPO_ROOT / "ios/EveryHeirCore/Tests/Vectors").glob("*.json")),
        *sorted((REPO_ROOT / "results").glob("check-opinions-*.json")),
    ]
    cited = [
        share["quote_id"]
        for path in files
        for block in death_blocks(json.loads(path.read_text(encoding="utf-8")))
        if block["era"] == "ga-1982-ocga-53-4-2"
        for share in block["shares"] or []
    ]
    assert len(cited) >= 25, "the scan found too few 1982 shares to mean anything"
    assert "surviving-husband" not in cited


def test_renunciation_and_the_exact_floor_count_are_named_as_limits() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    limits = readme.split("### Limits", 1)[1].split("\n### ", 1)[0]
    assert "It assumes no heir renounced their share." in limits
    assert "O.C.G.A. 53-1-20" in limits and "Act 685" in limits
    # The exact floor count is in the rest of the limits, which the README links.
    rest = (REPO_ROOT / "docs" / "limits.md").read_text(encoding="utf-8")
    assert "[docs/limits.md](docs/limits.md)" in limits
    assert "`shares_count_unsettled`" in rest and "Tolbert v. Murrell" in rest
    rules = json.loads((REPO_ROOT / "rules/georgia.json").read_text(encoding="utf-8"))
    (era,) = [e for e in rules["eras"] if e["id"] == "ga-1985-ocga-53-4-2"]
    assert "renounce" in era["note"]


FLOOR_LIMIT = (
    "When the 1982 to 1985 widow's floor of one-fifth applies, the share cites the child's-part"
    " sentence, not the one-fifth clause."
)


def floor_case(died: date, children: int) -> Settlement:
    later = date(2030, 1, 1)
    g = Graph.new(book=load_rules(REPO_ROOT))
    with closing(g):
        g.add_person("h", "husband", died=(died, died), sex="M")
        g.add_holding("h", "t", "the tract", 1, 1)
        g.add_person("w", "widow", alive_on=later, sex="F")
        g.add_marriage("h", "w")
        for i in range(1, children + 1):
            g.add_person(f"c{i}", f"child {i}", alive_on=later)
            g.add_child(f"c{i}", "h")
        result = g.settle("h")
    assert isinstance(result, Settlement), result
    return result


def test_a_1983_widows_one_fifth_floor_cites_the_one_fifth_clause() -> None:
    """Six child lines in 1983 give the widow her floor of 1/5, above a child's part of 1/7. Her
    share cites the clause that sets the one-fifth, not the child's-part sentence."""
    result = floor_case(date(1983, 6, 1), 6)
    assert result.era_id == "ga-1982-ocga-53-4-2"
    (widow,) = [s for s in result.shares if s.heir == "w"]
    assert Fraction(widow.num, widow.den) == Fraction(1, 5)
    assert widow.quote_id == "one-fifth" and "fifth" in widow.quote_text
    readme = " ".join((REPO_ROOT / "README.md").read_text(encoding="utf-8").split())
    assert FLOOR_LIMIT not in readme


def test_a_1990_one_fourth_floor_cites_the_sentence_that_holds_it() -> None:
    """The 1985 era has no separate one-fourth quote: its spouse-and-descendants sentence holds
    the one-fourth clause, so the floor share cites that sentence."""
    result = floor_case(date(1990, 6, 1), 5)
    assert result.era_id == "ga-1985-ocga-53-4-2"
    (spouse,) = [s for s in result.shares if s.heir == "w"]
    assert Fraction(spouse.num, spouse.den) == Fraction(1, 4)
    assert spouse.quote_id == "spouse-and-descendants" and "one-fourth" in spouse.quote_text


def test_a_childs_part_above_the_floor_cites_the_childs_part_sentence() -> None:
    """Two child lines in 1983 give the widow a child's part of 1/3, above the floor."""
    result = floor_case(date(1983, 6, 1), 2)
    (widow,) = [s for s in result.shares if s.heir == "w"]
    assert Fraction(widow.num, widow.den) == Fraction(1, 3)
    assert widow.quote_id == "spouse-and-descendants"


def test_the_death_context_names_each_eras_floor_quote() -> None:
    """Every client reads the floor's quote from the same Cypher, so all four cite alike."""
    g = Graph.new(book=load_rules(REPO_ROOT))
    with closing(g):
        g.add_person("h", "husband", died=(date(1983, 6, 1), date(1990, 6, 1)), sex="M")
        (row,) = g.query(query("death_context"), x="h")
    floors = {era["id"]: era["floor_quote"] for era in row["eras"]}
    assert floors["ga-1982-ocga-53-4-2"] == "one-fifth"
    assert floors["ga-1985-ocga-53-4-2"] is None


def test_every_eras_floor_quote_is_the_same_in_python_and_the_shared_cypher() -> None:
    """Python reads the floor quote from the era; the other clients read it from
    death_context.cypher. Both must name the same quote for every era."""
    from everyheir.engine import floor_quote

    book = load_rules(REPO_ROOT)
    g = Graph.new(book=book)
    with closing(g):
        g.add_person("h", "husband", died=(date(1800, 1, 1), date(2026, 12, 31)), sex="M")
        (row,) = g.query(query("death_context"), x="h")
    from_cypher = {era["id"]: era["floor_quote"] for era in row["eras"]}
    assert set(from_cypher) == {era.id for era in book.eras}
    assert from_cypher == {era.id: floor_quote(era) for era in book.eras}
    assert [k for k, v in from_cypher.items() if v] == ["ga-1982-ocga-53-4-2"]


def test_an_unreduced_floor_names_the_same_quote_in_python_and_the_shared_cypher() -> None:
    """A floor written 2/10 is still one-fifth. Python compares the fraction's value, so the
    Cypher must too, or Python and the other three clients cite different quotes."""
    from everyheir.engine import floor_quote

    book = load_rules(REPO_ROOT)
    code = book.era(CODE)
    assert code.spouse is not None
    # Test fixture: the 1982 era's floor written unreduced, in memory only.
    unreduced = replace(code, spouse=replace(code.spouse, floor_num=2, floor_den=10))
    book = replace(book, eras=tuple(unreduced if e.id == CODE else e for e in book.eras))
    g = Graph.new(book=book, development=True)
    with closing(g):
        g.add_person("h", "husband", died=(date(1983, 6, 1), date(1983, 6, 1)), sex="M")
        (row,) = g.query(query("death_context"), x="h")
    (era,) = row["eras"]
    assert (era["floor_num"], era["floor_den"]) == (2, 10)
    assert era["floor_quote"] == floor_quote(unreduced) == "one-fifth"
