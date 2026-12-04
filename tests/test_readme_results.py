"""The README's results block is what scripts/write_readme_results.py writes from facts/FACTS.json
today, it sits above the judge itinerary, and each sentence about what Claude did is written only
while the facts and the committed records show it."""

from __future__ import annotations

import copy
import importlib.util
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
    assert writer.render(readme(), writer.render_block(*inputs)) == readme()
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


def test_each_number_follows_its_fact(writer: Any, inputs: Any) -> None:
    facts, runs, scoring = inputs
    changed = copy.deepcopy(facts)
    changed["court.sealed.matched"]["value"] = 2
    changed["model_test.full.held_out.A.cost_usd"]["value"] = "0.99"
    changed["model_test.full.held_out.B.p50_seconds"]["value"] = "30.0"
    block = writer.render_block(changed, runs, scoring)
    assert "| 2 of 7 court-decided figures matched," in block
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
        writer.render_block(changed, runs, scoring)


def test_who_died_first_is_checked_against_the_records(writer: Any, inputs: Any) -> None:
    facts, runs, scoring = inputs
    assert writer.stated_alone_without_survival(runs, scoring) == 15
    other = copy.deepcopy(scoring)
    other["held_out"][0]["targets"][0]["truth"] = {"cannot_determine": ["election_unknown"]}
    with pytest.raises(ValueError, match="besides who died first"):
        writer.render_block(facts, runs, other)


def test_a_missing_fact_names_the_builder(writer: Any, inputs: Any) -> None:
    facts, runs, scoring = inputs
    partial = {k: v for k, v in facts.items() if k != "court.development.matched"}
    with pytest.raises(ValueError, match=r"run scripts/make_facts\.py"):
        writer.render_block(partial, runs, scoring)


def test_the_graph_gets_the_credit_for_the_refusals() -> None:
    """In the graph arm Claude enters the facts and the graph gives the answer the scorer reads
    (Session.answer), so the README says the graph stopped, not Claude."""
    text = " ".join(readme().split())
    assert "With the graph, Claude entered the facts and the graph stopped on all 20" in text
    assert (
        "When Claude entered the same facts into the Relate graph, the graph stopped 20 times"
        in text
    )
    for credit_to_claude in ("With the graph it stopped", "Relate graph, it stopped"):
        assert credit_to_claude not in text, credit_to_claude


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
    block = writer.render_block(*inputs)
    assert "| 15 of 15 (80% to 100%) | 15 of 15 (80% to 100%) |" in block
    assert "| 5 of 20 (11% to 47%) | 20 of 20 (84% to 100%) |" in block
    assert "| 1 of 7 matched (3% to 51%) |" in block
    assert "95% intervals: matched 16% to 75%, mismatched 0% to 35% |" in block
    # The engine was built against the development case, so it gets no interval.
    assert "| 9 of 9 court-decided figures matched |" in block
    assert "Ranges are 95% Wilson intervals." in block and "so the true ranges are wider" in block
