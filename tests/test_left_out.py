"""Who took nothing at one settled death, from the recorded family and share edges."""

from contextlib import closing
from datetime import date
from pathlib import Path

from everyheir import cli
from everyheir.cypher import query
from everyheir.engine import Graph, Settlement
from everyheir.export import settle_in_order
from everyheir.families import build_graph, family_paths, load_family
from everyheir.rules import REPO_ROOT, load_rules

DIED = (date(2010, 5, 1), date(2010, 5, 1))
LATER = date(2015, 1, 1)


def test_left_out_explains_each_branch_of_a_settled_family() -> None:
    with closing(Graph.new()) as graph:
        graph.add_person("husband", "husband", died=DIED, sex="M")
        graph.add_person("wife", "wife", alive_on=LATER, sex="F")
        graph.add_marriage("wife", "husband")
        for person in ("child-a", "grandchild-a1", "grandchild-b1", "grandchild-b2", "brother"):
            graph.add_person(person, person.replace("-", " "), alive_on=LATER)
        graph.add_person("father", "", alive_on=LATER)
        graph.add_person("child-b", "child b", died=(date(2001, 3, 1), date(2001, 3, 1)))
        graph.add_person("child-c", "child c", died=(date(2004, 1, 1), date(2004, 5, 31)))
        for child in ("child-a", "child-b", "child-c"):
            graph.add_child(child, "husband")
        graph.add_child("child-a", "wife")
        graph.add_child("grandchild-a1", "child-a")
        graph.add_child("grandchild-b1", "child-b")
        graph.add_child("grandchild-b2", "child-b")
        graph.add_child("husband", "father")
        graph.add_child("brother", "father")

        result = graph.settle("husband")
        assert isinstance(result, Settlement) and result.era_id == "ga-ocga-53-2-1"
        assert {s.heir for s in result.shares} == {
            "wife",
            "child-a",
            "grandchild-b1",
            "grandchild-b2",
        }
        left = graph.left_out("husband")
        takers = "child a, grandchild b1, grandchild b2, wife"
        assert [(p.person, p.name, p.reason, p.detail) for p in left] == [
            ("brother", "brother", "outside_the_line_that_took", takers),
            ("child-b", "child b", "died_before", "2001-03-01"),
            ("child-c", "child c", "died_before", "2004-01-01 to 2004-05-31"),
            ("father", "father", "outside_the_line_that_took", takers),
            ("grandchild-a1", "grandchild a1", "line_taken_by_closer", "child a"),
        ]
        assert graph.left_out("child-b") == []


def test_left_out_explains_the_widows_dower_in_the_graph_and_cli() -> None:
    with closing(Graph.new()) as graph:
        day = date(1920, 5, 1)
        graph.add_person("x", "Husband", died=(day, day), sex="M", spouse_election="dower")
        graph.add_person("w", "Widow", alive_on=LATER, sex="F")
        graph.add_person("c", "Child", alive_on=LATER)
        graph.add_marriage("x", "w")
        graph.add_child("c", "x")
        result = graph.settle("x")
        assert isinstance(result, Settlement)
        assert [s.heir for s in result.shares] == ["c"]
        left = graph.left_out("x")
        assert [(p.person, p.reason, p.detail) for p in left] == [("w", "took_dower", "")]
        raw = {"people": [{"id": "x", "name": "Husband", "died": day.isoformat()}]}
        lines = cli._death_block(raw, "x", result, None, left)
        assert any(
            "Widow took dower, a life interest, in place of a share of the land" in line
            for line in lines
        )
        assert not any("took nothing" in line for line in lines)


def test_left_out_explains_a_widow_who_made_no_election() -> None:
    with closing(Graph.new()) as graph:
        day = date(1920, 5, 1)
        graph.add_person("x", "Husband", died=(day, day), sex="M", spouse_election="none")
        graph.add_person("w", "Widow", alive_on=LATER, sex="F")
        graph.add_person("c", "Child", alive_on=LATER)
        graph.add_marriage("x", "w")
        graph.add_child("c", "x")
        result = graph.settle("x")
        assert isinstance(result, Settlement)
        assert [s.heir for s in result.shares] == ["c"]
        left = graph.left_out("x")
        assert [(p.person, p.reason, p.detail) for p in left] == [("w", "no_election", "")]
        raw = {"people": [{"id": "x", "name": "Husband", "died": day.isoformat()}]}
        lines = cli._death_block(raw, "x", result, None, left)
        assert any(
            "took nothing: Widow (the record shows she made no election of a child's part)" in line
            for line in lines
        )
        assert not any("does not explain" in line for line in lines)


def test_each_simultaneous_spouse_names_the_rule_from_a_read_only_store(tmp_path: Path) -> None:
    path = tmp_path / "family.rl"
    with closing(Graph.new(path=path)) as graph:
        graph.add_person("a", "spouse a", died=DIED)
        graph.add_person("b", "spouse b", died=DIED)
        graph.add_person("child", "child", alive_on=LATER)
        graph.add_marriage("a", "b")
        graph.add_simultaneous_death("b", "a")
        graph.add_child("child", "a")
        graph.add_child("child", "b")
        for spouse in ("a", "b"):
            assert isinstance(graph.settle(spouse), Settlement)
        graph.flush()
    with closing(Graph.open(path)) as graph:
        for spouse, other in (("a", "b"), ("b", "a")):
            (row,) = graph.left_out(spouse)
            assert (row.person, row.reason, row.detail) == (
                other,
                "treated_as_died_before",
                "O.C.G.A. 53-10-2",
            )


def test_someone_born_after_the_death_is_not_listed() -> None:
    """A grandchild known to be born after the death was no relative at it, so the list leaves
    them out (the web's land chart drops them the same way)."""
    with closing(Graph.new()) as graph:
        graph.add_person("x", "decedent", died=DIED)
        graph.add_person("c", "child", alive_on=LATER)
        graph.add_person("g", "grandchild", born=(date(2012, 3, 1), date(2012, 3, 1)))
        graph.add_person("g0", "older grandchild", born=(date(2005, 1, 1), date(2005, 1, 1)))
        graph.add_child("c", "x")
        graph.add_child("g", "c")
        graph.add_child("g0", "c")
        result = graph.settle("x")
        assert isinstance(result, Settlement)
        assert [s.heir for s in result.shares] == ["c"]
        left = graph.left_out("x")
        assert [(p.person, p.reason, p.detail) for p in left] == [
            ("g0", "line_taken_by_closer", "child")
        ]


def test_a_parent_who_died_with_the_decedent_names_the_rule() -> None:
    """With no spouse or descendant, the parents' class takes, and a parent in the same
    disaster is treated as dying first: the reason names the rule, not 'does not explain'."""
    with closing(Graph.new()) as graph:
        graph.add_person("x", "decedent", died=DIED)
        graph.add_person("father", "father", died=DIED)
        graph.add_person("mother", "mother", alive_on=LATER)
        graph.add_child("x", "father")
        graph.add_child("x", "mother")
        graph.add_simultaneous_death("father", "x")
        result = graph.settle("x")
        assert isinstance(result, Settlement)
        assert [s.heir for s in result.shares] == ["mother"]
        left = graph.left_out("x")
        assert [(p.person, p.reason, p.detail) for p in left] == [
            ("father", "treated_as_died_before", "O.C.G.A. 53-10-2")
        ]


def test_every_linked_reed_relative_has_a_share_or_an_explanation() -> None:
    raw = load_family(REPO_ROOT / "families" / "reed-v-norman.json")
    linked = {
        "jj-reed": {"jc-reed", "rachel-norman-reed"},
        "rachel-norman-reed": {p["id"] for p in raw["people"]} - {"rachel-norman-reed"},
    }
    with closing(build_graph(raw, load_rules(), False)) as graph:
        deaths = settle_in_order(graph, raw)
        assert [person for person, _ in deaths] == list(linked)
        for person, result in deaths:
            assert isinstance(result, Settlement)
            left = graph.left_out(person)
            takers = {s.heir for s in result.shares}
            assert all(p.reason != "unexplained" for p in left), left
            assert sorted(p.person for p in left) == sorted(linked[person] - takers)
            assert takers <= linked[person]
        assert graph.left_out("jj-reed") == []


def test_survivorship_applies_on_an_open_line_even_if_another_line_has_a_living_heir() -> None:
    with closing(Graph.new()) as graph:
        graph.add_person("x", "decedent", died=DIED)
        graph.add_person("living", "living child", alive_on=LATER)
        graph.add_person("older", "other child", died=(date(2000, 1, 1), date(2000, 1, 1)))
        graph.add_person("grandchild", "grandchild", died=DIED)
        graph.add_person("great", "great grandchild", alive_on=LATER)
        for parent in ("living", "older"):
            graph.add_child(parent, "x")
            graph.add_child("grandchild", parent)
        graph.add_child("great", "grandchild")
        graph.add_simultaneous_death("x", "grandchild")
        result = graph.settle("x")
        assert isinstance(result, Settlement)
        assert {s.heir for s in result.shares} == {"living", "great"}
        left = {p.person: p for p in graph.left_out("x")}
        assert left["grandchild"].reason == "treated_as_died_before"


def test_a_parent_is_unexplained_if_no_spouse_or_descendant_took_the_estate() -> None:
    with closing(Graph.new()) as graph:
        graph.add_person("x", "decedent", died=DIED)
        graph.add_person("parent", "parent", alive_on=LATER)
        graph.add_person("other", "other person", alive_on=LATER)
        graph.add_child("x", "parent")
        # Plant a settlement outside the four explanations. Its share edge is the only evidence.
        graph.query(
            query("write_shares"),
            x="x",
            rule="ga-ocga-53-2-1",
            shares=[{"heir": "other", "num": 1, "den": 1, "quote": "test"}],
        )
        (row,) = graph.left_out("x")
        assert (row.person, row.reason, row.detail) == ("parent", "unexplained", "")


def test_no_settled_death_in_the_family_files_has_an_unexplained_gap() -> None:
    book = load_rules()
    checked = 0
    for path in family_paths():
        raw = load_family(path)
        with closing(build_graph(raw, book, development=True)) as graph:
            for person, result in settle_in_order(graph, raw):
                if isinstance(result, Settlement):
                    checked += 1
                    gaps = [p for p in graph.left_out(person) if p.reason == "unexplained"]
                    assert not gaps, (path.stem, person, gaps)
    assert checked > 0


def test_a_spouse_treated_as_dying_first_is_worded_against_this_death() -> None:
    """In each spouse's estate the other is treated as dying before this death, not before
    every other death in the family."""
    why = cli.LEFT_OUT_WORDING["treated_as_died_before"].format("O.C.G.A. 53-10-2")
    assert why == "treated as dying before this death under O.C.G.A. 53-10-2"
