"""Possible worlds replay the same engine on separate copies of the family graph."""

import hashlib
import random
import re
from contextlib import closing
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from everyheir import cli, export, vectors, worlds
from everyheir.cypher import query
from everyheir.engine import Refusal, Settlement
from everyheir.families import build_graph
from everyheir.rules import REPO_ROOT, load_rules

TRACT = "test-tract"


def _test_family() -> dict[str, Any]:
    return {
        "id": "test-family",
        "opinion": {"cite": "Test input: overlapping death dates"},
        "people": [
            {"id": "parent", "name": "Parent", "died": "2000-01"},
            {"id": "child", "name": "Child", "died": "2000-01-15"},
            *(
                {"id": person, "name": person.title(), "alive_on": "2000-02-01"}
                for person in ("sibling", "grandchild", "spouse")
            ),
        ],
        "children": [
            {"child": "child", "parent": "parent"},
            {"child": "sibling", "parent": "parent"},
            {"child": "grandchild", "parent": "child"},
        ],
        "marriages": [{"a": "child", "b": "spouse"}],
        "holdings": [
            {"person": "parent", "tract": TRACT, "tract_name": "Test land", "share": [1, 1]}
        ],
        "deaths": ["parent", "child"],
    }


def use_test_input(raw: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # The court loader requires evidence from a published opinion. Use the same injection
    # as the holdings tests, then run the real graph builder, replay and CLI rendering.
    family = tmp_path / "test-family.json"
    family.touch()
    monkeypatch.setattr(cli, "family_paths", lambda _: [family])
    monkeypatch.setattr(cli, "load_family", lambda *_: raw)


def world_rows(output: str) -> dict[str, Fraction]:
    return {
        owner: Fraction(share)
        for owner, share in re.findall(r"^    (\S+) (\d+/\d+) ", output, re.MULTILINE)
    }


@pytest.mark.parametrize("span", ["2000-01", "2000-01-15"])
def test_both_orders_match_the_engine(
    span: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    raw = _test_family()
    raw["people"][0]["died"] = span
    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family", "--tract", TRACT]) == 0
    out = capsys.readouterr().out
    blocks = out.split("\nSummary\n")[0].split("\nWorld ")[1:]
    assert len(blocks) == 2
    for block, order in zip(blocks, (["parent", "child"], ["child", "parent"]), strict=True):
        assert f"Order: {', '.join(order)}" in block
        forced = _test_family()
        forced["deaths"] = order
        people = {p["id"]: p for p in forced["people"]}
        for person, day in zip(order, ("2000-01-14", "2000-01-16"), strict=True):
            people[person]["died"] = day
        with closing(build_graph(forced, load_rules())) as graph:
            settlements = export.settle_in_order(graph, forced)
            holdings = graph.holdings(TRACT, date(2000, 1, 31))
        expected = {h.owner: Fraction(h.num, h.den) for h in holdings.owners}
        assert world_rows(block) == expected
        assert sum(expected.values()) == 1
        for _, result in settlements:
            assert isinstance(result, Settlement)
            for share in result.shares:
                assert share.source_url in block
    assert "Same in every world" in out and "sibling 1/2" in out
    assert "Differs across worlds" in out and "spouse 1/4, absent" in out
    assert not any(char in out for char in "\u2013\u2014\u2018\u2019\u201c\u201d")


def test_one_world_matches_real_holdings(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["holdings", "--family", "reed-v-norman", "--asof", "1920-12-31"]) == 0
    holdings = capsys.readouterr().out
    assert cli.main(["worlds", "--family", "reed-v-norman"]) == 0
    out = capsys.readouterr().out
    assert "1 world." in out
    expected = dict(re.findall(r"^  (\S+) +(\d+/\d+) ", holdings, re.MULTILINE))
    assert expected and world_rows(out) == {p: Fraction(share) for p, share in expected.items()}
    assert "children-first-degree" in out and "Reed v. Norman" in out


def test_cap_refuses_before_replay(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = _test_family()
    for i in range(5):
        person = f"other-{i}"
        raw["people"].append({"id": person, "name": person, "died": "2000-01-15"})
        raw["deaths"].append(person)
    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family"]) == 1
    cap = capsys.readouterr()
    assert "too_many_worlds" in cap.err
    assert "World 1" not in cap.out


def test_simultaneous_death_rule_is_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = _test_family()
    raw["simultaneous_deaths"] = [{"people": ["parent", "child"]}]
    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family"]) == 0
    out = capsys.readouterr().out
    assert "1 world." in out and "O.C.G.A. 53-10-2" in out
    assert world_rows(out) == {"grandchild": Fraction(1, 2), "sibling": Fraction(1, 2)}


def test_command_does_not_change_committed_store(capsys: pytest.CaptureFixture[str]) -> None:
    store = REPO_ROOT / "data" / "every-heir.rl"
    before = hashlib.sha256(store.read_bytes()).digest()
    assert cli.main(["worlds", "--family", "reed-v-norman", "--tract", "reed-premises"]) == 0
    assert hashlib.sha256(store.read_bytes()).digest() == before


def test_worlds_keep_known_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = _test_family()
    raw["people"].append({"id": "other", "name": "Other", "died": "2000-01-20"})
    raw["deaths"].append("other")
    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family"]) == 0
    out = capsys.readouterr().out
    orders = re.findall(r"^  Order: (.+)$", out, re.MULTILINE)
    assert orders == ["parent, child, other", "child, parent, other", "child, other, parent"]


def test_a_refused_world_does_not_hide_a_settled_world(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Parent's only kin is the child, who is married. If the parent dies first, the land goes
    # to the child and then to the spouse. If the child dies first, the parent has no heir in
    # the record and that world refuses. (A sibling would now inherit by degree, so the family
    # has none.)
    raw = _test_family()
    raw["children"] = [{"child": "child", "parent": "parent"}]
    raw["people"] = [p for p in raw["people"] if p["id"] in ("parent", "child", "spouse")]
    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family"]) == 1
    out = capsys.readouterr().out
    assert "World 1 of 2" in out and "parent: no_heirs_in_scope" in out
    assert world_rows(out) == {"spouse": Fraction(1)}
    assert "Summary unavailable" in out


def test_worlds_continue_after_a_share_exceeds_64_bits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = _test_family()
    raw["holdings"][0]["share"] = [1, 2**61]
    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family"]) == 1
    out = capsys.readouterr().out
    assert "share_arithmetic_out_of_range" in out
    assert world_rows(out) == {"grandchild": Fraction(1, 2**62), "sibling": Fraction(1, 2**62)}
    assert "Summary unavailable" in out


def test_ambiguous_death_from_the_repo_vectors_is_replayed_if_it_gets_a_share(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # vectors/random.json, vector-121. The ordinary replay refuses a's death and
    # c3 is absent from its list of estates. c3 has a death date and a child.
    book = load_rules()
    raw = vectors.family(random.Random(f"{vectors.SEED}:121"), book)
    raw["opinion"] = {"cite": "Test input: vector-121"}
    with closing(build_graph(raw, book)) as graph:
        [(person, result)] = export.settle_in_order(graph, raw)
    assert person == "a" and isinstance(result, Refusal) and result.has_code("survivorship_unclear")

    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family"]) == 0
    out = capsys.readouterr().out
    blocks = out.split("\nSummary\n")[0].split("\nWorld ")[1:]
    assert len(blocks) == 2
    for block, order, day in zip(
        blocks, (["a", "c3"], ["c3", "a"]), ("2011-06-29", "2011-06-27"), strict=True
    ):
        assert f"Order: {', '.join(order)}" in block
        forced = vectors.family(random.Random(f"{vectors.SEED}:121"), book)
        forced["deaths"] = order
        c3 = next(p for p in forced["people"] if p["id"] == "c3")
        c3["died"] = day
        with closing(build_graph(forced, book)) as graph:
            results = export.settle_in_order(graph, forced)
            assert all(isinstance(r, Settlement) for _, r in results)
            expected = graph.holdings("land", date(2011, 12, 31)).owners
        shares = world_rows(block)
        assert shares == {h.owner: Fraction(h.num, h.den) for h in expected}
        assert sum(shares.values()) == 1


def _posthumous_family() -> dict[str, Any]:
    """Parent dies in January 2000. The child is born on February 10, after that whole month, and
    the child's own death is recorded only as some day in 2000."""
    raw = _test_family()
    people = {p["id"]: p for p in raw["people"]}
    people["child"]["born"] = "2000-02-10"
    people["child"]["died"] = "2000"
    return raw


def test_an_order_that_needs_a_death_before_a_birth_is_not_a_world(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The child's death range (all of 2000) overlaps the parent's (January), but the child was
    born on February 10, so the child can't have died first. Birth bounds a death range."""
    use_test_input(_posthumous_family(), monkeypatch, tmp_path)
    cli.main(["worlds", "--family", "test-family"])
    out = capsys.readouterr().out
    assert "1 world." in out
    assert re.findall(r"^  Order: (.+)$", out, re.MULTILINE) == ["parent, child"]


def test_an_order_no_real_dates_can_meet_is_dropped() -> None:
    spans = {"a": (date(2000, 5, 1), date(2000, 6, 1)), "b": (date(2000, 1, 1), date(2000, 4, 1))}
    assert not worlds.feasible(("a", "b"), spans)
    assert worlds.feasible(("b", "a"), spans)
    # Either order can occur on a shared day.
    same = {"a": (date(2000, 1, 1), date(2000, 1, 1)), "b": (date(2000, 1, 1), date(2000, 1, 1))}
    assert worlds.feasible(("a", "b"), same) and worlds.feasible(("b", "a"), same)


def test_a_world_refuses_when_its_assumed_date_could_decide_an_after_birth_check() -> None:
    """A child born on or after the parent's earliest death, assumed to outlive the parent, is
    tested on how long they lived after birth, from their own dates. A world that set those
    dates to one assumed day would decide that test, so it refuses and leaves the dates as
    recorded. (The other direction, the child dying first, makes the child predeceased and
    never reaches the check; `_orders` doesn't even list it for this family.)"""
    raw = _posthumous_family()
    with closing(build_graph(raw, load_rules())) as graph:
        before = graph.query(query("person_dates"), id="child")
        result = worlds._settle_in_world(graph, "parent", [("child", False)])
        assert isinstance(result, Refusal)
        assert [r.code for r in result.reasons] == ["posthumous_child"]
        assert graph.query(query("person_dates"), id="child") == before
        assert not graph.query(query("deaths"))[0]["settled"]


def test_only_the_after_birth_check_reads_a_relatives_own_dates() -> None:
    """worlds sets an assumed death to one day while it settles the other death. That is safe
    only while the engine reads a relative's own death and sighting dates nowhere but the
    after-birth check, which worlds refuses for. A new reader must be looked at here."""
    engine = (REPO_ROOT / "src" / "everyheir" / "engine.py").read_text(encoding="utf-8")
    reads = [m.start() for m in re.finditer(r'query\("person_dates"\), id=kin\.id', engine)]
    assert len(reads) == 1
    start = engine.index("    def _after_born(")
    end = engine.index("\n    def ", start + 10)
    assert start < reads[0] < end


def test_assumed_dates_come_back_when_settling_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    with closing(build_graph(_test_family(), load_rules())) as graph:
        before = graph.query(query("person_dates"), id="child")

        def boom(_: str) -> Any:
            raise RuntimeError("engine stopped mid-settle")

        monkeypatch.setattr(graph, "_settle", boom)
        with pytest.raises(RuntimeError, match="mid-settle"):
            worlds._settle_in_world(graph, "parent", [("child", False)])
        assert graph.query(query("person_dates"), id="child") == before


def test_an_owner_who_died_unsettled_is_shown_as_such(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The child's 2001 death isn't in the file's replay list, so the child's half stays with
    the child, marked as an estate not settled here, in the world and in the summary."""
    raw = _test_family()
    people = {p["id"]: p for p in raw["people"]}
    people["parent"]["died"] = "2000-01-01"
    people["child"]["died"] = "2001-06-01"
    raw["deaths"] = ["parent"]
    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family"]) == 0
    out = capsys.readouterr().out
    assert "1 world." in out
    assert "    child 1/2 Child (estate not settled in this family file)" in out
    assert world_rows(out) == {"child": Fraction(1, 2), "sibling": Fraction(1, 2)}
    summary = out.split("\nSummary\n", 1)[1]
    # The summary keeps the warning: an estate not settled here isn't current ownership.
    assert "    child 1/2 (estate not settled in this family file)" in summary
    assert "    sibling 1/2\n" in summary


def _family(people: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    """A small test family on one tract, held whole by the first person."""
    raw: dict[str, Any] = {
        "id": "test-family",
        "opinion": {"cite": "Test input"},
        "people": people,
        "children": [],
        "marriages": [],
        "holdings": [
            {"person": people[0]["id"], "tract": TRACT, "tract_name": "Test land", "share": [1, 1]}
        ],
        "deaths": [p["id"] for p in people if "died" in p],
    }
    raw.update(extra)
    return raw


def world_blocks(out: str) -> dict[str, str]:
    """Each world's printed block, by its order line."""
    blocks = out.split("\nSummary")[0].split("\nWorld ")[1:]
    return {re.search(r"Order: (.+)", b).group(1): b for b in blocks}  # type: ignore[union-attr]


def test_a_spouse_born_after_the_death_in_that_world_does_not_inherit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """X dies sometime in 2000 to 2020, Z on June 1, 2000. In the world where X dies before Z,
    X died by June 1, 2000, so the spouse born in 2001 can't have been married at the death.
    The ordinary engine refuses that as spouse_born_after, and so must the world."""
    raw = _family(
        [
            {"id": "x", "name": "X", "died": ["2000", "2020"]},
            {"id": "s", "name": "S", "born": "2001-01-01", "died": "2020-12-31"},
            {"id": "z", "name": "Z", "died": "2000-06-01"},
            {"id": "cx", "name": "CX", "alive_on": "2021-01-01"},
            {"id": "cs", "name": "CS", "alive_on": "2021-01-01"},
        ],
        children=[{"child": "cx", "parent": "x"}, {"child": "cs", "parent": "s"}],
        marriages=[{"a": "x", "b": "s"}],
    )
    use_test_input(raw, monkeypatch, tmp_path)
    cli.main(["worlds", "--family", "test-family"])
    blocks = world_blocks(capsys.readouterr().out)
    block = blocks["x, z, s"]
    assert "spouse_born_after" in block
    assert not re.search(r"^    cs ", block, re.MULTILINE)


def test_the_report_date_is_after_every_recorded_date(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The holder was born in 2010, and the only death is in 2000. Shares on the latest death
    would show a holder before their birth, so the date is the latest day the record names."""
    raw = _family(
        [
            {"id": "x", "name": "X", "born": "2010-01-01"},
            {"id": "z", "name": "Z", "died": "2000-01-01"},
        ]
    )
    use_test_input(raw, monkeypatch, tmp_path)
    cli.main(["worlds", "--family", "test-family"])
    out = capsys.readouterr().out
    assert "Shares on 2010-01-01." in out


def test_dates_no_order_can_meet_refuse_instead_of_an_empty_success(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = _family([{"id": "x", "name": "X", "born": "2001-01-01", "died": "2000-01-01"}])
    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family"]) != 0
    cap = capsys.readouterr()
    assert "bad_date_range" in cap.out + cap.err
    assert "Summary\n" not in cap.out


def test_a_child_who_died_first_needs_no_after_birth_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """C was born January 5 and died January 15. In the world where C dies before X, C is
    predeceased and the after-birth check never runs, so K takes it all."""
    raw = _family(
        [
            {"id": "x", "name": "X", "died": "2000-01"},
            {"id": "c", "name": "C", "born": "2000-01-05", "died": "2000-01-15"},
            {"id": "k", "name": "K", "alive_on": "2001-01-01"},
        ],
        children=[{"child": "c", "parent": "x"}, {"child": "k", "parent": "x"}],
    )
    use_test_input(raw, monkeypatch, tmp_path)
    cli.main(["worlds", "--family", "test-family"])
    block = world_blocks(capsys.readouterr().out)["c, x"]
    assert world_rows(block) == {"k": Fraction(1)}


def test_a_recorded_simultaneous_death_with_no_rule_refuses_as_the_engine_does(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Before 1998 no simultaneous-death rule is read, so the ordinary engine refuses a recorded
    pair as simultaneous_death_rule_unread. Trying both orders would hide that."""
    raw = _family(
        [
            {"id": "x", "name": "X", "died": "1997-01"},
            {"id": "c", "name": "C", "died": "1997-01-15"},
            {"id": "k", "name": "K", "alive_on": "1998-01-01"},
            {"id": "h", "name": "H", "alive_on": "1998-01-01"},
        ],
        children=[
            {"child": "c", "parent": "x"},
            {"child": "k", "parent": "x"},
            {"child": "h", "parent": "c"},
        ],
        simultaneous_deaths=[{"people": ["x", "c"]}],
    )
    use_test_input(raw, monkeypatch, tmp_path)
    assert cli.main(["worlds", "--family", "test-family"]) != 0
    cap = capsys.readouterr()
    assert "simultaneous_death_rule_unread" in cap.out + cap.err
    assert "World 1" not in cap.out
