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

from everyheir import cli, export, vectors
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
