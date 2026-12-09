"""Hand-worked statute examples. These records describe no actual family or court case."""

from __future__ import annotations

import json
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from everyheir import cli
from everyheir.court_check import settle_listed
from everyheir.engine import Refusal, Settlement
from everyheir.families import FamilyError
from everyheir.rules import REPO_ROOT
from everyheir.states.families import build_partition, by_state, check_state_facts, load_family
from everyheir.states.rules import RuleBook, load_rules

EXAMPLES = json.loads((REPO_ROOT / "vectors/states.json").read_text())["examples"]


@pytest.fixture(scope="module")
def book() -> RuleBook:
    return load_rules()


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda case: case["id"])
def test_hand_worked_state_holdings(example: dict[str, Any], book: RuleBook) -> None:
    raw = example["family"]
    check_state_facts(raw)
    assert set(example["expected"]) == {h["tract"] for h in raw["holdings"]}
    for state, holdings in by_state(raw).items():
        with closing(build_partition(raw, state, book, True)) as graph:
            results = settle_listed({**raw, "holdings": holdings}, graph.settle)
            assert results
            for holding in holdings:
                tract = holding["tract"]
                expected = example["expected"][tract]
                if "refusal" in expected:
                    refusal = results[-1][1]
                    assert isinstance(refusal, Refusal)
                    assert [r.code for r in refusal.reasons] == [expected["refusal"]]
                    assert not graph.query("MATCH ()-[s:PASSED_TO]->() RETURN s")
                    continue
                assert all(isinstance(s, Settlement) for _, s in results)
                for _, settlement in results:
                    assert isinstance(settlement, Settlement)
                    era = book.era(settlement.era_id)
                    if state in {"GA", "FL", "NY"}:
                        assert settlement.person_checked
                    else:
                        assert settlement.person_checked == era.person_checked
                    for share in settlement.shares:
                        quote = next(q for q in era.quotes if q.id == share.quote_id)
                        assert share.quote_text == quote.text and quote.text
                        assert share.source_url == quote.url and quote.url.startswith("https://")
                if "quote_ids" in expected:
                    settlement = results[-1][1]
                    assert isinstance(settlement, Settlement)
                    assert {s.heir: s.quote_id for s in settlement.shares} == expected["quote_ids"]
                labels = graph.query(
                    "MATCH (t:Tract) MATCH ()-[p:PASSED_TO]->() "
                    "RETURN DISTINCT t.state AS tract, p.jurisdiction AS share"
                )
                assert labels == [{"tract": state, "share": state}]
                held = graph.holdings(tract, date.fromisoformat(example["as_of"]))
                assert not held.unclear
                assert {h.owner: Fraction(h.num, h.den) for h in held.owners} == {
                    owner: Fraction(share) for owner, share in expected["owners"].items()
                }


@pytest.mark.parametrize("state", ["FL", "NY", "NC", "SC", "TX", "VA", "AL"])
def test_machine_check_alone_keeps_release_closed(book: RuleBook, state: str) -> None:
    raw = next(e["family"] for e in EXAMPLES if e["id"] == "ny-spouse-only")
    raw = {**raw, "holdings": [{**raw["holdings"][0], "state": state}]}
    [era] = book.eras_for(state)
    # Put the death inside this state's era, so the only thing the release path can stop on
    # is the person check (North Carolina's and South Carolina's eras start in 2025).
    died = max(date(2024, 6, 1), era.start + timedelta(days=30))
    raw = {
        **raw,
        "people": [
            {**p, "died": died.isoformat()}
            if p["id"] == "owner"
            else {**p, "alive_on": (died + timedelta(days=214)).isoformat()}
            if "alive_on" in p
            else p
            for p in raw["people"]
        ],
    }
    assert era.verified, era.problems
    assert era.person_checked
    # The same era with its recorded check taken away: the release path refuses it.
    unchecked = replace(
        book,
        state_eras={
            code: tuple(replace(e, person_checked=False) for e in eras)
            for code, eras in book.state_eras.items()
        },
    )
    with closing(build_partition(raw, state, unchecked, development=False)) as graph:
        result = graph.settle("owner")
        assert isinstance(result, Refusal) and result.has_code("not_person_checked")
        assert not graph.query("MATCH ()-[p:PASSED_TO]->() RETURN p")
    # With the recorded check, the release path no longer stops on the check. (Florida still
    # stops this sample for its own reason: the record doesn't say if the land was a homestead.)
    with closing(build_partition(raw, state, book, development=False)) as graph:
        result = graph.settle("owner")
        assert not (isinstance(result, Refusal) and result.has_code("not_person_checked"))


@pytest.mark.parametrize("example_id", ["nc-spouse-one-line"])
def test_new_state_release_gate(book: RuleBook, example_id: str) -> None:
    raw = next(e["family"] for e in EXAMPLES if e["id"] == example_id)
    (state,) = by_state(raw)
    (era,) = book.eras_for(state)
    assert era.verified, era.problems
    with closing(build_partition(raw, state, book, development=False)) as graph:
        result = graph.settle("owner")
        if era.person_checked:
            assert isinstance(result, Settlement)
        else:
            assert isinstance(result, Refusal) and result.has_code("not_person_checked")
            assert not graph.query("MATCH ()-[p:PASSED_TO]->() RETURN p")


def test_refusal_in_florida_preserves_georgia_cli_answer(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert (
        cli.main(
            [
                "holdings",
                "--worked-example",
                "fl-homestead",
                "--development",
                "--asof",
                "2024-12-31",
            ]
        )
        == cli.EXIT_DEATH_UNSETTLED
    )
    out = capsys.readouterr().out
    assert "Worked example: fl-homestead" in out and "Not legal advice." in out
    assert "Florida (FL): fl-tract" in out and "fl_homestead:" in out
    assert "Georgia (GA): ga-tract" in out and "owners on 2024-12-31" in out
    assert "1/2" in out and "ga-ocga-53-2-1-2022" in out


def test_development_cli_shows_state_source_and_marker(capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        cli.main(
            [
                "holdings",
                "--worked-example",
                "ny-spouse-only",
                "--development",
                "--asof",
                "2024-12-31",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "New York (NY): ny-tract" in out and "no recorded check yet" not in out
    assert "1/1" in out and "the whole to the spouse" in out
    assert "nysenate.gov/legislation/laws/EPT/4-1.1" in out


def test_state_family_validation(tmp_path: Path) -> None:
    # Use the original facts unchanged for this schema check. Never settle a historical
    # Georgia court family under another state's law as an example.
    path = REPO_ROOT / "families" / "reed-v-norman.json"
    raw = json.loads(path.read_text())
    copy = tmp_path / path.name
    invalid_states: list[object] = ["XX", None, [], "Florida"]
    for bad in invalid_states:
        raw["holdings"][0]["state"] = bad
        copy.write_text(json.dumps(raw))
        with pytest.raises(FamilyError, match="state must be"):
            load_family(copy)
    raw["holdings"][0]["state"] = "GA"
    copy.write_text(json.dumps(raw))
    assert by_state(load_family(copy)) == {"GA": raw["holdings"]}
    h = raw["holdings"][0]
    with pytest.raises(FamilyError, match="disagree"):
        check_state_facts({**raw, "holdings": [h, {**h, "state": "NY"}]})
    with pytest.raises(FamilyError, match="conflicting homestead"):
        check_state_facts(
            {
                **raw,
                "holdings": [
                    {**h, "state": "FL", "homestead": {h["person"]: value}}
                    for value in (False, True)
                ],
            }
        )


def test_south_carolina_cli_settles_with_its_recorded_check(
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = ["holdings", "--worked-example", "sc-spouse-only", "--asof", "2026-12-01"]
    assert cli.main(args) == cli.EXIT_OWNERS
    release = capsys.readouterr().out
    assert "not_person_checked" not in release and "mode: release" in release

    assert cli.main([*args, "--development"]) == cli.EXIT_OWNERS
    development = capsys.readouterr().out
    assert "South Carolina (SC): sc-tract" in development
    assert "1/1" in development and "no recorded check yet" not in development
    assert "scstatehouse.gov/code/t62c002" in development and "Not legal advice." in development


def test_texas_cli_settles_with_its_recorded_check(
    book: RuleBook, capsys: pytest.CaptureFixture[str]
) -> None:
    (era,) = book.eras_for("TX")
    assert era.verified, era.problems
    assert era.person_checked
    args = ["holdings", "--worked-example", "tx-branch-representation", "--asof", "2026-12-01"]
    assert cli.main(args) == cli.EXIT_OWNERS
    release = capsys.readouterr().out
    assert "not_person_checked" not in release and "mode: release" in release

    assert cli.main([*args, "--development"]) == cli.EXIT_OWNERS
    development = capsys.readouterr().out
    assert "Worked example: tx-branch-representation" in development
    assert "Texas (TX): tx-tract" in development and "no recorded check yet" not in development
    assert "1/3" in development and "1/6" in development
    assert "§ 201.101(a)" in development and "§ 201.101(b)" in development
    assert "statutes.capitol.texas.gov/docviewer/" in development
    assert "Not legal advice." in development


def test_virginia_cli_settles_with_its_recorded_check(
    book: RuleBook, capsys: pytest.CaptureFixture[str]
) -> None:
    (era,) = book.eras_for("VA")
    assert era.verified, era.problems
    assert era.person_checked
    args = ["holdings", "--worked-example", "va-mixed-children", "--asof", "2026-12-01"]
    assert cli.main(args) == cli.EXIT_OWNERS
    release = capsys.readouterr().out
    assert "not_person_checked" not in release and "mode: release" in release

    assert cli.main([*args, "--development"]) == cli.EXIT_OWNERS
    development = capsys.readouterr().out
    assert "Worked example: va-mixed-children" in development
    assert "Virginia (VA): va-tract" in development and "no recorded check yet" not in development
    assert "1/3" in development and "§ 64.2-202(A)" in development
    assert "law.lis.virginia.gov/vacode/title64.2/chapter2/section64.2-200/" in development
    assert "Not legal advice." in development


def test_alabama_cli_settles_with_its_recorded_check(
    book: RuleBook, capsys: pytest.CaptureFixture[str]
) -> None:
    (era,) = book.eras_for("AL")
    assert era.verified, era.problems
    assert era.person_checked
    args = ["holdings", "--worked-example", "al-spouse-and-nonshared-issue", "--asof", "2026-12-01"]
    assert cli.main(args) == cli.EXIT_OWNERS
    release = capsys.readouterr().out
    assert "not_person_checked" not in release and "mode: release" in release

    assert cli.main([*args, "--development"]) == cli.EXIT_OWNERS
    development = capsys.readouterr().out
    assert "Worked example: al-spouse-and-nonshared-issue" in development
    assert "Alabama (AL): al-tract" in development and "no recorded check yet" not in development
    assert "1/2" in development and "1/4" in development
    assert "(4) If there are surviving issue" in development
    assert "(1) To the issue of the decedent" in development
    assert "§ 43-8-45" in development
    official = "https://alison.legislature.state.al.us/code-of-alabama?section="
    assert official + "43-8-41" in development and official + "43-8-42" in development
    assert "Not legal advice." in development
