"""The court check: replay each family, compare with the opinion's figures, and do the same
with the keyless equal-split baseline.

The held-out tests build a copy of the repo's rules, sources and a family in a temporary folder,
so the sealing rules (committed hash first, answers compared only when the hash matches, a
comparison is blind only when the engine and rules are unchanged since the sealed replay) are
tested without touching the repo's own families folder.
"""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
from dataclasses import replace
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from everyheir import court_check as cc
from everyheir.engine import BASELINE_BOOK, Graph, Refusal, Settlement
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

REED = REPO_ROOT / "families" / "reed-v-norman.json"
DIED = (date(1920, 3, 1), date(1920, 3, 1))
ALIVE = date(1925, 1, 1)


def reed() -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(REED.read_text(encoding="utf-8"))
    return raw


def baseline_shares(result: Settlement | Refusal) -> dict[str, Fraction]:
    assert isinstance(result, Settlement), result
    return {s.heir: Fraction(s.num, s.den) for s in result.shares}


def three_generations() -> Graph:
    """x leaves a widow, a living son, and two grandchildren by a son who died first."""
    g = Graph.new(book=BASELINE_BOOK)
    g.add_person("x", "decedent", died=DIED, sex="M", spouse_election="child_part")
    g.add_person("s", "widow", alive_on=ALIVE, sex="F")
    g.add_marriage("x", "s")
    g.add_person("c1", "living son", alive_on=ALIVE)
    g.add_person("c2", "son who died first", died=(date(1910, 1, 1), date(1910, 1, 1)))
    g.add_person("g1", "grandchild 1", alive_on=ALIVE)
    g.add_person("g2", "grandchild 2", alive_on=ALIVE)
    for child, parent in (("c1", "x"), ("c2", "x"), ("g1", "c2"), ("g2", "c2")):
        g.add_child(child, parent)
    return g


def test_the_baseline_splits_equally_among_living_descendants_and_gives_the_widow_nothing() -> None:
    got = baseline_shares(three_generations().settle_baseline("x"))
    assert got == {"c1": Fraction(1, 3), "g1": Fraction(1, 3), "g2": Fraction(1, 3)}


def test_the_baseline_refuses_when_a_descendants_survival_is_unclear() -> None:
    g = three_generations()
    g.add_person("c3", "son with no dates", died=None)
    g.add_child("c3", "x")
    result = g.settle_baseline("x")
    assert isinstance(result, Refusal)
    assert {r.code for r in result.reasons} == {"survivorship_unclear"}


def test_the_baseline_refuses_when_no_descendant_is_living() -> None:
    g = Graph.new(book=BASELINE_BOOK)
    g.add_person("x", "decedent", died=DIED)
    result = g.settle_baseline("x")
    assert isinstance(result, Refusal)
    assert {r.code for r in result.reasons} == {"no_living_descendants"}


def test_the_baseline_gives_one_share_to_a_descendant_reached_two_ways() -> None:
    g = Graph.new(book=BASELINE_BOOK)
    g.add_person("x", "decedent", died=DIED)
    g.add_person("a", "child a", died=(date(1910, 1, 1), date(1910, 1, 1)))
    g.add_person("b", "child b", died=(date(1911, 1, 1), date(1911, 1, 1)))
    g.add_person("d", "grandchild of both", alive_on=ALIVE)
    g.add_person("e", "living child", alive_on=ALIVE)
    for child, parent in (("a", "x"), ("b", "x"), ("d", "a"), ("d", "b"), ("e", "x")):
        g.add_child(child, parent)
    assert baseline_shares(g.settle_baseline("x")) == {"d": Fraction(1, 2), "e": Fraction(1, 2)}


def test_reed_matches_every_decided_figure_in_development() -> None:
    check = cc.check_family(reed(), load_rules(), development=True)
    decided = [f for f in check.figures if f.figure_kind in cc.DECIDED]
    assert decided
    assert all(f.verdict == "matched" for f in decided), decided
    assert check.verdict == "matched"


def test_reed_equal_split_gives_the_whole_tract_to_the_one_son_of_the_husband() -> None:
    check = cc.check_family(reed(), load_rules(), development=True)
    jc = next(f for f in check.figures if f.owners == ("jc-reed",))
    assert jc.baseline == Fraction(1, 1)
    assert jc.baseline_verdict == "mismatched"
    total = next(f for f in check.figures if f.figure_kind == "court")
    assert total.baseline == 0


def unchecked(book: RuleBook, era_id: str = "ga-1863-widow-elects") -> RuleBook:
    """The rule book with one era's person check taken away, for tests of the release gate."""
    eras = tuple(
        replace(e, person_checked=False, person_problems=("no person check, for this test",))
        if e.id == era_id
        else e
        for e in book.eras
    )
    return replace(book, eras=eras)


def test_reed_matches_on_release_now_a_person_has_checked_its_era() -> None:
    check = cc.check_family(reed(), load_rules(), development=False)
    assert all(d.settled for d in check.deaths)
    assert check.verdict == "matched"


def test_reed_is_refused_on_release_while_no_person_has_checked_its_era() -> None:
    check = cc.check_family(reed(), unchecked(load_rules()), development=False)
    assert check.deaths[0].codes == ("not_person_checked",)
    assert all(f.verdict == "refused" for f in check.figures)
    assert check.verdict == "refused"


def test_a_refused_death_stops_the_replay_of_every_later_death() -> None:
    raw = reed()
    husband = next(p for p in raw["people"] if p["id"] == "jj-reed")
    husband["spouse_election"] = None
    del husband["evidence"]["spouse_election"]
    check = cc.check_family(raw, load_rules(), development=True)
    assert check.deaths[0].codes == ("election_unknown",)
    assert check.deaths[1].codes == ("earlier_death_refused",)
    assert all("election_unknown" in f.codes for f in check.figures)


def test_a_left_open_figure_counts_apart_and_records_what_the_engine_did() -> None:
    raw = reed()
    raw["expected"].append(
        {
            "death": "jj-reed",
            "figure_kind": "left_open",
            "quote": raw["expected"][0]["quote"],
        }
    )
    check = cc.check_family(raw, unchecked(load_rules()), development=False)
    left = check.figures[-1]
    assert left.verdict == "left_open"
    assert left.codes == ("not_person_checked",)
    assert left.engine_settled is False


def test_summary_counts_decided_figures_and_families_per_set() -> None:
    checks = [cc.check_family(reed(), load_rules(), development=True)]
    summary = cc.summarize(checks, "development")
    assert summary.families_matched == 1
    assert summary.decided_matched == summary.decided_total
    assert summary.baseline_matched == 0


# Held-out sealing.


def held_out_root(tmp_path: Path) -> tuple[Path, dict[str, Any], list[dict[str, Any]]]:
    for folder in ("rules", "sources", "cypher"):
        shutil.copytree(REPO_ROOT / folder, tmp_path / folder)
    # This fixture seals a new family under the current rules in its own copy.
    shutil.copyfile(tmp_path / cc.CURRENT, tmp_path / cc.FROZEN)
    (tmp_path / "families").mkdir()
    raw = reed()
    answers = copy.deepcopy(raw.pop("expected"))
    raw["id"] = "reed-held-out"
    raw["set"] = "held-out"
    raw["seen_before_freeze"] = False
    raw["rules_sha256_at_encoding"] = load_rules(tmp_path).sha256
    path = tmp_path / "families" / "reed-held-out.json"
    path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return tmp_path, raw, answers


def seal(root: Path, answers: list[dict[str, Any]]) -> bytes:
    body = json.dumps({"families": {"reed-held-out": answers}}, indent=2).encode("utf-8")
    digest = hashlib.sha256(body).hexdigest()
    (root / cc.ANSWERS_SHA256).write_text(digest + "\n", encoding="utf-8")
    return body


def test_held_out_figures_stay_sealed_until_the_answers_arrive(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)
    seal(root, answers)
    run = cc.run(root, load_rules(root), development=True)
    (family,) = run.families
    assert family.answers == "sealed"
    assert family.figures == ()
    assert family.deaths[1].settled


def test_answers_whose_hash_differs_from_the_committed_hash_are_refused(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)
    body = seal(root, answers)
    (root / cc.ANSWERS).write_bytes(body + b" ")
    with pytest.raises(cc.AnswersError, match="does not match"):
        cc.run(root, load_rules(root), development=True)


def test_answers_without_a_committed_hash_are_refused(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)
    body = seal(root, answers)
    (root / cc.ANSWERS_SHA256).unlink()
    (root / cc.ANSWERS).write_bytes(body)
    with pytest.raises(cc.AnswersError, match="no committed hash"):
        cc.run(root, load_rules(root), development=True)


def test_revealed_answers_are_blind_when_engine_and_rules_match_the_sealed_replay(
    tmp_path: Path,
) -> None:
    root, _, answers = held_out_root(tmp_path)
    body = seal(root, answers)
    sealed = cc.run(root, load_rules(root), development=True)
    cc.write_sealed_record(root, sealed)
    (root / cc.ANSWERS).write_bytes(body)
    run = cc.run(root, load_rules(root), development=True)
    assert run.load_errors == ()
    (family,) = run.families
    assert family.answers == "revealed"
    assert family.blind is True
    assert family.verdict == "matched"


def test_revealed_answers_are_not_blind_after_the_engine_changed(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)
    body = seal(root, answers)
    sealed = cc.run(root, load_rules(root), development=True)
    cc.write_sealed_record(root, sealed)
    record = json.loads((root / cc.SEALED_RECORD).read_text(encoding="utf-8"))
    record["engine_sha256"] = "0" * 64
    (root / cc.SEALED_RECORD).write_text(json.dumps(record), encoding="utf-8")
    (root / cc.ANSWERS).write_bytes(body)
    (family,) = cc.run(root, load_rules(root), development=True).families
    assert family.blind is False


def test_a_family_file_the_loader_refuses_is_reported_with_the_loaders_message(
    tmp_path: Path,
) -> None:
    root, raw, answers = held_out_root(tmp_path)
    raw["children"][0]["quote"] = "Words that are not in the opinion."
    (root / "families" / "reed-held-out.json").write_text(json.dumps(raw), encoding="utf-8")
    seal(root, answers)
    run = cc.run(root, load_rules(root), development=True)
    assert run.families == ()
    assert len(run.load_errors) == 1
    assert "not found verbatim" in run.load_errors[0]


def test_the_engine_digest_changes_when_a_cypher_file_changes(tmp_path: Path) -> None:
    for folder in ("src", "cypher"):
        shutil.copytree(REPO_ROOT / folder, tmp_path / folder)
    before = cc.engine_sha256(tmp_path)
    holdings = tmp_path / "cypher" / "holdings.cypher"
    holdings.write_text(holdings.read_text(encoding="utf-8") + "\n// edited\n", encoding="utf-8")
    assert cc.engine_sha256(tmp_path) != before


def test_a_figure_dated_inside_a_death_date_range_is_refused_as_unclear() -> None:
    raw = reed()
    figure = copy.deepcopy(next(f for f in raw["expected"] if f["owners"] == ["jc-reed"]))
    figure["as_of"] = "1920-06-01"
    check = cc.check_family(raw, load_rules(), development=True, figures=[figure])
    (only,) = check.figures
    assert only.verdict == "refused"
    assert only.codes == ("as_of_unclear",)


def test_a_figure_is_refused_while_an_owner_of_its_tract_has_an_unsettled_estate() -> None:
    raw = reed()
    raw["deaths"] = ["jj-reed"]
    figure = {
        "tract": "reed-premises",
        "as_of": "1923-01-27",
        "owners": ["jc-reed"],
        "share": [1, 2],
        "figure_kind": "court",
        "quote": raw["expected"][0]["quote"],
    }
    check = cc.check_family(raw, load_rules(), development=True, figures=[figure])
    (only,) = check.figures
    assert only.verdict == "refused"
    assert only.codes == ("owner_estate_unsettled",)


def test_a_figure_that_lists_an_owner_twice_is_refused_by_the_loader() -> None:
    from everyheir import families as fam

    raw = reed()
    jc = next(f for f in raw["expected"] if f["owners"] == ["jc-reed"])
    jc["owners"] = ["jc-reed", "jc-reed"]
    found = fam.check_family(raw, REPO_ROOT, "reed-v-norman.json")
    assert any("jc-reed" in p and "more than once" in p for p in found)


def test_holdings_after_a_refused_replay_are_marked_provisional() -> None:
    check = cc.check_family(reed(), unchecked(load_rules()), development=False)
    record = cc.family_json(check)
    assert record["holdings_provisional"] is True
    settled = cc.family_json(cc.check_family(reed(), load_rules(), development=True))
    assert settled["holdings_provisional"] is False


def test_the_baseline_counts_a_living_grandchild_whose_parent_is_living() -> None:
    g = Graph.new(book=BASELINE_BOOK)
    g.add_person("x", "decedent", died=DIED)
    g.add_person("c", "living child", alive_on=ALIVE)
    g.add_person("k", "living grandchild", alive_on=ALIVE)
    g.add_child("c", "x")
    g.add_child("k", "c")
    assert baseline_shares(g.settle_baseline("x")) == {"c": Fraction(1, 2), "k": Fraction(1, 2)}


def sealed_and_revealed(
    root: Path, answers: list[dict[str, Any]], edit: Any = None
) -> cc.FamilyCheck:
    """Seal the held-out replay, apply one edit, reveal the answers, and check again."""
    body = seal(root, answers)
    cc.write_sealed_record(root, cc.run(root, load_rules(root), development=True))
    if edit is not None:
        body = edit(root, body) or body
    (root / cc.ANSWERS).write_bytes(body)
    run = cc.run(root, load_rules(root), development=True)
    assert run.load_errors == ()
    (family,) = run.families
    assert family.answers == "revealed"
    return family


def test_a_held_out_file_edited_after_sealing_is_not_blind(tmp_path: Path) -> None:
    """Reed's holding halved under the same quote still loads, so the seal must catch it."""
    root, raw, answers = held_out_root(tmp_path)

    def edit(root: Path, body: bytes) -> None:
        raw["holdings"][0]["share"] = [1, 2]
        path = root / "families" / "reed-held-out.json"
        path.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    family = sealed_and_revealed(root, answers, edit)
    assert family.blind is False
    assert any("family file" in r for r in family.not_blind_because)


def test_a_held_out_family_encoded_under_other_rules_is_not_blind(tmp_path: Path) -> None:
    root, raw, answers = held_out_root(tmp_path)
    raw["rules_sha256_at_encoding"] = "1" * 64
    path = root / "families" / "reed-held-out.json"
    path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    family = sealed_and_revealed(root, answers)
    assert family.blind is False
    assert any("encoded under" in r for r in family.not_blind_because)


def test_answers_other_than_the_sealed_ones_are_not_blind(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)

    def edit(root: Path, body: bytes) -> bytes:
        other = json.dumps({"families": {"reed-held-out": answers}}).encode("utf-8")
        digest = hashlib.sha256(other).hexdigest()
        (root / cc.ANSWERS_SHA256).write_text(digest + "\n", encoding="utf-8")
        return other

    family = sealed_and_revealed(root, answers, edit)
    assert family.blind is False
    assert any("answers" in r for r in family.not_blind_because)


def test_a_sealed_prediction_that_differs_from_the_replay_is_not_blind(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)

    def edit(root: Path, body: bytes) -> None:
        record = json.loads((root / cc.SEALED_RECORD).read_text(encoding="utf-8"))
        record["families"]["reed-held-out"]["holdings_after_last_death"] = {}
        (root / cc.SEALED_RECORD).write_text(json.dumps(record), encoding="utf-8")

    family = sealed_and_revealed(root, answers, edit)
    assert family.blind is False
    assert any("prediction" in r for r in family.not_blind_because)


def test_an_untouched_seal_is_blind_with_no_reasons(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)
    family = sealed_and_revealed(root, answers)
    assert family.blind is True
    assert family.not_blind_because == ()
    assert family.verdict == "matched"


def test_a_development_fact_edited_under_the_same_quote_fails_its_court_figures() -> None:
    """Facts are not bound to their quotes (docs/limits.md). For a development family the
    court's figures are the catch: Reed's holding halved still loads, and every figure fails."""
    raw = reed()
    raw["holdings"][0]["share"] = [1, 2]
    check = cc.check_family(raw, load_rules(), development=True)
    assert check.verdict == "mismatched"
    assert {f.verdict for f in check.figures if f.figure_kind in cc.DECIDED} == {"mismatched"}


def test_the_baseline_leaves_out_a_descendant_who_died_with_the_decedent() -> None:
    g = Graph.new(book=BASELINE_BOOK)
    g.add_person("x", "decedent", died=DIED)
    g.add_person("c1", "living child", alive_on=ALIVE)
    g.add_child("c1", "x")
    g.add_person("c2", "child who died with the decedent", died=DIED)
    g.add_child("c2", "x")
    g.add_person("k", "living grandchild", alive_on=ALIVE)
    g.add_child("k", "c2")
    g.add_simultaneous_death("x", "c2")
    assert baseline_shares(g.settle_baseline("x")) == {"c1": Fraction(1, 2), "k": Fraction(1, 2)}


def test_the_baseline_refuses_a_line_more_than_thirty_generations_deep() -> None:
    """The baseline splits among every living descendant, so each generation here is born
    shortly before its parent dies and after its grandparent dies: every estate has one heir.
    The baseline gives nothing to a spouse, so its shares move only down CHILD_OF lines, and a
    share that would pass through a 31st death in a row first meets the descent bound."""
    g = Graph.new(book=BASELINE_BOOK)
    day = [date(2000, 1, 1) + timedelta(days=10 * i) for i in range(32)]
    for i in range(32):
        born = (day[i - 1] - timedelta(days=5),) * 2 if i else None
        if i < 31:
            g.add_person(f"g{i}", f"generation {i}", born=born, died=(day[i], day[i]))
        else:
            g.add_person(f"g{i}", f"generation {i}", born=born, alive_on=date(2020, 1, 1))
        if i:
            g.add_child(f"g{i}", f"g{i - 1}")
    g.add_holding("g0", "home", "home place", 1, 1)
    result = g.settle_baseline("g0")
    assert isinstance(result, Refusal)
    assert {r.code for r in result.reasons} == {"descent_too_deep"}
    for i in range(1, 31):
        assert isinstance(g.settle_baseline(f"g{i}"), Settlement), i


# The sealed gate: only a blind comparison counts, and a seal is verified before it is written.


def code_copy(tmp_path: Path) -> Path:
    """A copy of the engine's code, so a test can change it after sealing."""
    code = tmp_path / "code"
    shutil.copytree(REPO_ROOT / "src", code / "src")
    shutil.copytree(REPO_ROOT / "cypher", code / "cypher")
    return code


def test_a_rerun_after_an_engine_change_is_not_blind_and_is_not_counted(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path / "repo")
    code = code_copy(tmp_path)
    body = seal(root, answers)
    cc.write_sealed_record(root, cc.run(root, load_rules(root), code_root=code))
    with (code / "cypher" / "holdings.cypher").open("a", encoding="utf-8") as f:
        f.write("// changed after sealing\n")
    (root / cc.ANSWERS).write_bytes(body)
    run = cc.run(root, load_rules(root), code_root=code)
    (family,) = run.families
    assert family.blind is False
    assert "the engine changed since sealing" in family.not_blind_because
    summary = cc.summarize(run.families, "held-out")
    assert (summary.families, summary.decided_total, summary.not_blind) == (0, 0, 1)
    assert cc.family_json(family)["blind_label"] == "rerun, not blind"


def test_a_blind_held_out_family_is_counted_and_development_stays_apart(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)
    shutil.copy(REPO_ROOT / "families" / "reed-v-norman.json", root / "families")
    body = seal(root, answers)
    cc.write_sealed_record(root, cc.run(root, load_rules(root)))
    (root / cc.ANSWERS).write_bytes(body)
    run = cc.run(root, load_rules(root))
    held = cc.summarize(run.families, "held-out")
    dev = cc.summarize(run.families, "development")
    assert (held.families, held.not_blind, held.decided_matched) == (1, 0, 9)
    assert (dev.families, dev.decided_matched) == (1, 9)
    labels = {c.set: cc.family_json(c)["blind_label"] for c in run.families}
    assert labels == {"held-out": "blind", "development": None}


def digests_file(root: Path) -> None:
    lines = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}"
        for p in sorted((root / "families").glob("*.json"))
        if json.loads(p.read_text(encoding="utf-8")).get("set") == "held-out"
    ]
    (root / cc.FAMILY_DIGESTS).write_text("\n".join(lines) + "\n", encoding="utf-8")


def gate(root: Path, engine: str | None = "current", development: bool = False) -> list[str]:
    result = cc.run(root, load_rules(root), development=development)
    return cc.verify_seal(root, result, result.engine_sha256 if engine == "current" else engine)


def test_the_seal_gate_passes_when_everything_matches(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)
    seal(root, answers)
    digests_file(root)
    assert gate(root) == []


def test_the_seal_gate_refuses_each_mismatch(tmp_path: Path) -> None:
    root, raw, answers = held_out_root(tmp_path)
    seal(root, answers)
    assert any(cc.FAMILY_DIGESTS in p for p in gate(root))
    digests_file(root)
    assert any("release mode" in p for p in gate(root, development=True))
    assert any("give the engine digest" in p for p in gate(root, engine=None))
    assert any("engine digest is" in p for p in gate(root, engine="0" * 64))
    path = root / "families" / "reed-held-out.json"
    path.write_bytes(path.read_bytes() + b"\n")
    assert any("reed-held-out.json" in p and "digest" in p for p in gate(root))
    raw["rules_sha256_at_encoding"] = "1" * 64
    path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    digests_file(root)
    assert any("encoded under rules" in p for p in gate(root))


def test_the_seal_gate_refuses_rules_other_than_the_frozen_rules(tmp_path: Path) -> None:
    root, _, answers = held_out_root(tmp_path)
    seal(root, answers)
    digests_file(root)
    frozen = root / "rules" / "frozen.json"
    data = json.loads(frozen.read_text(encoding="utf-8"))
    data["sha256"] = "2" * 64
    frozen.write_text(json.dumps(data), encoding="utf-8")
    assert any("held-out freeze" in p and "rules/frozen.json" in p for p in gate(root))


def test_a_left_open_figure_on_a_death_left_out_of_the_replay_records_no_outcome() -> None:
    """A listed death of someone who never held a share is left out of the replay. A left_open
    figure naming it records that nothing was settled or refused there, rather than failing."""
    raw = reed()
    raw["deaths"] = ["jj-reed", "elizabeth-norman-reed", "rachel-norman-reed"]
    raw["expected"].append(
        {
            "death": "elizabeth-norman-reed",
            "figure_kind": "left_open",
            "quote": raw["expected"][0]["quote"],
        }
    )
    check = cc.check_family(raw, load_rules(), development=True)
    assert "elizabeth-norman-reed" not in [d.person for d in check.deaths]
    left = check.figures[-1]
    assert (left.verdict, left.codes, left.engine_settled) == ("left_open", (), False)
