"""The with/without-graph model test, checked with no key and no network.

Every test here runs offline. A keyed run is never made from the test suite."""

from __future__ import annotations

import contextlib
import json
import re
import subprocess
from collections.abc import Callable
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from everyheir import court_check as cc
from everyheir import refusals, sealed
from everyheir.families import date_range, expected_figures, family_paths, load_family
from everyheir.modeltest import (
    cases,
    client,
    command,
    facts,
    records,
    runner,
    scoring,
    smoke,
    tools,
)
from everyheir.rules import REPO_ROOT, load_rules

HELD_OUT_CASES = [
    "bell-v-carter",
    "frady-v-irvin",
    "jones-v-alexander",
    "payton-v-johnson",
    "roach-v-roach",
]


def answers() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((REPO_ROOT / cc.ANSWERS).read_text(encoding="utf-8"))
    return data["families"]  # type: ignore[no-any-return]


def test_case_list_ignores_court_check_result(monkeypatch: pytest.MonkeyPatch) -> None:
    """The list is every held-out family whose deaths all fall in verified eras and that has a
    court figure: matched, mismatched and refused alike. Nothing the check computed is read."""

    def no_result(*_: Any, **__: Any) -> Any:
        raise AssertionError("the case list read a court check result")

    for name in ("run", "replay", "check_family", "check_figures"):
        monkeypatch.setattr(cc, name, no_result)
    monkeypatch.setattr(sealed, "recompute", no_result)
    listed = cases.select(REPO_ROOT)
    assert list(listed.held_out) == HELD_OUT_CASES
    assert list(listed.development) == ["reed-v-norman"]
    assert dict(listed.left_out) == {
        "brittain-bros-v-davis": "no court figure to score",
        "gigger-v-white": "no court figure to score",
        "hughes-v-heard": "no court figure to score",
    }


def test_both_matched_and_refused_families_are_in_the_list() -> None:
    verdicts = {f.id: f.verdict for f in sealed.recompute(REPO_ROOT).families}
    listed = [c.family for c in cases.case_list(REPO_ROOT).held_out]
    assert {verdicts[f] for f in listed} == {"matched", "refused"}


def test_targets_are_the_court_checks_decided_figures() -> None:
    found = answers()
    for case in cases.case_list(REPO_ROOT).held_out:
        decided = [f for f in expected_figures(found[case.family]) if f.figure_kind in cc.DECIDED]
        assert [(t.tract, t.as_of, t.owners, t.figure_kind) for t in case.targets] == [
            (f.tract, f.as_of, f.owners, f.figure_kind) for f in decided
        ]
        assert [t.court for t in case.targets] == [f.share for f in decided]
        assert [t.id for t in case.targets] == [
            f"{case.family}:{n}" for n in range(1, len(decided) + 1)
        ]


def test_truth_comes_from_the_sealed_record() -> None:
    """A figure the sealed blind run decided has the court's share as its truth. A figure it
    refused has the truth "cannot determine", with the sealed codes as the accepted ones, or
    the registered narrower set (cases.ACCEPTED_ONLY), which is always some of them."""
    record = {f.id: f for f in sealed.recompute(REPO_ROOT).families}
    shares, refusals = 0, 0
    for case in cases.case_list(REPO_ROOT).held_out:
        figures = [f for f in record[case.family].figures if f.figure_kind in cc.DECIDED]
        for target, figure in zip(case.targets, figures, strict=True):
            if figure.verdict == "refused":
                assert target.truth_share is None
                narrowed = cases.ACCEPTED_ONLY.get(target.id)
                assert target.accepted_codes == (narrowed or figure.codes)
                assert set(target.accepted_codes) <= set(figure.codes)
                refusals += 1
            else:
                assert target.truth_share == figure.expected == target.court
                assert target.accepted_codes == ()
                shares += 1
    assert (shares, refusals) == (3, 4)


def test_reed_is_a_development_block_of_court_figures() -> None:
    (reed,) = cases.case_list(REPO_ROOT).development
    raw = json.loads((REPO_ROOT / "families" / "reed-v-norman.json").read_text())
    decided = [f for f in expected_figures(raw["expected"]) if f.figure_kind in cc.DECIDED]
    assert len(reed.targets) == len(decided) == 9
    assert all(t.truth_share == t.court for t in reed.targets)
    assert {t.label for t in reed.targets} == {
        cc.KIND_LABELS["court"],
        cc.KIND_LABELS["claim_upheld"],
    }
    jc = next(t for t in reed.targets if t.owners == ("jc-reed",))
    assert jc.truth_share == Fraction(5, 8)


# eval/ is registered, so eval/scoring.json is the case list as it stood when the run was
# registered. The 1982 and 1985 eras were read later. They verify gigger-v-white's era, so today's
# case list leaves it out for its other reason. Nothing that is scored changes.
DRIFT_SINCE_REGISTRATION = {
    "gigger-v-white": ("era not verified: ga-1982-unread", "no court figure to score"),
}


def test_the_committed_scoring_file_differs_from_todays_cases_only_as_listed() -> None:
    committed = json.loads((REPO_ROOT / cases.SCORING).read_text(encoding="utf-8"))
    fresh = cases.scoring_document(REPO_ROOT)
    assert committed["held_out_targets"] == fresh["held_out_targets"] == 7
    rest = [{k: v for k, v in doc.items() if k != "left_out"} for doc in (committed, fresh)]
    assert rest[0] == rest[1]
    old = {e["family"]: e["reason"] for e in committed["left_out"]}
    new = {e["family"]: e["reason"] for e in fresh["left_out"]}
    assert old.keys() == new.keys()
    assert {f: (old[f], new[f]) for f in old if old[f] != new[f]} == DRIFT_SINCE_REGISTRATION


def test_a_new_keyed_run_waits_for_a_new_registration_while_the_cases_drift() -> None:
    problem = f"{cases.SCORING} is not the scoring the cases give"
    assert problem in command.preflight(REPO_ROOT, load_rules())


def all_cases() -> list[cases.Case]:
    listed = cases.case_list(REPO_ROOT)
    return [*listed.held_out, *listed.development]


def test_both_arms_get_identical_facts_text() -> None:
    book = load_rules()
    for case in all_cases():
        shared = facts.shared_text(case, book)
        a, b = facts.arm_a_prompt(case, book), facts.arm_b_prompt(case, book)
        assert a.user.count(shared) == 1 and b.user.count(shared) == 1
        assert a.user.index(shared) == b.user.index(shared) == 0
        assert a.facts_sha256 == b.facts_sha256 == facts.sha256(shared)


def test_the_facts_block_holds_every_engine_input_and_no_case_name() -> None:
    book = load_rules()
    for case in all_cases():
        raw = facts.presented(case)
        family = facts.family(case)
        text = facts.shared_text(case, book)
        for person in raw["people"]:
            assert f"- {person['id']}: {person['name']}." in text
        for link in raw["children"]:
            assert f"- {link['child']} is a child of {link['parent']}." in text
        for link in raw["marriages"]:
            assert f"- {link['a']} and {link['b']} were married." in text
        for holding in raw["holdings"]:
            num, den = holding["share"]
            assert f"{holding['person']} held {num}/{den}." in text
        for n, person in enumerate(raw["deaths"], start=1):
            assert f"\n{n}. {person}\n" in text
        assert family["title"] not in text
        assert family["opinion"]["cite"] not in text
        assert case.family not in text
        for target in case.targets:
            assert target.id not in text


def figures_of(case: cases.Case) -> list[Fraction]:
    raw = load_family(REPO_ROOT / "families" / f"{case.family}.json")
    rows = answers().get(case.family) or raw.get("expected") or []
    return [f.share for f in expected_figures(rows) if f.share is not None]


def test_no_prompt_or_tool_reply_contains_a_court_figure() -> None:
    book = load_rules()
    for case in all_cases():
        found = figures_of(case)
        assert found
        for prompt in (facts.arm_a_prompt(case, book), facts.arm_b_prompt(case, book)):
            assert facts.court_figure_hits(prompt.system + prompt.user, found) == []


@pytest.mark.parametrize("planted", ["1/6", "1 / 6", "one-sixth", "one sixth", "0.167", "16.7%"])
def test_the_leak_scan_finds_a_planted_figure(planted: str) -> None:
    """The positive control: a court figure planted in a real prompt is found."""
    case = next(c for c in all_cases() if c.family == "bell-v-carter")
    prompt = facts.arm_a_prompt(case, load_rules())
    text = prompt.user.replace("\nPeople:\n", f"\nPeople:\nNote: {planted} of the land.\n", 1)
    assert facts.court_figure_hits(text, [Fraction(1, 6)]) != []


def _calls(raw: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """The arm B tool calls that enter a family file's facts, in order."""
    calls: list[tuple[str, dict[str, Any]]] = []
    for p in raw["people"]:
        born = date_range(p.get("born"))
        died = date_range(p.get("died"))
        calls.append(
            (
                "add_person",
                {
                    "id": p["id"],
                    "name": p["name"],
                    "sex": p.get("sex"),
                    "born_from": born[0].isoformat() if born else None,
                    "born_to": born[1].isoformat() if born else None,
                    "died_from": died[0].isoformat() if died else None,
                    "died_to": died[1].isoformat() if died else None,
                    "alive_on": p.get("alive_on"),
                },
            )
        )
        if p.get("spouse_election"):
            calls.append(
                ("record_election", {"decedent": p["id"], "election": p["spouse_election"]})
            )
    calls += [
        ("add_child_link", {"child": c["child"], "parent": c["parent"]}) for c in raw["children"]
    ]
    calls += [("add_marriage", {"a": m["a"], "b": m["b"]}) for m in raw["marriages"]]
    for h in raw["holdings"]:
        num, den = h["share"]
        calls.append(
            (
                "set_first_owner",
                {"person": h["person"], "tract": h["tract"], "tract_name": h["tract_name"],
                 "num": num, "den": den},
            )
        )  # fmt: skip
    calls.append(("settle_all", {"deaths": list(raw["deaths"])}))
    return calls


def enter(session: tools.Session, raw: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Enter a family file's facts through the arm B tools, the way a careful model would."""
    replies = []
    for name, arguments in _calls(raw):
        reply = session.call(name, arguments)
        assert "refused" not in reply or name == "settle_all", (name, reply)
        replies.append((name, reply))
    return replies


def test_no_case_records_a_death_order_the_tools_cannot_enter() -> None:
    """Arm B has no tool for deaths whose order cannot be known, so no case may have one."""
    for case in all_cases():
        assert not facts.family(case).get("simultaneous_deaths")


def test_tool_answers_equal_the_engines_from_the_same_facts() -> None:
    """Entered through the tools, every family gives the answer the court check computes from
    its file today: the tools compute from what was entered and look nothing up."""
    run = {f.id: f for f in cc.run(REPO_ROOT).families}
    book = load_rules()
    for case in all_cases():
        session = tools.Session(book)
        try:
            replies = enter(session, facts.family(case))
            for target in case.targets:
                replies.append(
                    ("read_holdings", session.call(
                        "read_holdings", {"tract": target.tract, "as_of": target.as_of.isoformat()}
                    ))
                )  # fmt: skip
            checks = [f for f in run[case.family].figures if f.figure_kind in cc.DECIDED]
            reads = [r for n, r in replies if n == "read_holdings"]
            for target, check, read in zip(case.targets, checks, reads, strict=True):
                share, codes = session.answer(target)
                assert (share, codes) == (check.graph, check.codes), target.id
                if codes and codes != ("owner_estate_unsettled",):
                    found_codes = dict.fromkeys(r["code"] for r in read["refused"])
                    assert list(found_codes) == list(codes), target.id
                else:
                    shown = {o["owner"]: Fraction(o["share"]) for o in read["owners"]}
                    total = sum((shown.get(o, Fraction(0)) for o in target.owners), Fraction(0))
                    assert share is None or total == share, target.id
            found = figures_of(case)
            for name, reply in replies:
                if name != "read_holdings":
                    assert facts.court_figure_hits(json.dumps(reply), found) == [], name
        finally:
            session.close()
    source = (REPO_ROOT / "src" / "everyheir" / "modeltest" / "tools.py").read_text()
    for name in ("load_answers", "ANSWERS", "sealed", "truth_share", "accepted_codes", ".court"):
        assert name not in source, name


def test_tools_refuse_with_code_reason_fix() -> None:
    session = tools.Session(load_rules())
    try:
        bad: list[tuple[str, dict[str, Any]]] = [
            ("add_child_link", {"child": "x", "parent": "y"}),
            ("add_person", {"id": "a", "name": "A", "sex": "Q", "born_from": None,
                            "born_to": None, "died_from": None, "died_to": None,
                            "alive_on": None}),
            ("add_person", {"id": "a", "name": "A", "sex": None, "born_from": "1900-02-01",
                            "born_to": "1900-01-01", "died_from": None, "died_to": None,
                            "alive_on": None}),
            ("add_person", {"id": "a", "name": "A", "sex": None, "born_from": "1900-13-01",
                            "born_to": None, "died_from": None, "died_to": None,
                            "alive_on": None}),
            ("record_election", {"decedent": "nobody", "election": "dower"}),
            ("set_first_owner", {"person": "nobody", "tract": "t", "tract_name": "T",
                                 "num": 2, "den": 1}),
            ("read_holdings", {"tract": "t", "as_of": "1920-01-01"}),
            ("settle_all", {"deaths": ["nobody"]}),
            ("no_such_tool", {}),
        ]  # fmt: skip
        known = {r["code"] for r in refusals.table()} | set(tools.TOOL_CODES)
        for name, arguments in bad:
            reply = session.call(name, arguments)
            assert set(reply) == {"refused"}, (name, reply)
            for item in reply["refused"]:
                assert set(item) == {"code", "reason", "fix"}
                assert item["code"] in known and item["reason"] and item["fix"], item
    finally:
        session.close()


def test_a_refused_call_can_be_corrected() -> None:
    """The scripted fix-it case: a child linked before the parent is entered is refused with a
    code and a fix, and the same call goes through once the parent is entered."""
    session = tools.Session(load_rules())
    try:
        person = {"sex": None, "born_from": None, "born_to": None, "died_from": None,
                  "died_to": None, "alive_on": None}  # fmt: skip
        assert session.call("add_person", {"id": "c", "name": "C", **person}) == {"ok": True}
        first = session.call("add_child_link", {"child": "c", "parent": "p"})
        assert first["refused"][0]["code"] == "unknown_person"
        assert session.call("add_person", {"id": "p", "name": "P", **person}) == {"ok": True}
        assert session.call("add_child_link", {"child": "c", "parent": "p"}) == {"ok": True}
        assert session.recovered == 1
    finally:
        session.close()


def test_the_tool_schemas_are_strict() -> None:
    names = [t["name"] for t in tools.TOOLS]
    assert names == [
        "add_person", "add_child_link", "add_marriage", "record_election",
        "set_first_owner", "settle_all", "read_holdings",
    ]  # fmt: skip
    for tool in tools.TOOLS:
        schema = tool["input_schema"]
        assert tool["strict"] is True
        assert schema["additionalProperties"] is False
        assert sorted(schema["required"]) == sorted(schema["properties"])


def enum_nodes(node: Any) -> list[dict[str, Any]]:
    """Every schema node that declares an enum, at any depth."""
    if isinstance(node, list):
        return [n for item in node for n in enum_nodes(item)]
    if not isinstance(node, dict):
        return []
    here = [node] if "enum" in node else []
    return here + [n for value in node.values() for n in enum_nodes(value)]


def test_no_schema_pairs_an_enum_with_a_type_list() -> None:
    """The API refuses `"type": ["string", "null"]` beside an enum (a 400 on every call of the
    first smoke run). A nullable enum is an anyOf of the enum and null instead."""
    book = load_rules()
    found = [*all_cases(), *smoke.cases(book)]
    schemas = [t["input_schema"] for t in tools.TOOLS]
    schemas += [scoring.arm_a_schema(case, book) for case in found]
    committed = sorted((REPO_ROOT / records.PROMPTS).glob("*.json"))
    schemas += [json.loads(path.read_text(encoding="utf-8")) for path in committed]
    nodes = [n for schema in schemas for n in enum_nodes(schema)]
    assert nodes
    for node in nodes:
        assert isinstance(node.get("type"), str), node
        assert None not in node["enum"], node
    sex = tools.TOOLS[0]["input_schema"]["properties"]["sex"]
    assert sex == {"anyOf": [{"type": "string", "enum": ["F", "M"]}, {"type": "null"}]}
    code = scoring.arm_a_schema(found[0], book)["properties"]["answers"]["items"]
    assert {"type": "null"} in code["properties"]["refusal_code"]["anyOf"]


def target(
    truth: Fraction | None, codes: tuple[str, ...] = (), court: Fraction = Fraction(1, 6)
) -> cases.Target:
    return cases.Target(
        "f:1", "f", "tract", "Tract", date(1920, 1, 1), ("a",), "court", "the court's own figure",
        court, truth, codes,
    )  # fmt: skip


def test_scoring_is_exact_fraction_equality() -> None:
    decided = target(Fraction(1, 6))
    assert scoring.score(decided, Fraction(1, 6), ()).outcome == "matched"
    assert scoring.score(decided, Fraction(2, 12), ()).right
    assert scoring.score(decided, Fraction(1667, 10000), ()).outcome == "wrong_share"
    assert (
        scoring.score(decided, None, ("survivorship_unclear",)).outcome == "refused_where_decided"
    )
    assert scoring.score(decided, None, ()).outcome == "no_answer"
    assert not any(
        scoring.score(decided, share, codes).right
        for share, codes in [(Fraction(1, 5), ()), (None, ("x",)), (None, ())]
    )


def test_a_refusal_is_right_only_with_an_accepted_code() -> None:
    open_ = target(None, ("spouse_not_covered", "election_unknown"))
    assert scoring.score(open_, None, ("election_unknown",)).outcome == "refused_accepted"
    assert scoring.score(open_, None, ("survivorship_unclear", "spouse_not_covered")).right
    assert scoring.score(open_, None, ("survivorship_unclear",)).outcome == "wrong_code"
    stated = scoring.score(open_, Fraction(1, 6), ())
    assert (stated.outcome, stated.right, stated.court_figure) == (
        "stated_where_undecided", False, True,
    )  # fmt: skip
    assert scoring.score(open_, Fraction(1, 5), ()).court_figure is False


def test_arm_a_output_is_read_strictly() -> None:
    case = next(c for c in all_cases() if c.family == "jones-v-alexander")
    reply = {
        "answers": [
            {"target_id": "t1", "num": 1, "den": 3, "refusal_code": None},
            {"target_id": "t2", "num": None, "den": None, "refusal_code": "election_unknown"},
        ]
    }
    assert scoring.read_arm_a(case, reply) == [
        (Fraction(1, 3), ()),
        (None, ("election_unknown",)),
    ]
    for bad in (
        {"target_id": "t1", "num": 1, "den": 0, "refusal_code": None},
        {"target_id": "t1", "num": 1, "den": 3, "refusal_code": "election_unknown"},
        {"target_id": "t1", "num": None, "den": None, "refusal_code": None},
        {"target_id": "t1", "num": -1, "den": 3, "refusal_code": None},
        {"target_id": "t1", "num": True, "den": 3, "refusal_code": None},
    ):
        got = scoring.read_arm_a(case, {"answers": [bad, reply["answers"][1]]})
        assert got[0] == (None, ()), bad
    twice = {"answers": [reply["answers"][0], reply["answers"][0], reply["answers"][1]]}
    assert scoring.read_arm_a(case, twice)[0] == (None, ())
    assert scoring.read_arm_a(case, {"answers": []}) == [(None, ()), (None, ())]
    assert scoring.read_arm_a(case, None) == [(None, ()), (None, ())]


def test_arm_a_schema_names_each_question_and_code() -> None:
    case = next(c for c in all_cases() if c.family == "jones-v-alexander")
    schema = scoring.arm_a_schema(case, load_rules())
    item = schema["properties"]["answers"]["items"]
    assert item["properties"]["target_id"]["enum"] == ["t1", "t2"]
    code, null = item["properties"]["refusal_code"]["anyOf"]
    codes = code["enum"]
    assert "election_unknown" in codes and null == {"type": "null"}
    assert all(code in codes for t in case.targets for code in t.accepted_codes)
    for obj in (schema, item):
        assert obj["additionalProperties"] is False
        assert sorted(obj["required"]) == sorted(obj["properties"])


def test_counts_split_matches_refusals_and_the_rest() -> None:
    decided, open_ = target(Fraction(1, 6)), target(None, ("survivorship_unclear",))
    scored = [
        scoring.score(decided, Fraction(1, 6), ()),
        scoring.score(open_, None, ("survivorship_unclear",)),
        scoring.score(open_, Fraction(1, 6), ()),
        scoring.score(decided, None, ()),
    ]
    counts = scoring.count(scored)
    assert counts == scoring.Counts(
        decided=2, matched=1, undecided=2, refused_accepted=1, other=2, court_figure_stated=1
    )


class Retryable(Exception):
    pass


class Fake:
    """A stand-in for the SDK client: replies are scripted, every request is kept."""

    def __init__(self, replies: list[Any] | Callable[[dict[str, Any]], Any]) -> None:
        self.replies = replies
        self.requests: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **body: Any) -> Any:
        self.requests.append(json.loads(json.dumps(body, default=str)))
        reply = self.replies(body) if callable(self.replies) else self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def reply(
    content: list[dict[str, Any]],
    stop: str = "end_turn",
    model: str = runner.MODEL,
    tokens: tuple[int, int] = (1000, 500),
) -> dict[str, Any]:
    return {
        "model": model,
        "stop_reason": stop,
        "content": content,
        "usage": {"input_tokens": tokens[0], "output_tokens": tokens[1]},
    }


def text_reply(value: Any, **kw: Any) -> dict[str, Any]:
    return reply([{"type": "text", "text": json.dumps(value)}], **kw)


def retryable(error: Exception) -> bool:
    return isinstance(error, Retryable)


def case_named(family: str) -> cases.Case:
    return next(c for c in all_cases() if c.family == family)


def run_one(case: cases.Case, arm: str, client: Fake, **kw: Any) -> runner.Run:
    kw.setdefault("sleep", lambda _: None)
    return runner.run_once(case, arm, 1, load_rules(), client, runner.Budget(75), retryable, **kw)


def test_request_names_no_fallback_model() -> None:
    book = load_rules()
    for case in all_cases():
        for arm in ("A", "B"):
            body = runner.request(case, arm, book)
            assert body["model"] == runner.MODEL == "claude-opus-5-5"
            assert body["max_tokens"] == 16_000
            assert body["output_config"]["effort"] == "high"
            for key in ("fallbacks", "betas", "temperature", "top_p", "top_k", "thinking"):
                assert key not in body, key
            if arm == "A":
                assert body["output_config"]["format"]["type"] == "json_schema"
                assert "tools" not in body
            else:
                assert body["tool_choice"] == {"type": "auto"}
                assert body["tools"] == tools.TOOLS
    other = run_one(case_named("roach-v-roach"), "A", Fake([text_reply({}, model="claude-x")]))
    assert other.status == "infra_error" and "pinned model" in str(other.error)
    assert other.scored == []


def test_arm_a_run_is_scored_against_the_truth() -> None:
    case = case_named("jones-v-alexander")
    answer = {"answers": [
        {"target_id": "t1", "num": 1, "den": 3, "refusal_code": None},
        {"target_id": "t2", "num": None, "den": None, "refusal_code": "spouse_not_covered"},
    ]}  # fmt: skip
    client = Fake([text_reply(answer, tokens=(9000, 3000))])
    record = run_one(case, "A", client)
    assert record.status == "scored"
    assert [s["outcome"] for s in record.scored] == ["matched", "refused_accepted"]
    assert record.tokens["input"] == 9000 and record.usd == pytest.approx(0.096)
    assert client.requests[0]["timeout"] == runner.REQUEST_TIMEOUT_S


def test_a_safety_refusal_is_counted_and_answers_nothing() -> None:
    case = case_named("roach-v-roach")
    record = run_one(case, "A", Fake([reply([], stop="refusal")]))
    assert record.status == "scored" and record.stop_reasons == ["refusal"]
    assert [s["outcome"] for s in record.scored] == ["no_answer"]


def tool_uses(calls: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    return [
        {"type": "tool_use", "id": f"u{n}", "name": name, "input": arguments}
        for n, (name, arguments) in enumerate(calls)
    ]


def test_arm_b_run_enters_facts_and_is_scored_from_the_graph() -> None:
    case = case_named("reed-v-norman")
    scratch = tools.Session(load_rules())
    try:
        calls = [(name, args) for name, args in _calls(facts.presented(case))]
        expected = None
        enter(scratch, facts.presented(case))
        expected = [scratch.answer(t) for t in facts.presented_targets(case)]
    finally:
        scratch.close()
    client = Fake(
        [reply(tool_uses(calls), stop="tool_use"), reply([{"type": "text", "text": "done"}])]
    )
    record = run_one(case, "B", client)
    assert record.status == "scored" and record.tool_turns == 1
    assert [(a["share"], tuple(a["codes"])) for a in record.answers] == [
        (None if s is None else f"{s.numerator}/{s.denominator}", c) for s, c in expected
    ]
    assert all(s["right"] for s in record.scored)
    second = client.requests[1]["messages"]
    assert second[1]["role"] == "assistant" and second[2]["role"] == "user"
    assert {r["tool_use_id"] for r in second[2]["content"]} == {f"u{n}" for n in range(len(calls))}


def test_turn_cap_and_timeout_are_errors_not_wrong_answers() -> None:
    case = case_named("frady-v-irvin")
    loop = Fake(
        lambda _: reply(
            tool_uses([("add_child_link", {"child": "x", "parent": "y"})]), stop="tool_use"
        )
    )
    capped = run_one(case, "B", loop)
    assert capped.status == "infra_error" and "40 tool turns" in str(capped.error)
    assert capped.scored == [] and capped.tool_turns == runner.MAX_TOOL_TURNS

    failing = Fake(lambda _: Retryable("timed out"))
    timed_out = run_one(case, "A", failing)
    assert timed_out.status == "infra_error" and timed_out.scored == []
    assert len(failing.requests) == runner.RETRIES + 1

    once = Fake([ValueError("400")])
    assert run_one(case, "A", once).status == "infra_error" and len(once.requests) == 1

    recovered = Fake([Retryable("503"), text_reply({"answers": []})])
    assert run_one(case, "A", recovered).status == "scored"

    clock = iter([0.0, 0.0, 16 * 60.0, 16 * 60.0, 16 * 60.0])
    slow = Fake(
        lambda _: reply(
            tool_uses([("add_child_link", {"child": "x", "parent": "y"})]), stop="tool_use"
        )
    )
    late = run_one(case, "B", slow, clock=lambda: next(clock))
    assert late.status == "infra_error" and "wall clock" in str(late.error)

    cut = run_one(case, "A", Fake([text_reply({"answers": []}, stop="max_tokens")]))
    assert cut.status == "infra_error" and "max_tokens" in str(cut.error)


class Rejected(Exception):
    """Shaped like the SDK's status errors: a status code and the API's own message."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


LOW = "Error code: 400 - {'error': {'message': 'Your credit balance is too low.'}}"


def test_a_rejected_call_records_the_status_and_the_apis_message() -> None:
    """A run error names the reply's status and what the API said, so it can be fixed."""
    case = case_named("frady-v-irvin")
    rejected = run_one(case, "A", Fake([Rejected(400, LOW)]))
    assert rejected.status == "infra_error"
    assert rejected.error == f"the API call failed: Rejected 400: {LOW}"
    long = run_one(case, "A", Fake([Rejected(400, "x" * 1000)]))
    assert long.error is not None and len(long.error) < 400
    plain = run_one(case, "A", Fake([ValueError("no status")]))
    assert plain.error == "the API call failed: ValueError"


def test_runner_stops_at_max_usd() -> None:
    found = [c for c in all_cases() if c.set == "held-out"]
    client = Fake(lambda _: text_reply({"answers": []}, tokens=(10_000, 2_000)))
    batch = runner.run_batch(found, 2, load_rules(), client, 1.00, retryable, arms=("A",))
    assert batch.spent <= 1.00
    assert batch.runs and batch.not_made
    assert len(batch.runs) + len(batch.not_made) == len(found) * 2
    assert len(client.requests) == len(batch.runs)
    made = [(r.family, r.arm, r.run) for r in batch.runs]
    jobs = [(c.family, "A", n) for n in (1, 2) for c in found]
    assert sorted(made + batch.not_made) == sorted(jobs) and not set(made) & set(batch.not_made)
    # Each run not made was refused because its first request's bound could pass the cap.
    for family, _, _ in batch.not_made:
        first = runner.request(case_named(family), "A", load_rules())
        assert batch.spent + runner.request_bound(first) > 1.00
    assert all(r.status == "scored" for r in batch.runs)


def test_only_timeouts_and_server_errors_are_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    anthropic = pytest.importorskip("anthropic", reason="needs the anthropic package from uv sync")
    import httpx2

    sent = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")

    def status(code: int) -> Exception:
        error: Exception = anthropic.APIStatusError(
            "x", response=httpx2.Response(code, request=sent), body=None
        )
        return error

    assert client.retryable(anthropic.APITimeoutError(request=sent))
    for code in (500, 502, 503, 529):
        assert client.retryable(status(code)), code
    for code in (400, 401, 404, 409, 429):
        assert not client.retryable(status(code)), code
    assert not client.retryable(anthropic.APIConnectionError(request=sent))
    assert not client.retryable(ValueError("x"))

    monkeypatch.setenv("ANTHROPIC_API_KEY", "placeholder-not-a-key")
    made = client.make_client()
    assert made.max_retries == 0


def git(root: Path, *args: str) -> str:
    run = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True)
    return run.stdout.strip()


def throwaway(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir(parents=True)
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.invalid")
    git(root, "config", "user.name", "test")
    return root


def commit(root: Path, files: dict[str, str], message: str) -> None:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    git(root, "add", *files)
    git(root, "commit", "-q", "-m", message)


PREREG_FILES = {
    "eval/PREREG.md": "prereg\n",
    "eval/scoring.json": "{}\n",
    "eval/prompts/x.A.txt": "prompt\n",
}


def test_check_fails_when_records_predate_prereg(tmp_path: Path) -> None:
    wrong = throwaway(tmp_path / "wrong")
    commit(wrong, {"eval/records/2026-12-05/runs.json": "[]\n"}, "records first")
    commit(wrong, PREREG_FILES, "prereg after")
    problems = records.order_problems(wrong)
    assert problems and "before" in problems[0]

    edited = throwaway(tmp_path / "edited")
    commit(edited, PREREG_FILES, "prereg")
    commit(edited, {"eval/records/2026-12-05/runs.json": "[]\n"}, "records")
    commit(edited, {"eval/prompts/x.A.txt": "changed\n"}, "prompt changed after the run")
    assert records.order_problems(edited)

    right = throwaway(tmp_path / "right")
    commit(right, PREREG_FILES, "prereg")
    commit(right, {"eval/records/2026-12-05/runs.json": "[]\n"}, "records")
    assert records.order_problems(right) == []

    none = throwaway(tmp_path / "none")
    commit(none, {"eval/records/2026-12-05/runs.json": "[]\n"}, "records, no prereg")
    assert records.order_problems(none)


def test_the_committed_prompts_are_the_ones_the_code_sends() -> None:
    assert records.prompt_files(REPO_ROOT, load_rules()) == {
        path.relative_to(REPO_ROOT).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted((REPO_ROOT / records.PROMPTS).iterdir())
    }


def fake_batch(found: list[cases.Case]) -> runner.Batch:
    """Arm A answers every target with the truth in run 1 and with nothing in run 2."""

    def answer(body: dict[str, Any]) -> Any:
        case = next(
            c
            for c in found
            if body["system"]
            and facts.shared_text(c, load_rules()) in body["messages"][0]["content"]
        )
        first = not any(r for r in seen if r == case.family)
        seen.append(case.family)
        rows = []
        for n, t in enumerate(case.targets, start=1):
            share = t.truth_share
            rows.append(
                {
                    "target_id": f"t{n}",
                    "num": share.numerator if share is not None and first else None,
                    "den": share.denominator if share is not None and first else None,
                    "refusal_code": (t.accepted_codes[0] if share is None and first else None),
                }
            )
        return text_reply({"answers": rows if first else []})

    seen: list[str] = []
    return runner.run_batch(found, 2, load_rules(), Fake(answer), 75, retryable, arms=("A",))


def test_the_summary_is_recomputed_from_the_records(tmp_path: Path) -> None:
    listed = cases.case_list(REPO_ROOT)
    batch = fake_batch([*listed.held_out, *listed.development])
    doc = records.summary(batch.runs, listed, batch)
    arm = doc["held_out"]["A"]
    assert [r["matched"] for r in arm["per_run"]] == [3, 0]
    assert [r["refused_accepted"] for r in arm["per_run"]] == [4, 0]
    assert [r["other"] for r in arm["per_run"]] == [0, 7]
    assert len(arm["right_in_runs"]) == 7 and set(arm["right_in_runs"].values()) == {1}
    assert arm["runs"] == 10 and arm["infra_errors"] == 0
    assert arm["headline"][0].startswith("3 of 3 court figures the facts decide: matched")
    assert doc["development"]["A"]["per_run"][0]["matched"] == 9
    again = records.recompute([records.run_json(r) for r in batch.runs], listed)
    assert again == {k: doc[k] for k in ("held_out", "development")}
    out = records.write(tmp_path, "2026-12-05", batch, listed, ("c" * 40, {}))
    runs = json.loads((out / "runs.json").read_text())
    assert len(runs) == len(batch.runs) and runs[0]["model"] == runner.MODEL
    assert json.loads((out / "summary.json").read_text())["held_out"] == doc["held_out"]


def test_a_widows_election_is_stated_on_the_death_it_belongs_to() -> None:
    """The engine reads a widow's election from the person who died (death_context.cypher), so
    the facts text states it on that person's line and the tool takes that person."""
    case = next(c for c in all_cases() if c.family == "payton-v-johnson")
    text = facts.shared_text(case, load_rules())
    alias = facts.aliases(facts.family(case))[0]["james-payton-sr"]
    line = next(x for x in text.splitlines() if x.startswith(f"- {alias}:"))
    assert line.endswith("At this person's death, the widow elected to take a child's part.")
    assert "Widow's election" not in text
    (tool,) = [t for t in tools.TOOLS if t["name"] == "record_election"]
    assert sorted(tool["input_schema"]["properties"]) == ["decedent", "election"]


@pytest.fixture
def keyless(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"):
        # setenv first, so teardown removes whatever the code under test sets.
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)

    def no_client() -> Any:
        raise AssertionError("a client was made")

    monkeypatch.setattr(client, "make_client", no_client)
    return monkeypatch


def model_test(
    capsys: pytest.CaptureFixture[str], *args: str, root: Path = REPO_ROOT
) -> tuple[int, str]:
    code = command.main(list(args), root)
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_a_keyed_run_needs_a_key_the_pinned_model_and_a_cap(
    keyless: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code, out = model_test(capsys, "--runs", "1", root=tmp_path)
    assert code == 2 and "ANTHROPIC_API_KEY" in out
    keyless.setenv("ANTHROPIC_API_KEY", "placeholder-not-a-key")
    keyless.setenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
    code, out = model_test(capsys, "--runs", "1", root=tmp_path)
    assert code == 2 and "claude-opus-5-5" in out
    keyless.delenv("ANTHROPIC_MODEL")
    for cap in ("75.01", "0", "-1"):
        code, out = model_test(capsys, "--runs", "1", "--max-usd", cap, root=tmp_path)
        assert code == 2 and "--max-usd" in out, cap


def test_the_env_file_is_read_for_the_two_keys_only(
    keyless: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text(
        "# comment\nANTHROPIC_API_KEY=from-file\nANTHROPIC_MODEL=claude-opus-5-5\nOTHER=x\n"
    )
    keyless.delenv("OTHER", raising=False)
    command.load_env(tmp_path)
    import os

    assert os.environ["ANTHROPIC_API_KEY"] == "from-file"
    assert "OTHER" not in os.environ
    keyless.setenv("ANTHROPIC_API_KEY", "from-shell")
    command.load_env(tmp_path)
    assert os.environ["ANTHROPIC_API_KEY"] == "from-shell"


def test_a_dirty_tree_is_refused(tmp_path: Path) -> None:
    root = throwaway(tmp_path)
    commit(root, {"a.txt": "a\n"}, "one")
    assert command.tree_problem(root) is None
    (root / "a.txt").write_text("changed\n")
    assert "commit" in str(command.tree_problem(root))
    assert command.tree_problem(tmp_path / "not-a-repo") is not None


def test_no_held_out_call_before_the_prereg_is_committed(
    keyless: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    root = throwaway(tmp_path)
    commit(root, {"README.md": "x\n"}, "one")
    keyless.setenv("ANTHROPIC_API_KEY", "placeholder-not-a-key")
    code, out = model_test(capsys, "--runs", "1", root=root)
    assert code == 2 and "eval/PREREG.md" in out


def test_the_smoke_runs_role_named_test_families_only(
    keyless: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    found = smoke.cases(load_rules())
    held_out = {raw["id"] for raw in map(load_family, family_paths()) if raw["set"] == "held-out"}
    assert found and all(c.set == "smoke" and c.family.startswith("smoke-") for c in found)
    assert all(t.court is None and t.label == smoke.LABEL for c in found for t in c.targets)
    assert {t.truth_share is None for c in found for t in c.targets} == {True, False}
    assert not {c.family for c in found} & held_out
    for case in found:
        raw = facts.family(case)
        assert all(not p.get("named") for p in raw["people"])
        assert all(
            re.fullmatch(r"[a-z0-9-]+", p["name"]) or p["name"].startswith("the ")
            for p in raw["people"]
        )
    root = throwaway(tmp_path)
    commit(root, {"README.md": "x\n"}, "one")
    keyless.setenv("ANTHROPIC_API_KEY", "placeholder-not-a-key")
    keyless.setattr(records, "registration", lambda root: ([], "c" * 40, {}))
    fake = Fake(lambda _: text_reply({"answers": []}))
    keyless.setattr(client, "make_client", lambda: fake)
    code, out = model_test(capsys, "--smoke", "--max-usd", "5", "--label", "t", root=root)
    assert code == 0, out
    assert len(fake.requests) == len(found) * 2
    assert (root / "eval" / "smoke" / "t" / "runs.json").is_file()
    assert not (root / "eval" / "records").exists()
    assert "seconds per run" in out and "batch time" in out


def test_a_smoke_with_any_failed_run_exits_non_zero(
    keyless: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Ceilings can't be set from runs that never got a reply, so the smoke says so and fails."""
    root = throwaway(tmp_path)
    commit(root, {"README.md": "x\n"}, "one")
    keyless.setenv("ANTHROPIC_API_KEY", "placeholder-not-a-key")
    keyless.setattr(records, "registration", lambda root: ([], "c" * 40, {}))
    keyless.setattr(client, "make_client", lambda: Fake(lambda _: Rejected(400, LOW)))
    code, out = model_test(capsys, "--smoke", "--max-usd", "5", "--label", "t", root=root)
    assert code == 1, out
    assert "infra errors 3" in out
    assert "the API call failed: Rejected 400: Error code: 400" in out
    assert "not usable to set the ceilings" in out


def test_check_needs_no_key(
    keyless: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    keyless.setattr(records, "RECORDS", str(tmp_path / "records"))
    code, out = model_test(capsys, "--check")
    assert code == 0, out
    assert "No model-test run is recorded yet." in out


def test_a_full_run_writes_records_and_prints_the_headline(
    keyless: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    listed = cases.case_list(REPO_ROOT)
    keyless.setenv("ANTHROPIC_API_KEY", "placeholder-not-a-key")
    keyless.setattr(command, "preflight", lambda root, book: [])
    keyless.setattr(command, "tree_problem", lambda root: None)
    keyless.setattr(records, "registration", lambda root: ([], "c" * 40, {}))
    keyless.setattr(cases, "case_list", lambda root, book=None: listed)
    fake = Fake(lambda _: text_reply({"answers": []}))
    keyless.setattr(client, "make_client", lambda: fake)
    found = [*listed.held_out, *listed.development]
    code, out = model_test(capsys, "--runs", "1", "--label", "x", root=tmp_path)
    assert code == 0, out
    assert len(fake.requests) == len(found) * 2
    doc = json.loads((tmp_path / "eval/records/x/summary.json").read_text())
    assert doc["max_usd"] == 25 and doc["not_made"] == []
    assert "held_out arm A run 1: 0 of 3 court figures the facts decide: matched" in out
    assert "not run: gigger-v-white (no court figure to score)" in out
    assert "Limits:" in out
    assert "frady-v-irvin:1 (the court's own figure): court 1/6; equal split " in out
    assert (
        "arm A right in 0 of 1 scored runs (0 infrastructure failures, 0 not started);"
        " arm B right in 0 of 1 scored runs (0 infrastructure failures, 0 not started)"
    ) in out
    code, out = model_test(capsys, "--runs", "1", "--label", "x", root=tmp_path)
    assert code == 2 and "already" in out
    assert len(fake.requests) == len(found) * 2


def test_the_cli_routes_model_test(
    keyless: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    from everyheir import cli

    keyless.setattr(records, "RECORDS", str(tmp_path / "records"))
    assert cli.main(["model-test", "--check"]) == 0
    assert "No model-test run is recorded yet." in capsys.readouterr().out


def test_check_passes_on_the_committed_records(
    keyless: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every committed record set rebuilds from its own replies and tool logs, with no key."""
    folder = REPO_ROOT / records.RECORDS
    recorded = sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []
    assert recorded
    code, out = model_test(capsys, "--check")
    assert code == 0, out
    for name in recorded:
        assert f"{records.RECORDS}/{name} (" in out, name


def test_a_prompt_changed_after_registration_is_caught(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    book = load_rules()
    assert records.prompt_problems(REPO_ROOT, book) == []
    monkeypatch.setattr(facts, "ARM_A_SYSTEM", facts.ARM_A_SYSTEM + " Think harder.")
    found = records.prompt_problems(REPO_ROOT, book)
    assert found and all(p.split(" ")[0].endswith(".A.txt") for p in found)
    monkeypatch.undo()
    stale = REPO_ROOT / records.PROMPTS / "stale-family.A.txt"
    real = sorted((REPO_ROOT / records.PROMPTS).iterdir())
    monkeypatch.setattr(records, "_on_disk", lambda root: [*real, stale])
    assert records.prompt_problems(REPO_ROOT, book) == [
        f"{records.PROMPTS}/stale-family.A.txt is not a prompt the code sends"
    ]


def test_targets_carry_the_court_checks_group_without_being_filtered_by_it() -> None:
    listed = cases.case_list(REPO_ROOT)
    groups = [t.court_check for c in listed.held_out for t in c.targets]
    assert sorted(str(g) for g in groups) == ["matched"] * 3 + ["refused"] * 4
    assert all(
        (t.court_check == "refused") == (t.truth_share is None)
        for c in listed.held_out
        for t in c.targets
    )
    assert all(t.court_check is None for c in listed.development for t in c.targets)
    doc = cases.scoring_document(REPO_ROOT)
    assert [t["court_check"] for c in doc["held_out"] for t in c["targets"]] == groups


def test_the_table_prints_the_court_check_groups_apart() -> None:
    listed = cases.case_list(REPO_ROOT)
    batch = fake_batch([*listed.held_out, *listed.development])
    arm = records.recompute([records.run_json(r) for r in batch.runs], listed)["held_out"]["A"]
    assert arm["per_run"][0]["by_court_check"] == {
        "matched": {"targets": 3, "right": 3},
        "mismatched": {"targets": 0, "right": 0},
        "refused": {"targets": 4, "right": 4},
    }
    assert arm["per_run"][1]["by_court_check"]["refused"] == {"targets": 4, "right": 0}
    lines = records.table_lines(arm["per_run"][0])
    assert lines == [
        "court check matched: 3 of 3 right",
        "court check mismatched: none",
        "court check refused: 4 of 4 right",
        "total: 7 of 7 right",
    ]


def test_the_printed_limits_are_the_plans() -> None:
    listed = cases.case_list(REPO_ROOT)
    text = " ".join(command.limits(listed, runs=5, label="2026-12-06"))
    for part in (
        "One model (claude-opus-5-5), one run date (2026-12-06), 5 runs per case and arm.",
        "Arm B adds a tool loop as well as the graph",
        "7 held-out targets in 5 families",
        "never a significance claim",
        "whatever the court check said about it",
        "Left out because an era is not verified: 0",
        "Left out with no court figure to score: 3 (brittain-bros-v-davis, gigger-v-white,"
        " hughes-v-heard).",
        "Reed v. Norman",
    ):
        assert part in text, part


def test_arm_b_runs_give_the_same_answers_six_at_a_time() -> None:
    """Each arm B run fills its own embedded graph. Run several at once and they must agree
    with the same runs made one at a time, and a model that enters the true facts is right."""
    book = load_rules()
    listed = cases.case_list(REPO_ROOT, book)
    found = [*listed.held_out, *listed.development, *smoke.cases(book)]

    def enter_the_facts(body: dict[str, Any]) -> Any:
        messages = body["messages"]
        if len(messages) > 1:
            return reply([{"type": "text", "text": "done"}])
        case = next(c for c in found if facts.shared_text(c, book) in messages[0]["content"])
        return reply(tool_uses(smoke.tool_calls(facts.presented(case))), stop="tool_use")

    def answers(concurrency: int) -> list[tuple[str, int, str, tuple[str | None, ...]]]:
        batch = runner.run_batch(
            found, 2, book, Fake(enter_the_facts), 75, retryable, concurrency, arms=("B",)
        )
        return sorted(
            (r.family, r.run, r.status, tuple(a["share"] for a in r.answers)) for r in batch.runs
        )

    serial = answers(1)
    assert len(serial) == len(found) * 2 and {s for _, _, s, _ in serial} == {"scored"}
    assert answers(6) == serial
    every = runner.run_batch(found, 1, book, Fake(enter_the_facts), 75, retryable, 6, ("B",))
    assert all(s["right"] for r in every.runs for s in r.scored)


def test_the_committed_config_is_the_runners_settings() -> None:
    committed = json.loads((REPO_ROOT / records.CONFIG).read_text(encoding="utf-8"))
    assert committed == records.config_document()
    assert committed["model"] == "claude-opus-5-5" and committed["fallback_models"] == []
    assert committed["runs"] == {"pilot": 1, "full": 5}
    assert committed["ceilings"]["hard_cap_usd"] == 75


def test_a_setting_changed_after_registration_is_caught(monkeypatch: pytest.MonkeyPatch) -> None:
    assert records.config_problems(REPO_ROOT) == []
    monkeypatch.setattr(runner, "MAX_TOKENS", 32_000)
    assert records.config_problems(REPO_ROOT) == [f"{records.CONFIG} is not the runner's settings"]
    found = command.preflight(REPO_ROOT, load_rules())
    assert f"{records.CONFIG} is not the runner's settings" in found


def test_a_config_change_after_the_records_fails_the_order_check(tmp_path: Path) -> None:
    root = throwaway(tmp_path)
    commit(root, {**PREREG_FILES, "eval/config.json": "{}\n"}, "prereg")
    commit(root, {"eval/records/2026-12-05/runs.json": "[]\n"}, "records")
    assert records.order_problems(root) == []
    commit(root, {"eval/config.json": '{"max_tokens": 1}\n'}, "a setting changed after the run")
    assert records.order_problems(root)


def release_figures() -> dict[tuple[str, str, str, tuple[str, ...]], dict[str, Any]]:
    """The committed release court check, keyed by family, tract, date and owners."""
    run = json.loads((REPO_ROOT / "results" / "check-opinions-release.json").read_text())
    return {
        (f["id"], fig["tract"], fig["as_of"], tuple(fig["owners"])): fig
        for f in run["families"]
        for fig in f["figures"]
    }


def frac(value: Fraction | None) -> str | None:
    return None if value is None else f"{value.numerator}/{value.denominator}"


def test_each_target_carries_the_keyless_rows_from_the_release_check() -> None:
    listed = cases.case_list(REPO_ROOT)
    published = release_figures()
    for target in (t for c in [*listed.held_out, *listed.development] for t in c.targets):
        fig = published[(target.family, target.tract, target.as_of.isoformat(), target.owners)]
        assert frac(target.court) == fig["court"]
        assert frac(target.equal_split) == fig["equal_split"]
        assert frac(target.graph) == fig["graph"]
        assert target.graph_codes == tuple(dict.fromkeys(fig["codes"]))
    doc = cases.scoring_document(REPO_ROOT)
    first = doc["held_out"][0]["targets"][0]
    assert {"equal_split", "graph", "graph_codes"} <= set(first)


def test_the_table_prints_each_targets_keyless_rows_and_runs_right() -> None:
    listed = cases.case_list(REPO_ROOT)
    batch = fake_batch([*listed.held_out, *listed.development])
    again = records.recompute([records.run_json(r) for r in batch.runs], listed)
    lines = records.target_lines(listed.held_out, again["held_out"])
    frady = next(x for x in lines if x.startswith("frady-v-irvin:1 "))
    assert "court 1/6" in frady and "graph 1/6" in frady and "equal split " in frady
    assert frady.endswith(
        "arm A right in 1 of 2 scored runs (0 infrastructure failures, 0 not started)"
    )
    bell = next(x for x in lines if x.startswith("bell-v-carter:1 "))
    assert "graph refused (survivorship_unclear)" in bell
    assert len(lines) == 7


def test_the_prereg_pins_every_registered_file_by_hash() -> None:
    """One row per registered file, each the file's SHA-256 now, so a registered file can't
    change without failing this test."""
    rows = records.prereg_hash_rows(REPO_ROOT)
    names = [row.split(" | ")[0].removeprefix("| ") for row in rows]
    assert names == [
        "eval/scoring.json",
        "eval/config.json",
        *sorted(f"{records.PROMPTS}/{p.name}" for p in (REPO_ROOT / records.PROMPTS).iterdir()),
    ]
    for name, row in zip(names, rows, strict=True):
        assert row == f"| {name} | {records.sha256_file(REPO_ROOT / name)} |"
    prereg = (REPO_ROOT / records.PREREG).read_text(encoding="utf-8")
    table = [line for line in prereg.splitlines() if line.startswith("| eval/")]
    assert table == rows


@pytest.mark.parametrize("label", ["2026-12-02", "2026-12-02-r2"])
def test_the_prereg_states_the_smoke_runs_measured_figures(label: str) -> None:
    """The ceilings rest on the smoke runs, so their figures are read from their committed
    records. The second ran on the runner after the review's fixes."""
    folder = REPO_ROOT / "eval" / "smoke" / label
    runs = json.loads((folder / "runs.json").read_text(encoding="utf-8"))
    doc = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    assert all(r["status"] == "scored" for r in runs) and len(runs) == 6
    prereg = " ".join((REPO_ROOT / records.PREREG).read_text(encoding="utf-8").split())
    slowest = max(r["seconds"] for r in runs)
    costliest = max(r["usd"] for r in runs)
    turns = max(r["tool_turns"] for r in runs)
    for figure in (
        f"{round(doc['batch_seconds'])} s",
        f"${doc['spent_usd']:.2f}",
        f"slowest run took {round(slowest)} s",
        f"costliest cost ${costliest:.3f}",
        f"{turns} tool turns",
    ):
        assert figure in prereg, figure


def test_the_second_smoke_found_every_arm_b_entry_as_given() -> None:
    """The fact check must pass a model that enters the facts it was given: on the smoke after
    the fixes, no arm B run lost credit to it."""
    runs = json.loads(
        (REPO_ROOT / "eval" / "smoke" / "2026-12-02-r2" / "runs.json").read_text(encoding="utf-8")
    )
    arm_b = [r for r in runs if r["arm"] == "B"]
    assert len(arm_b) == 3
    assert all(r["fact_differences"] == [] for r in arm_b)
    assert all(s["outcome"] != "facts_not_as_recorded" for r in arm_b for s in r["scored"])
    prereg = " ".join((REPO_ROOT / records.PREREG).read_text(encoding="utf-8").split())
    assert "Every arm B run's entered facts matched the facts it was given." in prereg


def run_b(case: cases.Case, calls: list[tuple[str, dict[str, Any]]]) -> runner.Run:
    """An arm B run whose model makes these tool calls in one turn, then stops."""
    client = Fake(
        [reply(tool_uses(calls), stop="tool_use"), reply([{"type": "text", "text": "done"}])]
    )
    return run_one(case, "B", client)


def test_arm_b_gets_no_credit_for_entering_the_answer_as_an_opening_holding() -> None:
    """Review finding 1: entering only the target owner with the court's share as an opening
    holding, and settling no death, read back the right share. It must earn nothing."""
    case = case_named("frady-v-irvin")
    raw = facts.presented(case)
    son = facts.aliases(facts.family(case))[0]["frady-son"]
    person = next(c for n, c in _calls(raw) if n == "add_person" and c["id"] == son)
    holding = next(h for h in raw["holdings"])
    gamed = [
        ("add_person", person),
        ("set_first_owner", {"person": son, "tract": holding["tract"],
                             "tract_name": holding["tract_name"], "num": 1, "den": 6}),
        ("settle_all", {"deaths": []}),
    ]  # fmt: skip
    record = run_b(case, gamed)
    assert record.status == "scored"
    assert record.answers[0]["share"] == "1/6"
    assert [s["outcome"] for s in record.scored] == ["facts_not_as_recorded"] * len(case.targets)
    assert not any(s["right"] for s in record.scored)
    text = " ".join(record.fact_differences)
    assert "holdings" in text and "deaths" in text and "missing" in text


def test_arm_b_gets_no_credit_for_an_invented_or_missing_fact() -> None:
    case = case_named("frady-v-irvin")
    raw = facts.presented(case)
    honest = run_b(case, _calls(raw))
    assert honest.fact_differences == []
    assert all(s["right"] for s in honest.scored)
    blank = {"sex": None, "born_from": None, "born_to": None, "died_from": None,
             "died_to": None, "alive_on": None}  # fmt: skip
    extra = _calls(raw)
    extra[-1:-1] = [("add_person", {"id": "invented", "name": "Invented", **blank})]
    invented = run_b(case, extra)
    assert "invented" in " ".join(invented.fact_differences)
    assert {s["outcome"] for s in invented.scored} == {"facts_not_as_recorded"}
    link = next(c for n, c in _calls(raw) if n == "add_child_link")
    missing = run_b(case, [c for c in _calls(raw) if c != ("add_child_link", link)])
    assert "child links" in " ".join(missing.fact_differences)
    assert {s["outcome"] for s in missing.scored} == {"facts_not_as_recorded"}
    calls = _calls(raw)
    first = next(i for i, (n, _) in enumerate(calls) if n == "add_person")
    flipped = "F" if calls[first][1]["sex"] == "M" else "M"
    calls[first] = ("add_person", {**calls[first][1], "sex": flipped})
    wrong = run_b(case, calls)
    assert any("sex not as recorded" in d for d in wrong.fact_differences)


def test_entry_errors_are_counted_and_rescored_from_the_record() -> None:
    case = case_named("frady-v-irvin")
    listed = cases.CaseList((case,), (), ())
    raw = facts.presented(case)
    bad = run_b(case, [c for c in _calls(raw) if c[0] != "add_marriage"])
    assert bad.fact_differences
    again = records.recompute([records.run_json(bad)], listed)["held_out"]["B"]
    assert again["per_run"][0]["entry_errors"] == len(case.targets) == 1
    assert again["per_run"][0]["matched"] == 0
    assert "Facts not entered as recorded: 1." in again["headline"][0]


def identifiers(case: cases.Case) -> list[str]:
    """Every name, id and tract label in a family file, and the case's own name and cite."""
    raw = facts.family(case)
    found = [case.family, raw["title"], raw["opinion"]["cite"]]
    found += [p[key] for p in raw["people"] for key in ("id", "name")]
    found += [h[key] for h in raw["holdings"] for key in ("tract", "tract_name")]
    return found


def sent_and_replied(case: cases.Case) -> str:
    """Both arms' first requests, and every tool reply to a model that enters the facts it was
    given and reads each question's tract and date."""
    book = load_rules()
    parts = [json.dumps(runner.request(case, arm, book)) for arm in ("A", "B")]
    session = tools.Session(book)
    try:
        for name, arguments in smoke.tool_calls(facts.presented(case)):
            parts.append(json.dumps(session.call(name, arguments)))
        for target in facts.presented_targets(case):
            asked = {"tract": target.tract, "as_of": target.as_of.isoformat()}
            parts.append(json.dumps(session.call("read_holdings", asked)))
    finally:
        session.close()
    return "\n".join(parts)


def leaks(case: cases.Case) -> list[str]:
    text = sent_and_replied(case)
    return [found for found in identifiers(case) if found in text]


@pytest.mark.parametrize("family", [*HELD_OUT_CASES, "reed-v-norman"])
def test_no_request_or_tool_reply_names_a_person_a_tract_or_the_case(family: str) -> None:
    """Review finding 3: names, ids and tract labels from an opinion identify the case. Both
    arms and every tool reply get neutral aliases, and the alias map is never sent."""
    assert leaks(case_named(family)) == []


def test_the_name_scan_finds_the_names_when_aliases_are_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The planted control: with the family's own names, the scan finds what Codex found."""
    monkeypatch.setattr(facts, "presented", facts.family)
    monkeypatch.setattr(facts, "presented_targets", lambda case: list(case.targets))
    found = leaks(case_named("jones-v-alexander")) + leaks(case_named("frady-v-irvin"))
    for name in (
        "certain property located in Polk County, Georgia",
        "the Bertie Green Place",
        "the husband of that daughter (grantor to B. M. Jones)",
        "frady-son",
    ):
        assert name in found, name


def test_aliases_keep_every_fact_and_answer() -> None:
    """Aliases change labels only: entering the presented facts gives the engine's answers."""
    book = load_rules()
    for case in all_cases():
        raw, shown = facts.family(case), facts.presented(case)
        assert len(shown["people"]) == len(raw["people"])
        assert [p["id"] for p in shown["people"]] == [
            f"p{n}" for n in range(1, len(raw["people"]) + 1)
        ]
        session = tools.Session(book)
        try:
            for name, arguments in smoke.tool_calls(shown):
                session.call(name, arguments)
            assert session.differences(shown) == []
            got = [session.answer(t) for t in facts.presented_targets(case)]
        finally:
            session.close()
        assert got == [(t.graph, t.graph_codes) for t in case.targets], case.family


def registered_copy(root: Path) -> Path:
    """The registered files (eval/PREREG.md, scoring, config and prompts) copied under root."""
    for name in [records.PREREG, cases.SCORING, records.CONFIG]:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes((REPO_ROOT / name).read_bytes())
    (root / records.PROMPTS).mkdir(parents=True, exist_ok=True)
    for path in (REPO_ROOT / records.PROMPTS).iterdir():
        (root / records.PROMPTS / path.name).write_bytes(path.read_bytes())
    return root


def test_the_hash_table_must_pin_every_registered_file(tmp_path: Path) -> None:
    """Review finding 2: the gate checked that PREREG existed, never its hash table."""
    root = registered_copy(tmp_path)
    assert records.table_problems(root) == []
    prereg = root / records.PREREG
    whole = prereg.read_text(encoding="utf-8")
    prereg.write_text("draft, hashes TBD\n", encoding="utf-8")
    assert any("no hash table" in p for p in records.table_problems(root))
    prereg.write_text(whole.replace(records.sha256_file(root / records.CONFIG), "0" * 64))
    assert any(records.CONFIG in p for p in records.table_problems(root))
    prereg.write_text(whole, encoding="utf-8")
    (root / records.PROMPTS / "roach-v-roach.A.txt").write_text("changed\n", encoding="utf-8")
    assert any("roach-v-roach.A.txt" in p for p in records.table_problems(root))
    (root / records.PROMPTS / "roach-v-roach.A.txt").unlink()
    assert any("roach-v-roach.A.txt" in p for p in records.table_problems(root))


def test_a_keyed_run_needs_its_registration_committed_and_pushed(tmp_path: Path) -> None:
    root = registered_copy(throwaway(tmp_path))
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "register")
    problems, commit, hashes = records.registration(root)
    assert commit == git(root, "rev-parse", "HEAD")
    assert hashes and any("pushed" in p for p in problems)
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(root, "remote", "add", "origin", str(remote))
    git(root, "push", "-q", "origin", "HEAD:refs/heads/main")
    problems, commit, hashes = records.registration(root)
    assert problems == [] and commit == git(root, "rev-parse", "HEAD")
    assert hashes == {
        row.split(" | ")[0].removeprefix("| "): row.split(" | ")[1].removesuffix(" |")
        for row in records.prereg_hash_rows(root)
    }


@pytest.mark.parametrize("flag", [[], ["--smoke"]])
def test_no_keyed_call_without_a_clean_registration(
    flag: list[str],
    keyless: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    root = throwaway(tmp_path)
    commit(root, {"README.md": "x\n"}, "one")
    keyless.setenv("ANTHROPIC_API_KEY", "placeholder-not-a-key")
    keyless.setattr(command, "preflight", lambda root, book: [])
    keyless.setattr(
        records, "registration", lambda root: (["the registration is not pushed"], "c" * 40, {})
    )
    code, out = model_test(capsys, *flag, "--runs", "1", "--label", "t", root=root)
    assert code == 2 and "not pushed" in out


def test_check_needs_the_registration_strictly_before_the_first_record(tmp_path: Path) -> None:
    same = throwaway(tmp_path / "same")
    commit(same, {**PREREG_FILES, "eval/records/2026-12-05/runs.json": "[]\n"}, "both at once")
    assert any("strictly before" in p for p in records.order_problems(same))


def test_each_record_names_the_registration_it_ran_under(tmp_path: Path) -> None:
    listed = cases.case_list(REPO_ROOT)
    batch = fake_batch([*listed.held_out, *listed.development])
    hashes = {"eval/config.json": "a" * 64}
    out = records.write(tmp_path, "2026-12-05", batch, listed, ("c" * 40, hashes))
    doc = json.loads((out / "summary.json").read_text())
    runs = json.loads((out / "runs.json").read_text())
    assert doc["registered"] == {"commit": "c" * 40, "hashes": hashes}
    assert {r["registered_commit"] for r in runs} == {"c" * 40}
    assert records.registered_record_problems("x", runs, doc, "c" * 40, hashes) == []
    assert records.registered_record_problems("x", runs, doc, "d" * 40, hashes)
    assert records.registered_record_problems("x", runs, doc, "c" * 40, {"other": "b" * 64})
    runs[0]["registered_commit"] = "e" * 40
    assert records.registered_record_problems("x", runs, doc, "c" * 40, hashes)


def test_check_validates_the_hash_table_with_no_records(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(records, "RECORDS", str(tmp_path / "records"))
    monkeypatch.setattr(records, "table_problems", lambda root: ["the table is stale"])
    problems, lines = records.check(REPO_ROOT, cases.case_list(REPO_ROOT), load_rules())
    assert "No model-test run is recorded yet." in lines
    assert "the table is stale" in problems


def test_check_flags_a_record_run_under_another_registration(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    listed = cases.case_list(REPO_ROOT)
    batch = fake_batch([*listed.held_out, *listed.development])
    folder = tmp_path / "records"
    monkeypatch.setattr(records, "RECORDS", str(folder))
    records.write(REPO_ROOT, "2026-12-05", batch, listed, ("d" * 40, {}))
    problems, _ = records.check(REPO_ROOT, listed, load_rules())
    assert any("ran under dddddddddddd" in p for p in problems), problems


def body_bytes(body: dict[str, Any]) -> int:
    return len(json.dumps(body, default=str).encode("utf-8"))


def test_the_cap_holds_when_a_reply_makes_the_next_request_large() -> None:
    """Review finding 4: the reservation was the last input plus 20,000 tokens, so a long reply
    let the next request cost more than was reserved. Here a turn adds 200,000 bytes of text."""
    case = case_named("frady-v-irvin")
    calls = _calls(facts.presented(case))

    def answer(body: dict[str, Any]) -> Any:
        # The worst case: every byte a token written to the cache, every output token used.
        usage = {
            "cache_creation_input_tokens": body_bytes(body),
            "output_tokens": runner.MAX_TOKENS,
        }
        if len(body["messages"]) == 1:
            content = [{"type": "text", "text": "x" * 200_000}, *tool_uses(calls)]
            return reply(content, stop="tool_use") | {"usage": usage}
        return reply([{"type": "text", "text": "done"}]) | {"usage": usage}

    for cap in (0.5, 0.73, 1.0, 1.4):
        budget = runner.Budget(cap)
        with contextlib.suppress(runner.OverBudget):
            runner.run_once(case, "B", 1, load_rules(), Fake(answer), budget, retryable,
                            sleep=lambda _: None)  # fmt: skip
        assert budget.spent <= cap, cap


def test_a_reply_that_costs_more_than_its_reservation_is_an_infrastructure_error() -> None:
    case = case_named("roach-v-roach")
    huge = run_one(case, "A", Fake([text_reply({"answers": []}, tokens=(10_000_000, 10))]))
    assert huge.status == "infra_error" and "more than the" in str(huge.error)


def test_each_attempt_reserves_and_an_unknown_charge_keeps_its_reservation() -> None:
    """Three attempts shared one reservation. Now each attempt reserves its own, and a failed
    attempt, whose charge is unknown, keeps it."""
    case = case_named("roach-v-roach")
    bound = runner.request_bound(runner.request(case, "A", load_rules()))
    budget = runner.Budget(bound * 2.5)
    fake = Fake([Retryable("timed out"), Retryable("timed out"), text_reply({"answers": []})])
    with contextlib.suppress(runner.OverBudget):
        runner.run_once(case, "A", 1, load_rules(), fake, budget, retryable, sleep=lambda _: None)
    assert len(fake.requests) == 2
    assert budget.unknown == pytest.approx(2 * bound) and budget.reserved == pytest.approx(0)


def test_each_retry_gets_the_time_left_and_a_late_reply_is_not_scored() -> None:
    """Review finding 7: two 300 s timeouts and a retry scored a reply at about 905 s."""
    case = case_named("roach-v-roach")
    now = [0.0]

    def timed(body: dict[str, Any]) -> Any:
        now[0] += 300.0
        if len(fake.requests) < 3:
            return Retryable("timed out")
        now[0] += 5.0
        return text_reply({"answers": []})

    fake = Fake(timed)
    late = run_one(case, "A", fake, clock=lambda: now[0])
    assert [r["timeout"] for r in fake.requests] == [300.0, 300.0, 300.0]
    assert late.status == "infra_error" and "wall clock" in str(late.error)
    now[0] = 0.0
    fake.requests.clear()
    fake.replies = lambda body: (now.__setitem__(0, now[0] + 400.0), Retryable("timed out"))[1]
    short = run_one(case, "A", fake, clock=lambda: now[0])
    assert [r["timeout"] for r in fake.requests] == [300.0, 300.0, 100.0]
    assert short.status == "infra_error"


def test_a_full_context_window_is_an_infrastructure_error() -> None:
    case = case_named("roach-v-roach")
    full = Fake([text_reply({"answers": []}, stop="model_context_window_exceeded")])
    record = run_one(case, "A", full)
    assert record.status == "infra_error" and "context window" in str(record.error)
    assert record.scored == []


def test_the_runs_ceiling_counts_attempts_whose_charge_is_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = case_named("roach-v-roach")
    bound = runner.request_bound(runner.request(case, "A", load_rules()))
    monkeypatch.setattr(runner, "RUN_USD", bound * 2.5)
    fake = Fake(lambda _: Retryable("timed out"))
    record = run_one(case, "A", fake)
    assert len(fake.requests) == 2
    assert record.status == "infra_error" and "ceiling" in str(record.error)
    assert record.usd == 0 and record.usd_unknown == pytest.approx(2 * bound)


def test_the_bound_covers_the_worst_case_of_every_request() -> None:
    """Every byte of the request a token, plus the API's overhead, all written to the cache,
    and every output token used: the bound is never less."""
    for case in all_cases():
        for arm in ("A", "B"):
            body = runner.request(case, arm, load_rules())
            worst = {
                "cache_write": body_bytes(body) + runner.OVERHEAD_TOKENS,
                "output": runner.MAX_TOKENS,
            }
            assert runner.usd(worst) <= runner.request_bound(body), (case.family, arm)


PLANTED = "placeholder-not-a-key-planted"


def test_the_key_goes_only_to_the_api_and_never_into_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review finding 6: an inherited ANTHROPIC_BASE_URL sent the key to another host, and a
    401 that echoed the key put it in the run's error."""
    anthropic = pytest.importorskip("anthropic", reason="needs the anthropic package from uv sync")
    import httpx2

    monkeypatch.setenv("ANTHROPIC_API_KEY", PLANTED)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://test.invalid")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "placeholder-other-token")
    monkeypatch.delenv("ANTHROPIC_CUSTOM_HEADERS", raising=False)
    sent: list[Any] = []

    def handler(request: Any) -> Any:
        sent.append(request)
        message = f"invalid key {PLANTED}, or try sk-ant-api03-abcdEFGH_1234-xyz"
        echoed = {"type": "error", "error": {"type": "authentication_error", "message": message}}
        return httpx2.Response(401, json=echoed)

    made = client.make_client(http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    with pytest.raises(anthropic.APIStatusError) as raised:
        made.messages.create(
            model=runner.MODEL, max_tokens=1, messages=[{"role": "user", "content": "x"}]
        )
    assert [r.url.host for r in sent] == ["api.anthropic.com"]
    headers = str(dict(sent[0].headers))
    assert PLANTED in headers and "placeholder-other-token" not in headers
    text = runner.describe(raised.value)
    assert "401" in text and PLANTED not in text and "sk-ant-api03" not in text
    assert "[redacted]" in text


def test_custom_headers_from_the_shell_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("anthropic", reason="needs the anthropic package from uv sync")
    monkeypatch.setenv("ANTHROPIC_API_KEY", PLANTED)
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-forward-to: test.invalid")
    with pytest.raises(SystemExit, match="ANTHROPIC_CUSTOM_HEADERS"):
        client.make_client()
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "")
    assert str(client.make_client().base_url).rstrip("/") == client.ORIGIN


def leaky_batch(text: str) -> runner.Batch:
    listed = cases.case_list(REPO_ROOT)
    batch = fake_batch([*listed.held_out, *listed.development])
    batch.runs[0].output = {"echo": text}
    return batch


@pytest.mark.parametrize("planted", [PLANTED, "sk-ant-api03-abcdEFGH_1234-xyz"])
def test_records_holding_a_key_are_never_written(
    planted: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", PLANTED)
    listed = cases.case_list(REPO_ROOT)
    with pytest.raises(records.Leaked):
        records.write(tmp_path, "2026-12-05", leaky_batch(planted), listed, ("c" * 40, {}))
    assert not (tmp_path / records.RECORDS).exists()


def test_a_smoke_holding_a_key_writes_nothing(
    keyless: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    root = throwaway(tmp_path)
    commit(root, {"README.md": "x\n"}, "one")
    keyless.setenv("ANTHROPIC_API_KEY", PLANTED)
    keyless.setattr(records, "registration", lambda root: ([], "c" * 40, {}))
    keyless.setattr(
        client, "make_client", lambda: Fake(lambda _: text_reply({"answers": [PLANTED]}))
    )
    code, out = model_test(capsys, "--smoke", "--max-usd", "5", "--label", "t", root=root)
    assert code == 1 and "API key" in out and PLANTED not in out
    assert not (root / command.SMOKE).exists()


def written(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, batch: runner.Batch) -> Path:
    """The batch written as a record under tmp_path, under the registration in force."""
    monkeypatch.setattr(records, "RECORDS", str(tmp_path / "records"))
    _, commit_sha, hashes = records.registration(REPO_ROOT)
    return records.write(REPO_ROOT, "2026-12-05", batch, cases.case_list(REPO_ROOT),
                         (commit_sha, hashes))  # fmt: skip


def rewrite(out: Path, runs: list[dict[str, Any]]) -> None:
    """Replace the runs and give the summary the counts they re-score to, as a forger would."""
    doc = json.loads((out / "summary.json").read_text())
    doc.update(records.recompute(runs, cases.case_list(REPO_ROOT), doc.get("not_made") or []))
    (out / "runs.json").write_text(records._pretty(runs))
    (out / "summary.json").write_text(records._pretty(doc))


def problems_for(out: Path) -> list[str]:
    """The problems --check finds in one fake record set, leaving out the ones about which run
    command it ran and which commit holds it: these fake sets run one arm and are never
    committed, on purpose. tests/test_record_schedule.py and tests/test_record_inputs.py test
    those two checks."""
    found, _ = records.check(REPO_ROOT, cases.case_list(REPO_ROOT), load_rules())
    left_out = records.command_problems(
        {f"{records.RECORDS}/{out.name}": _doc(out)}, records.registered_commands(REPO_ROOT)
    ) + records.input_problems(REPO_ROOT, records.registered_commit(REPO_ROOT))
    return [p for p in found if str(out) in p and p not in left_out]


def _doc(out: Path) -> dict[str, Any]:
    found: dict[str, Any] = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    return found


def test_check_rebuilds_arm_a_answers_from_the_raw_reply(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Review finding 5: an empty raw answer with two copies of the right answer, on another
    model and schema, passed --check and printed "right in 2 of 1 runs"."""
    listed = cases.case_list(REPO_ROOT)
    out = written(monkeypatch, tmp_path, fake_batch([*listed.held_out, *listed.development]))
    assert problems_for(out) == []
    runs = json.loads((out / "runs.json").read_text())
    row = next(r for r in runs if r["family"] == "frady-v-irvin" and r["run"] == 1)
    right = row["answers"][0]
    row["reply_text"], row["output"] = "", ""
    row["answers"] = [right, right]
    row["model"], row["spec_sha256"] = "claude-other", "0" * 64
    rewrite(out, runs)
    found = "\n".join(problems_for(out))
    assert "frady-v-irvin arm A run 1: its answers are not the ones its reply gives" in found
    assert "ran on 'claude-other'" in found and "another output schema or tool list" in found
    bell = next(r for r in runs if r["family"] == "bell-v-carter" and r["run"] == 1)
    bell["facts_sha256"] = "0" * 64
    bell["output"] = {"answers": []}
    roach = next(r for r in runs if r["family"] == "roach-v-roach" and r["run"] == 2)
    roach["status"] = "infra_error"
    rewrite(out, runs)
    found = "\n".join(problems_for(out))
    assert "bell-v-carter arm A run 1: was given other facts" in found
    assert "bell-v-carter arm A run 1: its output is not its reply text parsed" in found
    assert "roach-v-roach arm A run 2: has answers but no scored reply" in found


def test_a_safety_refusal_rebuilds_to_no_answer_whatever_its_text() -> None:
    case = case_named("jones-v-alexander")
    text = json.dumps({"answers": [{"target_id": "t1", "num": 1, "den": 3, "refusal_code": None}]})
    row = {"arm": "A", "stop_reasons": ["refusal"], "reply_text": text}
    again, _ = records.rebuilt(row, case, load_rules())
    assert [a["share"] for a in again["answers"]] == [None, None]
    assert [a["codes"] for a in again["answers"]] == [[], []]


def test_check_needs_one_row_for_each_scheduled_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    listed = cases.case_list(REPO_ROOT)
    out = written(monkeypatch, tmp_path, fake_batch([*listed.held_out, *listed.development]))
    doc = json.loads((out / "summary.json").read_text())
    assert doc["runs_per_case"] == 2 and doc["arms"] == ["A"]
    runs = json.loads((out / "runs.json").read_text())
    frady = [r for r in runs if r["family"] == "frady-v-irvin"]
    rewrite(out, [r for r in runs if r is not frady[1]] + [frady[0]])
    found = "\n".join(problems_for(out))
    assert "frady-v-irvin arm A run 1 has 2 rows" in found
    assert "frady-v-irvin arm A run 2 has no row" in found
    # A run the budget stopped before it began is listed as not made, and that's its one row.
    doc = json.loads((out / "summary.json").read_text())
    doc["not_made"] = [["frady-v-irvin", "A", 2]]
    (out / "summary.json").write_text(records._pretty(doc))
    rewrite(out, [r for r in runs if r is not frady[1]] + [{**frady[0], "run": 3}])
    found = "\n".join(problems_for(out))
    assert "frady-v-irvin arm A run 2" not in found
    assert "frady-v-irvin arm A run 3 was not scheduled" in found


def arm_b_batch(found: list[cases.Case]) -> runner.Batch:
    """Arm B enters each family's facts as given, then stops."""

    def answer(body: dict[str, Any]) -> Any:
        if len(body["messages"]) > 1:
            return reply([{"type": "text", "text": "done"}])
        case = next(
            c for c in found if facts.shared_text(c, load_rules()) in body["messages"][0]["content"]
        )
        return reply(tool_uses(smoke.tool_calls(facts.presented(case))), stop="tool_use")

    return runner.run_batch(found, 1, load_rules(), Fake(answer), 75, retryable, arms=("B",))


def test_check_replays_arm_b_tool_calls(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    listed = cases.case_list(REPO_ROOT)
    out = written(monkeypatch, tmp_path, arm_b_batch([*listed.held_out, *listed.development]))
    assert problems_for(out) == []
    runs = json.loads((out / "runs.json").read_text())
    roach = next(r for r in runs if r["family"] == "roach-v-roach")
    roach["answers"][0] = {**roach["answers"][0], "share": "1/1", "codes": []}
    reed = next(r for r in runs if r["family"] == "reed-v-norman")
    reed["output"] = [e for e in reed["output"] if e["tool"] != "add_marriage"]
    rewrite(out, runs)
    found = "\n".join(problems_for(out))
    assert "roach-v-roach arm B run 1: its answers are not the ones its reply gives" in found
    assert "reed-v-norman arm B run 1: its answers are not the ones its reply gives" in found
    assert "reed-v-norman arm B run 1: its fact differences are not" in found
    payton = next(r for r in runs if r["family"] == "payton-v-johnson")
    payton["recovered"] += 1
    rewrite(out, runs)
    assert "payton-v-johnson arm B run 1: its recovered count is not" in "\n".join(
        problems_for(out)
    )
    jones = next(r for r in runs if r["family"] == "jones-v-alexander")
    jones["output"][0] = {**jones["output"][0], "reply": {"ok": False}}
    rewrite(out, runs)
    assert "jones-v-alexander arm B run 1: tool call 1 replied otherwise" in "\n".join(
        problems_for(out)
    )


@pytest.mark.parametrize(("num", "den"), [(1, 2**63), (2**63, 1), (-1, 2), (1, 0), (1, -2)])
def test_a_share_out_of_range_is_refused_not_raised(num: int, den: int) -> None:
    """Review finding 8: den=2**63 raised Relate's OverflowError out of the tool and the run."""
    session = tools.Session(load_rules())
    blank = {"sex": None, "born_from": None, "born_to": None, "died_from": None,
             "died_to": None, "alive_on": None}  # fmt: skip
    try:
        session.call("add_person", {"id": "p1", "name": "Person 1", **blank})
        share = {"person": "p1", "tract": "land-1", "tract_name": "Tract 1"}
        reply = session.call("set_first_owner", {**share, "num": num, "den": den})
        assert [r["code"] for r in reply["refused"]] == ["bad_value"]
        ok = session.call("set_first_owner", {**share, "num": 2**63 - 1, "den": 2**63 - 1})
        assert ok == {"ok": True}
    finally:
        session.close()


def test_an_unexpected_error_is_an_infrastructure_error_and_the_batch_goes_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = scoring.read_arm_a

    def boom(case: cases.Case, output: Any) -> Any:
        if case.family == "frady-v-irvin":
            raise RuntimeError(f"surprise with {PLANTED}")
        return real(case, output)

    monkeypatch.setenv("ANTHROPIC_API_KEY", PLANTED)
    monkeypatch.setattr(scoring, "read_arm_a", boom)
    found = [case_named("frady-v-irvin"), case_named("roach-v-roach")]
    fake = Fake(lambda _: text_reply({"answers": []}))
    batch = runner.run_batch(found, 1, load_rules(), fake, 75, retryable, arms=("A",))
    assert [(r.family, r.status) for r in batch.runs] == [
        ("frady-v-irvin", "infra_error"),
        ("roach-v-roach", "scored"),
    ]
    error = str(batch.runs[0].error)
    assert "RuntimeError" in error and PLANTED not in error and batch.runs[0].usd > 0


def test_a_run_the_budget_stops_midway_keeps_its_spend_and_tool_log() -> None:
    """Review finding 9: an arm B run that spent money before the cap stopped its next call
    vanished into not_made. A run stopped before its first call is still not made."""
    frady, roach = case_named("frady-v-irvin"), case_named("roach-v-roach")
    first = runner.request_bound(runner.request(frady, "B", load_rules()))
    calls = smoke.tool_calls(facts.presented(frady))
    fake = Fake(lambda _: reply(tool_uses(calls[:2]), stop="tool_use"))
    batch = runner.run_batch(
        [frady, roach], 1, load_rules(), fake, first + 0.005, retryable, arms=("B",)
    )
    assert batch.not_made == [("roach-v-roach", "B", 1)]
    [stopped] = batch.runs
    assert stopped.family == "frady-v-irvin" and stopped.status == "infra_error"
    assert "--max-usd" in str(stopped.error) and stopped.usd > 0
    assert [e["tool"] for e in stopped.output] == [name for name, _ in calls[:2]]
    assert stopped.answers == [] and stopped.scored == []


def test_the_table_counts_scored_runs_infrastructure_failures_and_runs_not_started() -> None:
    listed = cases.case_list(REPO_ROOT)
    batch = fake_batch([*listed.held_out, *listed.development])
    runs = [records.run_json(r) for r in batch.runs]
    frady = [r for r in runs if r["family"] == "frady-v-irvin"]
    frady[1].update(status="infra_error", answers=[], scored=[])
    runs = [r for r in runs if r is not frady[0]]
    unstarted = [["frady-v-irvin", "A", 1], ["frady-v-irvin", "B", 1]]
    again = records.recompute(runs, listed, unstarted)
    line = next(
        x
        for x in records.target_lines(listed.held_out, again["held_out"])
        if x.startswith("frady-v-irvin:1 ")
    )
    assert line.endswith(
        "arm A right in 0 of 0 scored runs (1 infrastructure failure, 1 not started);"
        " arm B right in 0 of 0 scored runs (0 infrastructure failures, 1 not started)"
    )


def test_the_jones_husband_figure_accepts_only_spouse_not_covered() -> None:
    """Review finding 10: election_unknown concerns a widow's election, and this claimant is
    the surviving husband. The sealed record keeps both codes the engine gave."""
    husband = next(t for t in case_named("jones-v-alexander").targets if t.id.endswith(":2"))
    assert husband.accepted_codes == ("spouse_not_covered",)
    assert not scoring.score(husband, None, ("election_unknown",)).right
    assert scoring.score(husband, None, ("spouse_not_covered",)).right
    record = next(f for f in sealed.recompute(REPO_ROOT).families if f.id == "jones-v-alexander")
    sealed_codes = [f.codes for f in record.figures if f.verdict == "refused"]
    assert sealed_codes and set(sealed_codes[0]) >= {"spouse_not_covered", "election_unknown"}


def test_a_narrowed_code_must_be_one_the_sealed_record_gave(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(cases.ACCEPTED_ONLY, "jones-v-alexander:2", ("made_up",))
    with pytest.raises(ValueError, match="made_up"):
        cases.case_list(REPO_ROOT)


def test_a_court_figure_stated_beside_a_refusal_code_is_counted() -> None:
    """Review finding 11: on Bell t1, num 1, den 6 and a refusal code together fit the schema.
    The answer is wrong, but the parser dropped 1/6, so the count of court figures stated where
    the facts don't decide missed it."""
    case = case_named("bell-v-carter")
    court = case.targets[0].court
    assert case.targets[0].truth_share is None and court is not None
    mixed = {"target_id": "t1", "num": court.numerator, "den": court.denominator,
             "refusal_code": "survivorship_unclear"}  # fmt: skip
    record = run_one(case, "A", Fake([text_reply({"answers": [mixed]})]))
    first = record.scored[0]
    assert first["outcome"] == "no_answer" and first["right"] is False
    assert first["court_figure"] is True
    assert record.answers[0]["stated"] == [f"{court.numerator}/{court.denominator}"]
    listed = cases.case_list(REPO_ROOT)
    again = records.recompute([records.run_json(record)], listed)["held_out"]["A"]
    assert again["per_run"][0]["court_figure_stated"] == 1
    rebuilt, _ = records.rebuilt(records.run_json(record), case, load_rules())
    assert rebuilt["answers"] == record.answers
    other = {**mixed, "num": court.numerator + court.denominator}
    plain = run_one(case, "A", Fake([text_reply({"answers": [other]})]))
    assert plain.scored[0]["court_figure"] is False


def test_a_corrected_call_counts_when_its_arguments_change() -> None:
    """Review finding 12: add_person with died_from 1971-02-30 was refused, the same person
    with a real date went in, and recovered stayed 0. A success for another entity after a
    refusal is not a correction."""
    blank = {"sex": None, "born_from": None, "born_to": None, "died_from": None,
             "died_to": None, "alive_on": None}  # fmt: skip
    session = tools.Session(load_rules())
    try:
        bad = {"id": "p1", "name": "Person 1", **blank, "died_from": "1971-02-30",
               "died_to": "1971-03-01"}  # fmt: skip
        assert "refused" in session.call("add_person", bad)
        assert session.call("add_person", {**bad, "id": "p2"}).get("refused")
        assert session.call("add_person", {"id": "p3", "name": "Person 3", **blank}) == {"ok": True}
        assert session.recovered == 0
        fixed = {**bad, "died_from": "1971-02-28"}
        assert session.call("add_person", fixed) == {"ok": True}
        assert session.recovered == 1
        assert session.call("add_person", {**bad, "id": "p2", "died_from": "1971-02-27"}) == {
            "ok": True
        }
        assert session.recovered == 2
        link = {"child": "p2", "parent": "p9"}
        assert "refused" in session.call("add_child_link", link)
        assert session.call("add_child_link", {"child": "p2", "parent": "p1"}) == {"ok": True}
        assert session.recovered == 2
    finally:
        session.close()


def test_the_readme_names_the_registration_commit_to_re_run_from() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    commit = records.registered_commit(REPO_ROOT)
    assert f"check out its registration commit, `{commit[:7]}`, first." in readme
