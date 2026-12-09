"""Each question runs against real Relate facts and leaves those facts intact."""

from __future__ import annotations

import ast
import inspect
import json
from dataclasses import asdict, replace
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest

from everyheir import cli
from everyheir.cypher import query
from everyheir.engine import Graph, Holdings, Refusal, Settlement
from everyheir.families import date_range
from everyheir.rules import REPO_ROOT, load_rules

OLD = "ga-1969-widow-takes"
MODERN = "ga-ocga-53-2-1"
DAY = date(2015, 2, 3)
# The first day no rule era covers, so a death then is refused whatever eras are added.
NEWEST_END = max(load_rules().eras, key=lambda era: era.start).end


def snapshot(g: Graph) -> bytes:
    rows = g.query(query("store_nodes")) + g.query(query("store_relationships"))
    return "\n".join(sorted(json.dumps(r, sort_keys=True, default=str) for r in rows)).encode()


def amounts(shares: Any) -> dict[str, Fraction]:
    return {s.heir: Fraction(s.num, s.den) for s in shares}


def pair() -> Graph:
    g = Graph.new()
    # The last day of the era. Changing the order must not change either estate's era.
    day = date(1982, 10, 31)
    for p in ("parent", "child"):
        g.add_person(p, p, died=(day, day), alive_on=day)
    for p in ("sibling", "grandchild"):
        g.add_person(p, p, alive_on=DAY)
    g.add_child("child", "parent")
    g.add_child("sibling", "parent")
    g.add_child("grandchild", "child")
    g.add_simultaneous_death("parent", "child")
    return g


def owners() -> Graph:
    g = Graph.new()
    g.add_person("original", "original holder", died=(date(2010, 1, 1), date(2010, 1, 1)))
    g.add_person("owner", "owner", alive_on=date(2013, 1, 1))
    g.add_person("sibling", "sibling", alive_on=date(2021, 1, 1))
    g.add_person("child", "child", alive_on=date(2021, 1, 1))
    g.add_child("owner", "original")
    g.add_child("sibling", "original")
    g.add_child("child", "owner")
    g.add_holding("original", "land", "land", 1, 1)
    assert isinstance(g.settle("original"), Settlement)
    return g


def counted(g: Graph) -> tuple[int, int]:
    return g.db.node_count(), g.db.relationship_count()


def test_both_orders_run_in_one_transaction_and_restore_all_facts() -> None:
    g = pair()
    real = g.settle("parent")
    assert isinstance(real, Refusal)
    assert [r.code for r in real.reasons] == ["simultaneous_death_rule_unread"]
    before, counts = snapshot(g), counted(g)
    db = Mock(wraps=g.db)
    g.db = db
    answer = g.what_if(both_orders="parent")
    assert answer.hypothetical and answer.before == answer.after == counts
    assert answer.during[0] == counts[0] and answer.during[1] > counts[1]
    first, second = answer.scenarios
    assert [s.order for s in (first, second)] == [
        ("parent", "child"),
        ("child", "parent"),
    ]
    for scenario in answer.scenarios:
        assert scenario.refusal is None
        assert tuple(s.value.decedent for s in scenario.settlements) == scenario.order
        assert all(s.hypothetical and not isinstance(s, Settlement) for s in scenario.settlements)
        assert all(s.value.era_id == OLD for s in scenario.settlements)
    assert amounts(first.settlements[0].value.shares) == {
        "child": Fraction(1, 2),
        "sibling": Fraction(1, 2),
    }
    assert amounts(second.settlements[1].value.shares) == {
        "grandchild": Fraction(1, 2),
        "sibling": Fraction(1, 2),
    }
    assert amounts(first.settlements[1].value.shares) == {"grandchild": Fraction(1)}
    assert amounts(second.settlements[0].value.shares) == {"grandchild": Fraction(1)}
    db.begin_transaction.assert_called_once_with()
    db.rollback_transaction.assert_called_once_with()
    db.commit_transaction.assert_not_called()
    assert snapshot(g) == before


@pytest.mark.parametrize("settled_child", [False, True])
def test_both_orders_gives_the_same_scenarios_for_either_member(settled_child: bool) -> None:
    g = pair()
    if settled_child:
        assert isinstance(g.settle("child"), Settlement)
    before = snapshot(g)
    expected = g.what_if(both_orders="parent").scenarios
    assert len(expected) == 2
    assert g.what_if(both_orders="child").scenarios == expected
    assert snapshot(g) == before


def test_both_orders_for_a_child_whose_own_estate_refuses_still_replays_the_parent() -> None:
    """The child has no spouse or children, so its own estate refuses for its own reason. The
    parent's estate still needs the order, and naming either of them gives its two orders."""
    g = Graph.new()
    day = date(1982, 10, 31)
    for p in ("parent", "child"):
        g.add_person(p, p, died=(day, day), alive_on=day)
    g.add_person("sibling", "sibling", alive_on=DAY)
    g.add_child("child", "parent")
    g.add_child("sibling", "parent")
    g.add_simultaneous_death("parent", "child")
    before = snapshot(g)
    expected = g.what_if(both_orders="parent").scenarios
    assert [s.order for s in expected] == [("parent", "child"), ("child", "parent")]
    assert g.what_if(both_orders="child").scenarios == expected
    assert snapshot(g) == before


def test_both_orders_refuses_a_person_in_two_pairs_with_no_known_order() -> None:
    """The middle generation died with both its parent and its child. No one pair answers for
    it, so both estates that need an order are refused. Each end of the chain is in one pair."""
    g = Graph.new()
    day = date(1975, 5, 1)
    g.add_person("parent", "parent", died=(date(1975, 4, 29), date(1975, 5, 3)))
    g.add_person("middle", "middle", died=(day, day))
    g.add_person("child", "child", died=(day, day))
    g.add_person("sibling", "sibling", alive_on=DAY)
    g.add_person("grandchild", "grandchild", alive_on=DAY)
    g.add_child("middle", "parent")
    g.add_child("sibling", "parent")
    g.add_child("child", "middle")
    g.add_child("grandchild", "child")
    g.add_simultaneous_death("parent", "middle")
    g.add_simultaneous_death("middle", "child")
    before = snapshot(g)
    middle = g.what_if(both_orders="middle").scenarios
    assert all(s.refusal for s in middle)
    assert {s.refusal.decedent for s in middle if s.refusal} == {"parent", "middle"}
    for s in middle:
        assert s.refusal and [r.code for r in s.refusal.reasons] == [
            "simultaneous_death_rule_unread"
        ]
    assert [s.order for s in g.what_if(both_orders="parent").scenarios] == [
        ("parent", "middle"),
        ("middle", "parent"),
    ]
    assert [s.order for s in g.what_if(both_orders="child").scenarios] == [
        ("middle", "child"),
        ("child", "middle"),
    ]
    assert snapshot(g) == before


def test_both_orders_shows_each_parent_who_died_with_the_child() -> None:
    """Both parents and their child died together, with no known order. Each parent's estate
    needs it, so naming the child refuses both estates and drops neither."""
    g = Graph.new()
    day = date(1982, 10, 31)
    g.add_person("father", "father", died=(day, day), sex="M")
    g.add_person("mother", "mother", died=(day, day), sex="F")
    g.add_person("child", "child", died=(day, day))
    g.add_person("sibling", "sibling", alive_on=DAY)
    g.add_marriage("father", "mother")
    for parent in ("father", "mother"):
        g.add_child("child", parent)
        g.add_child("sibling", parent)
    g.add_simultaneous_death("father", "mother")
    g.add_simultaneous_death("father", "child")
    g.add_simultaneous_death("mother", "child")
    before = snapshot(g)
    scenarios = g.what_if(both_orders="child").scenarios
    assert {s.refusal.decedent for s in scenarios if s.refusal} == {"father", "mother"}
    assert all(s.refusal for s in scenarios)
    assert snapshot(g) == before


def test_dies_tomorrow_with_an_empty_rule_book_refuses_no_era() -> None:
    from everyheir.rules import RuleBook

    book = load_rules()
    g = Graph.new(book=RuleBook(eras=(), sha256=book.sha256, survivorship=book.survivorship))
    g.add_person("owner", "owner", alive_on=date(2013, 1, 1))
    g.add_holding("owner", "land", "land", 1, 1)
    (scenario,) = g.what_if(dies_tomorrow="owner", tract="land", on=DAY).scenarios
    assert scenario.refusal and [r.code for r in scenario.refusal.reasons] == ["no_era"]


@pytest.mark.parametrize(
    ("span", "order"),
    [
        ({"before": "1976"}, ("parent", "child")),
        ({"after": "1974"}, ("child", "parent")),
    ],
)
def test_both_orders_refuses_an_open_ended_date(
    span: dict[str, str], order: tuple[str, str]
) -> None:
    g = Graph.new()
    day = date(1975, 5, 1)
    g.add_person("parent", "parent", died=(day, day))
    g.add_person("child", "child", died=date_range(span))
    g.add_person("grandchild", "grandchild", alive_on=DAY)
    g.add_child("child", "parent")
    g.add_child("grandchild", "child")
    g.add_simultaneous_death("parent", "child")
    real = g.settle("parent")
    assert isinstance(real, Refusal)
    assert [r.code for r in real.reasons] == ["simultaneous_death_rule_unread"]
    before = snapshot(g)
    scenarios = g.what_if(both_orders="parent").scenarios
    assert {s.order for s in scenarios} == {order, order[::-1]}
    refusal = next(s.refusal for s in scenarios if s.order == order)
    assert refusal and refusal.decedent == "child"
    (reason,) = refusal.reasons
    assert reason.code == "bad_value" and "open-ended" in reason.message
    assert snapshot(g) == before


def test_an_inherited_share_passes_on_the_given_day_only_in_the_answer() -> None:
    g = owners()
    before, counts = snapshot(g), counted(g)
    answer = g.what_if(dies_tomorrow="owner", tract="land", on=DAY)
    (scenario,) = answer.scenarios
    assert answer.hypothetical and scenario.refusal is None
    assert answer.before == answer.after == counts
    assert answer.during == (counts[0], counts[1] + 2)
    assert scenario.holdings is not None and scenario.holdings.hypothetical
    record = asdict(answer)
    assert record["hypothetical"] and record["scenarios"][0]["holdings"]["hypothetical"]
    assert not isinstance(scenario.holdings, Holdings)
    held = scenario.holdings.value
    assert (held.tract, held.as_of) == ("land", DAY)
    assert {h.owner: Fraction(h.num, h.den) for h in held.owners} == {
        "sibling": Fraction(1, 2),
        "child": Fraction(1, 2),
    }
    assert scenario.settlements[0].value.era_id == MODERN
    assert snapshot(g) == before


@pytest.mark.parametrize(
    ("who", "day", "code"),
    [
        ("owner", NEWEST_END, "no_era"),
        ("child", DAY, "bad_value"),
        ("original", DAY, "bad_value"),
    ],
)
def test_only_a_living_owner_can_pass_a_share_under_a_known_rule(
    who: str,
    day: date,
    code: str,
) -> None:
    g = owners()
    before = snapshot(g)
    answer = g.what_if(dies_tomorrow=who, tract="land", on=day)
    (scenario,) = answer.scenarios
    assert scenario.refusal and [r.code for r in scenario.refusal.reasons] == [code]
    assert scenario.holdings is None and answer.before == answer.after
    assert snapshot(g) == before


def newest_cutoff() -> tuple[str, date, str]:
    """The newest era's id, the first day it doesn't cover, and the month before that day."""
    newest = max(load_rules().eras, key=lambda e: e.start)
    assert newest.end is not None
    return newest.id, newest.end, f"{newest.end - timedelta(days=1):%B %Y}"


def test_a_death_past_the_newest_era_says_so_plainly() -> None:
    era_id, end, month = newest_cutoff()
    day = end + timedelta(days=3)
    g = owners()
    before = snapshot(g)
    (scenario,) = g.what_if(dies_tomorrow="owner", tract="land", on=day).scenarios
    assert scenario.refusal
    (reason,) = scenario.refusal.reasons
    assert reason.code == "no_era"
    assert reason.message.startswith(f"no rule era covers deaths after {month} yet")
    assert era_id in reason.message and day.isoformat() in reason.message
    assert snapshot(g) == before


def widow() -> Graph:
    g = Graph.new()
    day = date(2010, 1, 1)
    g.add_person("parent", "parent", died=(day, day))
    g.add_person("widow", "widow", sex="F", alive_on=DAY)
    g.add_marriage("parent", "widow")
    for i in range(4):
        g.add_person(str(i), "child", alive_on=DAY)
        g.add_child(str(i), "parent")
    return g


def test_forced_era_resettles_an_already_settled_death_only_in_the_answer() -> None:
    g = widow()
    real = g.settle("parent")
    assert isinstance(real, Settlement) and amounts(real.shares)["widow"] == Fraction(1, 3)
    before = snapshot(g)
    answer = g.what_if(death="parent", era=OLD)
    (scenario,) = answer.scenarios
    (s,) = scenario.settlements
    assert s.hypothetical and s.value.era_id == OLD and s.value.person_checked
    assert amounts(s.value.shares) == dict.fromkeys(["widow", "0", "1", "2", "3"], Fraction(1, 5))
    assert snapshot(g) == before and answer.before == answer.after


@pytest.mark.parametrize(
    ("verified", "checked", "dev", "code"),
    [
        (False, True, False, "unverified_era"),
        (False, True, True, "unverified_era"),
        (True, False, False, "not_person_checked"),
        (True, False, True, None),
    ],
)
def test_forced_era_uses_both_normal_verification_gates(
    verified: bool,
    checked: bool,
    dev: bool,
    code: str | None,
) -> None:
    book = load_rules()
    eras = tuple(
        replace(e, verified=verified, person_checked=checked) if e.id == OLD else e
        for e in book.eras
    )
    g = Graph.new(book=replace(book, eras=eras), development=dev)
    day = date(2010, 1, 1)
    g.add_person("parent", "parent", died=(day, day))
    g.add_person("child", "child", alive_on=DAY)
    g.add_child("child", "parent")
    before = snapshot(g)
    answer = g.what_if(death="parent", era=OLD)
    (scenario,) = answer.scenarios
    if code:
        assert scenario.refusal and [r.code for r in scenario.refusal.reasons] == [code]
        assert not scenario.settlements
    else:
        assert not scenario.refusal and not scenario.settlements[0].value.person_checked
    assert answer.before == answer.after and snapshot(g) == before


def test_an_inner_exception_after_writing_still_rolls_back_and_checks_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    g = owners()
    before = snapshot(g)
    counts = counted(g)
    db = Mock(wraps=g.db)
    g.db = db
    settle = g._settle

    def fail(person: str) -> None:
        assert isinstance(settle(person), Settlement)
        assert db.transaction_active() and counted(g)[1] > counts[1]
        raise RuntimeError("after the shares were written")

    monkeypatch.setattr(g, "_settle", fail)
    with pytest.raises(RuntimeError, match="after the shares were written"):
        g.what_if(dies_tomorrow="owner", tract="land", on=DAY)
    assert snapshot(g) == before and not db.transaction_active()
    db.rollback_transaction.assert_called_once_with()
    called = [call[0] for call in db.method_calls]
    assert called[called.index("rollback_transaction") + 1 :][:2] == [
        "node_count",
        "relationship_count",
    ]


def test_a_rollback_that_leaks_a_share_cannot_return_an_answer() -> None:
    g = owners()
    db = Mock(wraps=g.db)
    db.rollback_transaction.side_effect = g.db.commit_transaction
    g.db = db
    with pytest.raises(RuntimeError, match="counts"):
        g.what_if(dies_tomorrow="owner", tract="land", on=DAY)


def test_only_what_if_can_choose_an_era() -> None:
    assert list(inspect.signature(Graph.settle).parameters) == ["self", "decedent"]
    assert list(inspect.signature(Graph.edit).parameters) == ["self", "change"]
    assert "era" in inspect.signature(Graph.what_if).parameters
    calls = []
    for path in (REPO_ROOT / "src").rglob("*.py"):
        for fn in ast.walk(ast.parse(path.read_text())):
            if not isinstance(fn, ast.FunctionDef):
                continue
            for call in ast.walk(fn):
                if isinstance(call, ast.Call) and getattr(call.func, "attr", "") == "_settle_using":
                    calls.append((path.name, fn.name, ast.unparse(call.args[1])))
    assert sorted(calls) == [
        ("engine.py", "_settle", "self._era_for"),
        ("engine.py", "what_if", "named_era"),
    ]


def test_cli_marks_every_line_and_prints_the_counts(capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["what-if", "--family", "reed-v-norman", "--death", "jj-reed", "--era", OLD])
    captured = capsys.readouterr()
    assert code == 0 and not captured.err
    lines = captured.out.splitlines()
    assert all(line.startswith("hypothetical: ") for line in lines)
    assert any(OLD in line for line in lines)
    assert any(
        line.startswith("hypothetical: graph before ") and "during " in line and "after " in line
        for line in lines
    )
    assert lines[-1] == "hypothetical: the store was not changed."


@pytest.mark.parametrize("options", [["--help"], ["--family", "reed-v-norman"]])
def test_cli_labels_help_and_usage_errors(
    options: list[str],
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        cli.main(["what-if", *options])
    output = capsys.readouterr()
    lines = (output.out + output.err).splitlines()
    assert lines and all(line.startswith("hypothetical: ") for line in lines)
    assert lines[-1].endswith("the store was not changed.")


def test_cli_uses_tomorrow_at_each_call(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Clock:
        current = date(2015, 2, 2)

        @classmethod
        def today(cls) -> date:
            return cls.current

    monkeypatch.setattr(cli, "date", Clock)
    family = {"deaths": [], "holdings": [{"tract": "land"}], "people": [{"id": "owner"}]}
    monkeypatch.setattr(cli, "load_family", lambda *_: family)
    monkeypatch.setattr(cli, "build_graph", lambda *_: owners())
    args = ["what-if", "--family", "reed-v-norman", "--dies-tomorrow", "owner", "--tract", "land"]
    assert cli.main(args) == 0
    assert "hypothetical: owners of land on 2015-02-03" in capsys.readouterr().out
    _, end, month = newest_cutoff()
    Clock.current = end - timedelta(days=1)
    assert cli.main(args) == 1
    out = capsys.readouterr().out
    assert "no_era" in out and end.isoformat() in out
    assert f"no_era: no rule era covers deaths after {month} yet" in out
    assert all(line.startswith("hypothetical: ") for line in out.splitlines())


def test_what_if_cli_marks_a_dead_co_owner(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    g = Graph.new()
    g.add_person("dead", "dead", died=(date(2010, 1, 1), date(2010, 1, 1)))
    g.add_person("owner", "owner", alive_on=date(2013, 1, 1))
    g.add_person("child", "child", alive_on=date(2021, 1, 1))
    g.add_child("child", "owner")
    for holder in ("dead", "owner"):
        g.add_holding(holder, "land", "land", 1, 2)
    raw = {
        "holdings": [{"tract": "land", "tract_name": "land"}],
        "deaths": [],
        "people": [{"id": p} for p in ("dead", "owner", "child")],
    }
    lines, _ = cli._owner_lines(g, raw, DAY)
    dead_row = next(line for line in lines if line.startswith("  dead"))
    qualifier = dead_row[dead_row.index("  (died by this date") :]

    monkeypatch.setattr(cli, "date", Mock(today=lambda: date(2015, 2, 2)))
    monkeypatch.setattr(cli, "load_family", lambda *_: raw)
    monkeypatch.setattr(cli, "build_graph", lambda *_: g)
    args = ["what-if", "--family", "reed-v-norman", "--dies-tomorrow", "owner", "--tract", "land"]
    assert cli.main(args) == 0
    lines = capsys.readouterr().out.splitlines()
    assert "hypothetical: dead holds 1/2" + qualifier in lines
    assert "hypothetical: child holds 1/2" in lines


def test_what_if_cli_exits_2_when_the_family_cannot_be_built(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from everyheir.engine import Refused

    def cycle(*_: object) -> Graph:
        raise Refused("cycle", "'jc-reed' would become their own ancestor")

    monkeypatch.setattr(cli, "build_graph", cycle)
    args = ["what-if", "--family", "reed-v-norman", "--both-orders", "jc-reed"]
    assert cli.main(args) == 2
    out = capsys.readouterr().out
    assert "hypothetical: cycle: 'jc-reed' would become their own ancestor" in out
    assert out and all(line.startswith("hypothetical: ") for line in out.splitlines())


def test_what_if_cli_exits_2_on_a_family_of_the_wrong_shape(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    from everyheir import families

    raw = json.loads((REPO_ROOT / "families" / "reed-v-norman.json").read_text(encoding="utf-8"))
    raw["people"] = None
    (tmp_path / "reed-v-norman.json").write_text(json.dumps(raw), encoding="utf-8")
    real = families.load_family
    monkeypatch.setattr(
        cli, "load_family", lambda path, root=REPO_ROOT: real(tmp_path / path.name, root)
    )
    args = ["what-if", "--family", "reed-v-norman", "--both-orders", "jc-reed"]
    assert cli.main(args) == 2
    out = capsys.readouterr().out
    assert "people: must be a list" in out
    assert out and all(line.startswith("hypothetical: ") for line in out.splitlines())


def test_cli_reports_counts_when_an_earlier_death_refuses(
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = [
        "what-if",
        "--family",
        "bell-v-carter",
        "--dies-tomorrow",
        "laura-e-carter",
        "--tract",
        "carter-152-acres",
    ]
    assert cli.main(args) == 1
    out = capsys.readouterr().out
    assert "survivorship_unclear" in out and "hypothetical: graph before " in out


def test_owner_validation_preserves_the_registered_settlement_codes() -> None:
    from everyheir.modeltest.facts import refusal_codes

    codes = refusal_codes(load_rules())
    folder = REPO_ROOT / "eval" / "prompts"
    texts = list(folder.glob("*.A.txt"))
    assert texts
    for path in texts:
        assert path.read_text().endswith("".join(f"- {code}: {reason}\n" for code, reason in codes))
        schema = json.loads(path.with_suffix(".schema.json").read_text())
        props = schema["properties"]["answers"]["items"]["properties"]
        assert props["refusal_code"]["anyOf"][0]["enum"] == [c for c, _ in codes]


def test_an_unrelated_unclear_heir_does_not_override_a_known_death_order_rule() -> None:
    g = Graph.new()
    for person in ("parent", "sibling"):
        g.add_person(person, person, died=(DAY, DAY))
    g.add_child("sibling", "parent")
    g.add_simultaneous_death("parent", "sibling")
    g.add_person("unclear", "child with no dates")
    g.add_child("unclear", "parent")
    before = snapshot(g)
    (scenario,) = g.what_if(both_orders="parent").scenarios
    assert scenario.refusal and scenario.refusal.reasons[0].code == "survivorship_unclear"
    assert snapshot(g) == before


def test_cli_shows_both_orders(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "build_graph", lambda *_: pair())
    code = cli.main(["what-if", "--family", "reed-v-norman", "--both-orders", "parent"])
    lines = capsys.readouterr().out.splitlines()
    assert code == 0 and all(line.startswith("hypothetical: ") for line in lines)
    assert "hypothetical: parent died before child" in lines
    assert "hypothetical: child died before parent" in lines
    assert lines[-1] == "hypothetical: the store was not changed."


def test_cli_uses_plain_sentences_for_an_existing_refusal(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = cli.main(
        ["what-if", "--family", "jones-v-alexander", "--death", "nunnally-daughter", "--era", OLD]
    )
    lines = capsys.readouterr().out.splitlines()
    assert code == 1 and any("spouse_not_covered" in line for line in lines)
    assert all(";" not in line and "\u2014" not in line for line in lines)


@pytest.mark.parametrize(
    "options",
    [
        ["--death", "nobody-here", "--era", "ga-1969-widow-takes"],
        ["--both-orders", "nobody-here"],
    ],
)
def test_an_unknown_person_gets_the_unknown_person_refusal_on_every_question(
    options: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """--dies-tomorrow already refuses someone who isn't entered with unknown_person. --death
    and --both-orders printed only the bare id from a KeyError."""
    code = cli.main(["what-if", "--family", "reed-v-norman", *options])
    out = capsys.readouterr().out
    assert code == 1, out
    assert "hypothetical: nobody-here: unknown_person: nobody-here has not been entered" in out
    assert "hypothetical: 'nobody-here'" not in out


def test_dies_tomorrow_names_a_person_the_family_does_not_have(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The earlier deaths are replayed first, so an unknown person was reported as an earlier
    death's refusal. It's named before any replay, as the other what-if questions do."""
    code = cli.main(
        [
            "what-if",
            "--family",
            "bell-v-carter",
            "--dies-tomorrow",
            "nobody",
            "--tract",
            "carter-152-acres",
        ]
    )
    lines = capsys.readouterr().out.splitlines()
    assert code == 1
    assert lines == [
        "hypothetical: nobody: unknown_person: nobody has not been entered",
        "hypothetical: the store was not changed.",
    ]


def test_what_if_refuses_land_outside_georgia(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    family = {
        "deaths": [],
        "holdings": [{"tract": "land", "state": "FL"}],
        "people": [{"id": "owner"}],
    }
    monkeypatch.setattr(cli, "load_family", lambda *_: family)
    args = ["what-if", "--family", "reed-v-norman", "--dies-tomorrow", "owner", "--tract", "land"]
    assert cli.main(args) == 2
    assert "hypothetical: what-if covers Georgia land only" in capsys.readouterr().out
