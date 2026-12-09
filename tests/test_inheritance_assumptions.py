"""Facts the engine can't see are said out loud.

A family has no field for an adoption, a birth outside the marriage, a parent's killer or a
later deed, and each one can change who inherits. So settle states, for every child link a
share passes through, that the child is treated as able to inherit from that parent, and every
holdings read states that no sale or gift by an heir is recorded. On the from-empty path the
client asks the one question before each child link and refuses with inheritance_unconfirmed
when the answer isn't yes. The people here are role names, test fixtures, not evidence.
"""

from __future__ import annotations

import json
from datetime import date

import pytest

from everyheir import cli, refusals
from everyheir.engine import DEEDS_NOT_READ, Graph, Settlement, link_assumption
from everyheir.rules import REPO_ROOT

LATER = date(2030, 1, 1)
DIED = (date(2010, 5, 1), date(2010, 5, 1))
EARLIER = (date(2004, 2, 1), date(2004, 2, 1))
QUESTION = (
    "a birth child able to inherit from {parent}: not adopted out, not born outside the"
    " marriage without proof, not the parent's killer"
)


def family() -> Graph:
    """A spouse, a living child, a predeceased child with a child, and a predeceased child
    with no issue."""
    g = Graph.new()
    g.add_person("x", "decedent", died=DIED, sex="M")
    g.add_holding("x", "t", "the home place", 1, 1)
    g.add_person("s", "spouse", alive_on=LATER, sex="F")
    g.add_marriage("x", "s")
    g.add_person("c1", "child 1", alive_on=LATER)
    g.add_person("c2", "child 2", died=EARLIER)
    g.add_person("c3", "child 3", died=EARLIER)
    g.add_person("g1", "grandchild 1", alive_on=LATER)
    for child, parent in (("c1", "x"), ("c2", "x"), ("c3", "x"), ("g1", "c2")):
        g.add_child(child, parent)
    return g


def test_settle_states_every_child_link_a_share_passes_through() -> None:
    result = family().settle("x")
    assert isinstance(result, Settlement), result
    assert {s.heir: f"{s.num}/{s.den}" for s in result.shares} == {
        "s": "1/3",
        "c1": "1/3",
        "g1": "1/3",
    }
    links = [a for a in result.assumptions if "able to inherit from" in a]
    assert links == [
        "child 1 is treated as a birth child able to inherit from decedent: not adopted out,"
        " not born outside the marriage without proof, not the parent's killer, as entered.",
        "grandchild 1 is treated as a birth child able to inherit from child 2: not adopted"
        " out, not born outside the marriage without proof, not the parent's killer, as entered.",
        "child 2 is treated as a birth child able to inherit from decedent: not adopted out,"
        " not born outside the marriage without proof, not the parent's killer, as entered.",
    ]
    # The marriage line stays first. A child with no issue who died first carries no share.
    assert (
        result.assumptions[0] == "spouse is treated as married to decedent at the death, as entered"
    )
    assert not any(a.startswith("child 3 ") for a in result.assumptions)
    assert link_assumption("child 1", "decedent") == links[0]


def test_every_holdings_read_says_deeds_are_not_read() -> None:
    g = family()
    assert isinstance(g.settle("x"), Settlement)
    for on in (date(2009, 1, 1), date(2011, 1, 1)):
        assert g.holdings("t", on).assumptions == (DEEDS_NOT_READ,)
    assert DEEDS_NOT_READ == "no sale or gift by an heir is recorded, and deeds are not read"


def test_the_client_code_is_listed_for_entry_and_the_engine_never_raises_it() -> None:
    rows = {r["code"]: r for r in refusals.table()}
    row = rows["inheritance_unconfirmed"]
    assert row["when"] == ["entry"]
    assert "adopted" in row["fix"] and "killer" in row["fix"]
    assert "inheritance_unconfirmed" not in refusals.engine_codes()
    committed = json.loads((REPO_ROOT / refusals.OUTPUT).read_text(encoding="utf-8"))
    assert row in committed["refusals"]
    # No court family's result carries it: those families come from opinions, not the form.
    for name in ("check-opinions-release.json", "check-opinions-development.json"):
        assert "inheritance_unconfirmed" not in (REPO_ROOT / "results" / name).read_text(
            encoding="utf-8"
        )


NOT_ELIGIBLE = {
    "code": "child_not_eligible",
    "when": ["entry"],
    "reason": "You answered No, so this child isn't counted in the shares.",
    "fix": "Remove this child's row to work out the shares without them, or answer Yes if they"
    " can inherit from this parent.",
}


def test_a_definite_no_has_its_own_entry_card_apart_from_unknown() -> None:
    """A No leaves the child out of the shares. An unknown answer stops the work. The apps show
    each its own card, so the two read differently."""
    rows = {r["code"]: r for r in refusals.table()}
    assert rows["child_not_eligible"] == NOT_ELIGIBLE
    assert "child_not_eligible" not in refusals.engine_codes()
    assert rows["inheritance_unconfirmed"]["reason"] != NOT_ELIGIBLE["reason"]
    committed = json.loads((REPO_ROOT / refusals.OUTPUT).read_text(encoding="utf-8"))
    assert NOT_ELIGIBLE in committed["refusals"]


def test_the_format_page_gives_no_and_unknown_their_own_outcomes() -> None:
    page = (REPO_ROOT / "docs" / "family-format.md").read_text(encoding="utf-8")
    section = page.split("## Start your own family from the rules-only store", 1)[1]
    step = section.split("### Before each child link (required)", 1)[1].split("\n### ", 1)[0]
    step = " ".join(step.split())
    assert (
        "If the answer is no, the client doesn't call `add_child` for that link, so no share"
        " passes to the child through that parent." in step
    )
    assert "`child_not_eligible`" in step
    assert (
        "If the person doesn't know, or doesn't answer, the client stops with"
        " `inheritance_unconfirmed`" in step
    )


def test_the_format_page_makes_the_question_a_required_client_step() -> None:
    page = (REPO_ROOT / "docs" / "family-format.md").read_text(encoding="utf-8")
    section = page.split("## Start your own family from the rules-only store", 1)[1]
    step = section.split("### Before each child link (required)", 1)[1].split("\n### ", 1)[0]
    assert "`inheritance_unconfirmed`" in step and "`add_child`" in step
    assert QUESTION.format(parent="<parent>") in step


def test_the_readme_names_year_s_support_as_a_limit() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    limits = readme.split("## Limits", 1)[1]
    assert "year's support" in limits.lower()


def test_the_holdings_command_prints_the_deeds_line_for_each_tract(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["holdings", "--family", "reed-v-norman", "--asof", "1920-12-31"]) == 0
    out = capsys.readouterr().out
    tracts = out.count(", owners on 1920-12-31:")
    assert tracts >= 1
    assert out.count(f"  assumed: {DEEDS_NOT_READ}\n") == tracts


MOTHER = (
    'The eligibility question\'s words, "not born outside the marriage without proof", can lead'
    " a family to answer no for a child born outside the marriage who's linked to the mother,"
    " though Georgia lets that child inherit from the mother. That rule, from HB 327"
    " (2025, effective July 1, 2025), is quoted but isn't applied, and its text for earlier"
    " deaths isn't encoded."
)


def test_the_mother_link_over_refusal_is_stated_in_both_docs() -> None:
    """The question refuses more than the law does for a mother link. That's safe, never a wrong
    fraction, but both the format page and the README Limits say so."""
    page = (REPO_ROOT / "docs" / "family-format.md").read_text(encoding="utf-8")
    step = page.split("### Before each child link (required)", 1)[1].split("\n### ", 1)[0]
    limits = (REPO_ROOT / "README.md").read_text(encoding="utf-8").split("## Limits", 1)[1]
    for text in (step, limits):
        assert MOTHER in " ".join(text.split())


def test_the_mother_rule_is_quoted_from_2022_only_and_not_applied() -> None:
    """What MOTHER says about the rules file: the clause is quoted in the HB 327 era alone, which
    starts on July 1, 2022, and rules/coverage.json records it as not applied."""
    rules = json.loads((REPO_ROOT / "rules" / "georgia.json").read_text(encoding="utf-8"))
    quoting = [
        era
        for era in rules["eras"]
        if any("out of wedlock may inherit in the same manner" in q["text"] for q in era["quotes"])
    ]
    assert [(era["id"], era["from"]) for era in quoting] == [("ga-ocga-53-2-1-2022", "2022-07-01")]
    coverage = json.loads((REPO_ROOT / "rules" / "coverage.json").read_text(encoding="utf-8"))
    assert coverage["ga-ocga-53-2-1-2022/hb327-mother-side"]["status"] == "not_applied"
