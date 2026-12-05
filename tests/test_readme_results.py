"""The README's two results blocks are what scripts/write_readme_results.py writes from
facts/FACTS.json today. The court block sits above the judge itinerary with a plain gloss of the
refusals, the model block sits in "The model test" below it, and each sentence about what Claude
did is written only while the facts and the committed records show it."""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "write_readme_results.py"


def load_writer() -> Any:
    spec = importlib.util.spec_from_file_location("write_readme_results", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def writer() -> Any:
    return load_writer()


@pytest.fixture(scope="module")
def inputs(writer: Any) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    loaded: tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]] = writer.load()
    return loaded


def readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_the_committed_block_is_what_the_facts_give(writer: Any, inputs: Any) -> None:
    court, model = writer.render_blocks(*inputs)
    assert writer.render_model(writer.render(readme(), court), model) == readme()
    run = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--check"], capture_output=True, text=True, timeout=60
    )
    assert run.returncode == 0, run.stderr


def test_check_fails_on_a_stale_block(tmp_path: Path) -> None:
    stale = tmp_path / "README.md"
    assert readme().count("| 5 of 20 (11% to 47%) |") == 1
    stale.write_text(
        readme().replace("| 5 of 20 (11% to 47%) |", "| 6 of 20 (11% to 47%) |", 1),
        encoding="utf-8",
    )
    run = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--path", str(stale), "--check"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 1 and "stale" in run.stderr


def test_the_block_heads_the_page_above_the_judge_itinerary() -> None:
    text = readme()
    block = text.split("<!-- RESULTS:START -->\n", 1)[1]
    assert block.startswith("### Answers the recorded facts support\n")
    assert text.index("<!-- RESULTS:END -->") < text.index("**Judge itinerary**")
    assert text.index("not legal advice") < text.index("<!-- RESULTS:START -->")


def test_the_model_table_sits_in_the_model_test_below_the_itinerary() -> None:
    """A judge reading the top shouldn't take the Claude table for the app, so the model test's
    numbers sit in their own section, below the itinerary, and the top block has none of them."""
    text = readme()
    top = text.split("<!-- RESULTS:START -->", 1)[1].split("<!-- RESULTS:END -->", 1)[0]
    assert "claude-opus-5-5" not in top and "| Held-out answers |" not in top
    section = text.split("\n### The model test\n", 1)[1].split("\n### ", 1)[0]
    assert section.lstrip().startswith("<!-- MODEL-RESULTS:START -->")
    assert "| Held-out answers | Alone | With the graph |" in section
    assert text.index("**Judge itinerary**") < text.index("<!-- MODEL-RESULTS:START -->")


def test_the_top_says_no_model_works_out_a_share() -> None:
    """The line above the results holds only while no client calls a model. The engine, scripts
    and web page are checked by test_readme_ai_use.py::test_core_paths_do_not_use_anthropic, and
    this checks the two phone apps it doesn't walk."""
    text = readme()
    line = (
        "No AI model works out a share. The graph and the Georgia rules do. Claude runs only in"
        " the optional [model test](#the-model-test), with your own API key."
    )
    assert line in text and text.index(line) < text.index("<!-- RESULTS:START -->")
    walked, found = 0, []
    for top in ("ios", "android"):
        for path in (ROOT / top).rglob("*"):
            if path.is_file() and path.suffix in {".swift", ".kt", ".kts", ".plist", ".json"}:
                walked += 1
                if b"anthropic" in path.read_bytes().lower():
                    found.append(path.relative_to(ROOT).as_posix())
    assert walked > 50, walked
    assert not found, found


def test_each_number_follows_its_fact(writer: Any, inputs: Any) -> None:
    facts, runs, scoring = inputs
    changed = copy.deepcopy(facts)
    changed["court.sealed.matched"]["value"] = 2
    changed["court.sealed.mismatched"]["value"] = 1
    changed["court.sealed.committed_on"]["value"] = "2026-12-01"
    changed["model_test.full.held_out.A.cost_usd"]["value"] = "0.99"
    changed["model_test.full.held_out.B.p50_seconds"]["value"] = "30.0"
    block = "\n".join(writer.render_blocks(changed, runs, scoring))
    assert "| 2 of 7 court figures matched, 1 wrong, 4 refused |" in block
    assert "committed in `2da54fc` on December 1, 2026, with" in block
    assert "| Cost of the held-out runs | $0.99 | $1.82 |" in block
    assert "| Median seconds per run | 4.2 | 30.0 |" in block


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"model_test.full.held_out.A.court_figure_stated": 14}, "not every figure"),
        (
            {
                "model_test.full.held_out.A.stated_where_undecided": 14,
                "model_test.full.held_out.A.court_figure_stated": 14,
            },
            "count the figures",
        ),
        ({"model_test.full.held_out.B.open_refused": 19}, "did not stop on every"),
        ({"court.rerun.figures": 8}, "equal split's figures"),
        ({"model_test.full.model": "claude-sonnet-5-5"}, "no display name"),
    ],
)
def test_a_sentence_the_facts_stop_showing_is_refused(
    writer: Any, inputs: Any, changes: dict[str, object], reason: str
) -> None:
    facts, runs, scoring = inputs
    changed = copy.deepcopy(facts)
    for key, value in changes.items():
        changed[key]["value"] = value
    with pytest.raises(ValueError, match=reason):
        writer.render_blocks(changed, runs, scoring)


def test_who_died_first_is_checked_against_the_records(writer: Any, inputs: Any) -> None:
    facts, runs, scoring = inputs
    assert writer.stated_alone_without_survival(runs, scoring) == 15
    other = copy.deepcopy(scoring)
    other["held_out"][0]["targets"][0]["truth"] = {"cannot_determine": ["election_unknown"]}
    with pytest.raises(ValueError, match="besides who died first"):
        writer.render_blocks(facts, runs, other)


def test_a_missing_fact_names_the_builder(writer: Any, inputs: Any) -> None:
    facts, runs, scoring = inputs
    partial = {k: v for k, v in facts.items() if k != "court.development.matched"}
    with pytest.raises(ValueError, match=r"run scripts/make_facts\.py"):
        writer.render_blocks(partial, runs, scoring)


def test_the_engine_gets_the_credit_for_the_refusals() -> None:
    """In the graph arm Claude enters the facts and the engine gives the answer the scorer reads
    (Session.answer): Relate walks the family and Python's settle code refuses. So the README
    says the engine refused, not Claude and not the graph alone, and says why Claude's numbers
    matched the court's: the court had the whole case."""
    text = " ".join(readme().split())
    assert (
        "In 15 of the 20 answers where the recorded facts don't decide the share, Claude alone"
        " still printed a number. Each time the number matched the court's, but the facts Claude"
        " was given don't say who died first, so they don't support any number and the right"
        " answer was to stop. The court decided from the whole case, and Claude saw only those"
        " recorded facts, never the opinion. With the graph, Claude entered the same facts, and"
        " the engine refused all 20 and named the missing fact."
    ) in text
    assert (
        "When Claude entered the same facts into the Relate graph, the engine refused all 20"
        " times and named the missing fact." in text
    )
    for credit_elsewhere in (
        "With the graph it stopped",
        "Relate graph, it stopped",
        "the graph stopped",
        "the graph refused",
    ):
        assert credit_elsewhere not in text, credit_elsewhere


@pytest.mark.parametrize(
    ("k", "n", "low", "high"),
    [(0, 20, 0.0, 0.1611), (7, 7, 0.6457, 1.0), (10, 20, 0.2993, 0.7007), (1, 7, 0.0257, 0.5131)],
)
def test_the_wilson_interval_matches_the_formula(
    writer: Any, k: int, n: int, low: float, high: float
) -> None:
    got = writer.wilson(k, n)
    assert got == pytest.approx((low, high), abs=1e-4)


@pytest.mark.parametrize(("k", "n"), [(1, 0), (-1, 5), (6, 5)])
def test_the_wilson_interval_refuses_a_count_outside_its_total(writer: Any, k: int, n: int) -> None:
    with pytest.raises(ValueError):
        writer.wilson(k, n)


def test_each_held_out_share_carries_its_interval_and_the_caveat(writer: Any, inputs: Any) -> None:
    block = "\n".join(writer.render_blocks(*inputs))
    assert "| 15 of 15 (80% to 100%) | 15 of 15 (80% to 100%) |" in block
    assert "| 5 of 20 (11% to 47%) | 20 of 20 (84% to 100%) |" in block
    assert (
        "| An equal split among the descendants, on the same 7 figures | 1 of 7 matched |" in block
    )
    assert (
        "95% Wilson intervals: matched 16% to 75%, wrong 0% to 35%, and the equal split 3% to"
        " 51%. They treat every figure as independent." in block
    )
    # The engine was built against the development case, so it gets no interval.
    assert "| Reed v. Norman, the development case | 9 of 9 court figures matched |" in block
    assert "so the true ranges are wider" in block


def test_the_block_leads_with_one_plain_sentence(writer: Any, inputs: Any) -> None:
    """A skimming judge reads the result first, in words they can repeat. The table, the hashes
    and the intervals come after it, and the test isn't called blind."""
    sentence = (
        "Checked on 8 Georgia court cases: the engine answered 3 of the 7 court figures and got"
        " all 3 right. It refused the other 4 and named the missing fact. It gave no wrong answer."
    )
    assert writer.lead(inputs[0]) == sentence
    block = readme().split("<!-- RESULTS:START -->\n", 1)[1].split("<!-- RESULTS:END -->", 1)[0]
    assert block.startswith(f"### Answers the recorded facts support\n\n{sentence}\n\n| Court")
    assert "blind" not in block.lower()
    assert block.index("| Court check |") < block.index("`2da54fc`")
    assert block.index("`2da54fc`") < block.index("95% Wilson intervals")


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        (
            {"court.sealed.matched": 2, "court.sealed.mismatched": 1},
            "answered 3 of the 7 court figures and got 2 right and 1 wrong. It refused the other"
            " 4 and named the missing fact.",
        ),
        (
            {"court.sealed.matched": 1, "court.sealed.refused": 6},
            "answered 1 of the 7 court figures and got it right. It refused the other 6 and named"
            " the missing fact. It gave no wrong answer.",
        ),
        (
            {"court.sealed.matched": 0, "court.sealed.refused": 7},
            "answered none of the 7 court figures. It refused all 7 and named the missing fact."
            " It gave no wrong answer.",
        ),
    ],
)
def test_the_lead_follows_the_facts(
    writer: Any, inputs: Any, changes: dict[str, int], expected: str
) -> None:
    facts = copy.deepcopy(inputs[0])
    for key, value in changes.items():
        facts[key]["value"] = value
    assert writer.lead(facts).endswith(expected)


def test_the_lead_stops_when_the_figures_dont_add_up(writer: Any, inputs: Any) -> None:
    facts = copy.deepcopy(inputs[0])
    facts["court.sealed.matched"]["value"] = 2
    with pytest.raises(ValueError, match="don't add up"):
        writer.lead(facts)


def test_the_sealed_sentence_names_only_hashes_the_record_holds(
    writer: Any, tmp_path: Path
) -> None:
    (tmp_path / "results").mkdir()
    record = json.loads((ROOT / "results" / "held-out-sealed.json").read_text(encoding="utf-8"))
    writer.sealed_hashes(ROOT)
    for key in writer.SEALED_HASHES:
        (tmp_path / "results" / "held-out-sealed.json").write_text(
            json.dumps({k: v for k, v in record.items() if k != key}), encoding="utf-8"
        )
        with pytest.raises(ValueError, match=f"has no {key}"):
            writer.sealed_hashes(tmp_path)


def test_the_gloss_says_why_it_refused_in_plain_words(writer: Any, inputs: Any) -> None:
    gloss = writer.refused_gloss(inputs[0])
    assert gloss == (
        "The engine refused 4 because the record doesn't show whether an heir outlived the person"
        " who died (3 figures), it doesn't say whether the widow took dower or a child's part (1),"
        " and that era's rule covers only widows and the spouse isn't recorded as one (1). One"
        " figure has two of these reasons."
    )
    assert gloss in readme()


def test_the_court_block_says_why_eight_cases_give_seven_figures(writer: Any, inputs: Any) -> None:
    clause = (
        "3 of the 8 cases have no figure the court decided, so the 7 figures come from the other"
        " 5. Those 5 are the families the model test uses."
    )
    assert writer.cases_clause(inputs[0]) == clause
    assert f"{clause} {writer.refused_gloss(inputs[0])}" in readme()


@pytest.mark.parametrize(
    ("key", "value", "reason"),
    [
        ("model_test.held_out.families", 4, "aren't the cases with a decided figure"),
        ("court.sealed.families_no_decided_figure", 2, "aren't the cases with a decided figure"),
        ("model_test.held_out.targets", 6, "aren't the figures the court decided"),
    ],
)
def test_the_cases_clause_stops_when_the_counts_disagree(
    writer: Any, inputs: Any, key: str, value: int, reason: str
) -> None:
    facts = copy.deepcopy(inputs[0])
    facts[key]["value"] = value
    with pytest.raises(ValueError, match=reason):
        writer.cases_clause(facts)


def test_the_model_test_families_are_the_cases_with_a_decided_figure(inputs: Any) -> None:
    """The clause says the 5 cases with a decided figure are the model test's families, so the
    family names must match too, not only the counts."""
    from everyheir import court_check, sealed

    found = sealed.recompute(ROOT)
    decided = {
        family.id: [f for f in family.figures if f.figure_kind in court_check.DECIDED]
        for family in found.families
    }
    with_figure = {name for name, figures in decided.items() if figures}
    scoring = inputs[2]
    used = {entry["family"] for entry in scoring["held_out"]}
    assert with_figure == used
    assert sum(len(decided[name]) for name in used) == sum(
        len(entry["targets"]) for entry in scoring["held_out"]
    )


def test_the_gloss_follows_the_facts(writer: Any, inputs: Any) -> None:
    facts = copy.deepcopy(inputs[0])
    facts["court.sealed.mismatched"]["value"] = 1
    facts["court.sealed.refused"]["value"] = 3
    gloss = writer.refused_gloss(facts)
    assert gloss.startswith("The engine refused 3 because ")
    assert "Two figures have two of these reasons." in gloss


def test_the_gloss_refuses_a_reason_without_plain_words(writer: Any, inputs: Any) -> None:
    facts = copy.deepcopy(inputs[0])
    facts["court.sealed.refused.new_code"] = {"value": 1}
    with pytest.raises(ValueError, match="no plain words for the refusal reason new_code"):
        writer.refused_gloss(facts)


def test_the_gloss_refuses_fewer_reasons_than_refusals(writer: Any, inputs: Any) -> None:
    facts = copy.deepcopy(inputs[0])
    facts["court.sealed.refused"]["value"] = 6
    with pytest.raises(ValueError, match="count fewer figures than were refused"):
        writer.refused_gloss(facts)


def test_every_plain_reason_is_a_code_the_refusals_page_explains(writer: Any) -> None:
    doc = json.loads((ROOT / "docs" / "refusals.json").read_text(encoding="utf-8"))
    items = doc if isinstance(doc, list) else doc.get("refusals", doc)
    codes = {item["code"] for item in (items if isinstance(items, list) else items.values())}
    assert set(writer.PLAIN) <= codes


def test_the_store_block_is_what_the_facts_give(writer: Any, inputs: Any) -> None:
    facts = inputs[0]
    block = readme().split("<!-- STORE:START -->", 1)[1].split("<!-- STORE:END -->", 1)[0]
    assert f"<!-- STORE:START -->{block}<!-- STORE:END -->" == writer.render_store(facts)
    assert "94 nodes and 97 relationships of 7 types" in block
    assert "The rules file has 8 Georgia rule eras, and 6 of them are checked" in block
    assert "refuses a death that falls in either of the other 2." in block
    # It sits in "How it uses Relate", under the graph model.
    section = readme().split("\n## How it uses Relate\n", 1)[1].split("\n## ", 1)[0]
    assert "<!-- STORE:START -->" in section


@pytest.mark.parametrize(
    ("checked", "said"),
    [(8, None), (7, "falls in the other one."), (5, "falls in any of the other 3.")],
)
def test_the_store_block_follows_the_era_count(
    writer: Any, inputs: Any, checked: int, said: str | None
) -> None:
    facts = copy.deepcopy(inputs[0])
    facts["rules.eras_checked"]["value"] = checked
    block = writer.render_store(facts)
    assert f"and {checked} of them are checked" in block
    if said is None:
        assert "By default" not in block
    else:
        assert said in block


@pytest.mark.parametrize(
    ("key", "value", "reason"),
    [
        ("rules.eras_checked", 0, "can't be said this way"),
        ("rules.eras_checked", 9, "can't be said this way"),
        ("graph.nodes", None, None),
    ],
)
def test_the_store_block_stops_when_it_cant_say_the_count(
    writer: Any, inputs: Any, key: str, value: int | None, reason: str | None
) -> None:
    facts = copy.deepcopy(inputs[0])
    if value is None:
        del facts[key]
        with pytest.raises(ValueError, match=r"run scripts/make_facts\.py"):
            writer.render_store(facts)
        return
    facts[key]["value"] = value
    with pytest.raises(ValueError, match=str(reason)):
        writer.render_store(facts)


def test_the_store_block_names_only_checks_the_fact_counts(writer: Any, inputs: Any) -> None:
    facts = copy.deepcopy(inputs[0])
    what = facts["rules.eras_checked"]["what"]
    facts["rules.eras_checked"]["what"] = what.replace("Stephen's own read", "a reviewer's read")
    with pytest.raises(ValueError, match="no longer counts the checks"):
        writer.render_store(facts)


def test_a_death_in_an_era_the_store_block_doesnt_count_is_refused(inputs: Any) -> None:
    """The block says the engine refuses a death in an era that isn't both verified and checked.
    Each such era, given the store's own quotes, comes back from the engine as a refusal."""
    from types import SimpleNamespace

    from everyheir import engine
    from everyheir.rules import load_rules

    facts = inputs[0]
    book = load_rules(ROOT)
    unchecked = [era for era in book.eras if not (era.verified and era.person_checked)]
    expected = facts["rules.eras"]["value"] - facts["rules.eras_checked"]["value"]
    assert len(unchecked) == expected == 2
    release = SimpleNamespace(book=book, development=False)
    for era in unchecked:
        found = {
            "id": era.id,
            "quotes": [{"id": q.id, "sha256": q.sha256, "text": q.text} for q in era.quotes],
            "verified": era.verified,
            "person_checked": era.person_checked,
        }
        got = engine.Graph._checked_era(release, found, "the death")  # type: ignore[arg-type]
        assert isinstance(got, engine.Reason), era.id
