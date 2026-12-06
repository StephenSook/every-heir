"""A refusal that one statute decides carries that statute: its era, its quote and the one
sentence of the quote the refusal turns on (engine.REFUSAL_LAW). Every other refusal carries
none, so no refusal points at a statute that doesn't decide it."""

from __future__ import annotations

import json
from datetime import date

import pytest

from everyheir.engine import REFUSAL_LAW, Graph, Law, Reason, Refusal, refusal_law
from everyheir.export import code_quotes
from everyheir.rules import REPO_ROOT, RuleEra, load_rules
from test_engine_election import widow_family

BOOK = load_rules()
ERA = {era.id: era for era in BOOK.eras}
ALIVE = date(2030, 1, 1)


def reasons(result: object) -> dict[str, Law | None]:
    assert isinstance(result, Refusal), result
    return {r.code: r.law for r in result.reasons}


@pytest.mark.parametrize("era", BOOK.eras, ids=lambda e: e.id)
@pytest.mark.parametrize("code", sorted(REFUSAL_LAW))
def test_each_law_is_one_sentence_of_the_eras_own_quote(era: RuleEra, code: str) -> None:
    law = refusal_law(era, code)
    if law is None:
        return
    ids, phrase = REFUSAL_LAW[code]
    assert law.era_id == era.id
    assert law.quote in era.quotes and law.quote.id in ids
    assert phrase in law.sentence
    assert law.sentence in law.quote.reading_text
    assert law.quote.reading_text.count(phrase) == 1


def test_every_era_that_can_refuse_these_codes_quotes_their_law() -> None:
    for era in BOOK.eras:
        if era.spouse is not None and era.spouse.requires_election:
            assert refusal_law(era, "election_unknown") is not None, era.id
        if era.spouse is not None and era.spouse.unsettled_line_counts:
            assert refusal_law(era, "shares_count_unsettled") is not None, era.id
    after_born = [e.id for e in BOOK.eras if refusal_law(e, "posthumous_child")]
    assert after_born == ["ga-ocga-53-2-1", "ga-ocga-53-2-1-2022"]


def test_an_unknown_election_quotes_the_dower_sentence_of_the_1863_code() -> None:
    law = refusal_law(ERA["ga-1863-widow-elects"], "election_unknown")
    assert law is not None
    assert law.quote.cite == "Code of 1863 § 2452(3)"
    assert law.sentence == (
        "If the wife elects to take Her dower, she has no farther interest in the realty."
    )


def test_the_share_count_quotes_the_clause_that_counts_the_shares() -> None:
    law = refusal_law(ERA["ga-1982-ocga-53-4-2"], "shares_count_unsettled")
    assert law is not None
    assert law.quote.id == "five-shares"
    law = refusal_law(ERA["ga-1985-ocga-53-4-2"], "shares_count_unsettled")
    assert law is not None
    assert "unless the shares exceed four in number" in law.sentence


@pytest.mark.parametrize("code", ["spouse_not_covered", "survivorship_unclear", "no_era"])
def test_a_code_no_single_statute_decides_carries_no_law(code: str) -> None:
    assert all(refusal_law(era, code) is None for era in BOOK.eras)


def test_a_widow_only_rule_carries_no_law_for_a_surviving_husband() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1896, 5, 1), date(1896, 5, 1)), sex="F")
    g.add_person("s", "spouse", alive_on=date(1900, 1, 1), sex="M")
    g.add_marriage("x", "s")
    for i in (1, 2):
        g.add_person(f"c{i}", f"child {i}", alive_on=date(1900, 1, 1))
        g.add_child(f"c{i}", "x")
    # The 1863 rule quotes a widow's election; a surviving husband has none for it to decide.
    assert reasons(g.settle("x")) == {"spouse_not_covered": None, "election_unknown": None}


def test_a_stand_in_era_with_no_quotes_refuses_with_no_law() -> None:
    assert reasons(widow_family(3, election=None).settle("x")) == {"election_unknown": None}


def test_a_posthumous_child_outside_the_quoted_terms_carries_the_after_born_rule() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(2012, 6, 1), date(2012, 6, 1)), sex="M")
    g.add_person("c1", "child 1", born=(date(2013, 6, 1), date(2013, 6, 1)), alive_on=ALIVE)
    g.add_child("c1", "x")
    law = reasons(g.settle("x"))["posthumous_child"]
    assert law is not None
    assert (law.quote.id, law.quote.cite) == ("after-born-children", "O.C.G.A. 53-2-1(b)(1)")


def test_a_posthumous_child_before_any_after_born_rule_carries_no_law() -> None:
    g = Graph.new()
    g.add_person("x", "decedent", died=(date(1990, 5, 1), date(1990, 5, 1)), sex="M")
    g.add_person("c1", "child 1", alive_on=ALIVE)
    g.add_child("c1", "x")
    g.add_person("c2", "child 2", born=(date(1990, 9, 1), date(1990, 9, 1)), alive_on=ALIVE)
    g.add_child("c2", "x")
    assert reasons(g.settle("x")) == {"posthumous_child": None}


def test_the_export_points_each_refused_code_at_its_law() -> None:
    doc = json.loads((REPO_ROOT / "data/export/brittain-bros-v-davis.json").read_text())
    (death,) = [d for d in doc["deaths"] if d["codes"] == ["election_unknown"]]
    sentence = "If the wife elects to take Her dower, she has no farther interest in the realty."
    assert death["code_quotes"] == [
        {"era": "ga-1863-widow-elects", "quote_id": "spouse-and-descendants", "sentence": sentence}
    ]
    (row,) = doc["refusal_quotes"]
    assert (row["era"], row["id"], row["cite"]) == (
        "ga-1863-widow-elects",
        "spouse-and-descendants",
        "Code of 1863 § 2452(3)",
    )
    assert sentence in row["reading_text"] and row["url"].startswith("https://")

    # Jones v. Alexander's refused death has a surviving husband under the widow-only 1863 rule.
    jones = json.loads((REPO_ROOT / "data/export/jones-v-alexander.json").read_text())
    (death,) = [d for d in jones["deaths"] if "election_unknown" in d["codes"]]
    assert death["codes"] == ["spouse_not_covered", "election_unknown"]
    assert "code_quotes" not in death and "refusal_quotes" not in jones


def test_code_quotes_line_up_with_the_codes() -> None:
    era = ERA["ga-ocga-53-2-1"]
    law = refusal_law(era, "posthumous_child")
    assert law is not None
    refusal = Refusal(
        "x",
        (
            Reason("survivorship_unclear", "a"),
            Reason("posthumous_child", "b", law),
            Reason("birth_unclear", "c"),
        ),
    )
    assert code_quotes(refusal) == [
        None,
        {"era": era.id, "quote_id": "after-born-children", "sentence": law.sentence},
        None,
    ]
    assert code_quotes(Refusal("x", (Reason("survivorship_unclear", "a"),))) is None


def test_an_export_with_no_quoted_refusal_carries_neither_key() -> None:
    doc = json.loads((REPO_ROOT / "data/export/bell-v-carter.json").read_text())
    assert "refusal_quotes" not in doc
    assert all("code_quotes" not in d for d in doc["deaths"])


def test_the_holdings_command_prints_the_law_under_the_refused_code(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from everyheir import cli

    assert cli.main(["holdings", "--family", "brittain-bros-v-davis", "--asof", "1930-01-01"]) == 1
    lines = capsys.readouterr().out.splitlines()
    at = lines.index(
        "    election_unknown: the record does not say whether the widow of J. W. Davis took"
        " dower or a child's part"
    )
    assert lines[at + 1 : at + 3] == [
        '      the law it turns on, Code of 1863 § 2452(3): "If the wife elects to take Her'
        ' dower, she has no farther interest in the realty."',
        "      https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt",
    ]


def test_the_what_if_command_prints_the_law_under_the_refused_code(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from everyheir import cli

    args = ["what-if", "--family", "brittain-bros-v-davis", "--death", "jw-davis"]
    cli.main([*args, "--era", "ga-1863-widow-elects"])
    lines = capsys.readouterr().out.splitlines()
    at = next(i for i, line in enumerate(lines) if "jw-davis: election_unknown:" in line)
    assert lines[at + 1] == (
        'hypothetical: the law it turns on, Code of 1863 § 2452(3): "If the wife elects to take'
        ' Her dower, she has no farther interest in the realty."'
        " https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt"
    )
