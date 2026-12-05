"""Check the walkthrough against the model test records."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "write_model_test_md.py"
DOC = ROOT / "docs" / "model-test.md"
RECORDS = ROOT / "eval" / "records" / "2026-12-02-full" / "runs.json"


@pytest.fixture(scope="module")
def writer() -> Any:
    spec = importlib.util.spec_from_file_location("write_model_test_md", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def inputs() -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    runs = json.loads(RECORDS.read_text(encoding="utf-8"))
    scoring = json.loads((ROOT / "eval" / "scoring.json").read_text(encoding="utf-8"))
    return facts, runs, scoring


def page() -> str:
    return DOC.read_text(encoding="utf-8")


def cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )


def example_runs(runs: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any], str]:
    alone, scored = next(
        (run, result)
        for run in sorted(runs, key=lambda r: (r["family"], r["run"]))
        if (run["set"], run["arm"], run["status"]) == ("held-out", "A", "scored")
        for result in run["scored"]
        if result["outcome"] == "stated_where_undecided"
    )
    graph = next(
        run
        for run in runs
        if (run["set"], run["arm"], run["family"], run["run"])
        == ("held-out", "B", alone["family"], alone["run"])
    )
    return alone, graph, str(scored["target"])


def table(text: str) -> dict[str, tuple[str, str]]:
    _, heading, tail = text.partition("| Held-out answers | Alone | With the graph |\n")
    assert heading
    return {
        label: (alone, graph)
        for label, alone, graph in re.findall(
            r"^\| (.+?) \| (.+?) \| (.+?) \|$", tail.split("\n\n", 1)[0], re.MULTILINE
        )
        if label != "---"
    }


def test_the_page_equals_a_fresh_render(writer: Any, inputs: Any) -> None:
    assert page().startswith("<!-- Written by scripts/write_model_test_md.py")
    assert page() == writer.render(*inputs)
    facts, runs, scoring = inputs
    assert page() == writer.render(facts, runs[::-1], scoring)
    checked = cli("--check")
    assert checked.returncode == 0, checked.stderr
    assert checked.stdout == "model-test.md is current\n"


def test_check_fails_after_one_number_changes(tmp_path: Path) -> None:
    stale = tmp_path / DOC.name
    text, count = re.subn(r"(?<=\$)\d+(?=\.\d{2}\b)", "999", page(), count=1)
    assert count == 1 and text != page()
    stale.write_text(text, encoding="utf-8")
    checked = cli("--path", str(stale), "--check")
    assert checked.returncode == 1, checked.stderr
    assert checked.stderr == "model-test.md is stale: run scripts/write_model_test_md.py\n"
    assert stale.read_text(encoding="utf-8") == text


def test_usage_error_exits_two() -> None:
    checked = cli("--path")
    assert checked.returncode == 2, checked.stderr
    assert "usage:" in checked.stderr


def test_both_examples_show_the_same_question_and_run(inputs: Any) -> None:
    _, runs, scoring = inputs
    alone, graph, target = example_runs(runs)
    family = next(case for case in scoring["held_out"] if case["family"] == alone["family"])
    index, truth = next((i, t) for i, t in enumerate(family["targets"], 1) if t["id"] == target)
    given = next(
        entry
        for entry in json.loads(alone["reply_text"])["answers"]
        if entry["target_id"] == f"t{index}"
    )
    assert [given["num"], given["den"]] == truth["court"]
    scored = next(row for row in alone["scored"] if row["target"] == target)
    assert scored["outcome"] == "stated_where_undecided" and scored["court_figure"] is True
    assert scored["right"] is False
    arm_a, arm_b = page().split("### Arm B entered the same facts", 1)
    ref = f"Family `{alone['family']}`, run `{alone['run']}`, target `{target}`."
    assert ref in arm_a and ref in arm_b
    assert f"`{given['num']}/{given['den']}`" in arm_a
    assert "`stated_where_undecided`" in arm_a and "`court_figure: true`" in arm_a
    assert "The facts don't say who died first." in arm_a
    accepted = truth["truth"]["cannot_determine"]
    assert accepted and all(f"`{code}`" in arm_a for code in accepted)
    scored_b = next(row for row in graph["scored"] if row["target"] == target)
    assert scored_b["outcome"] == "refused_accepted" and scored_b["right"] is True
    answer_b = next(row for row in graph["answers"] if row["target"] == target)
    assert answer_b["share"] is None and set(answer_b["codes"]) & set(accepted)
    reply = json.loads(arm_b.split("```json\n", 1)[1].split("\n```", 1)[0])
    assert reply in [call["reply"] for call in graph["output"] if call["tool"] == "read_holdings"]
    assert {item["code"] for item in reply["refused"]} & set(accepted)
    assert f"`{scored_b['outcome']}` (`right: true`)" in arm_b


def test_every_tool_call_appears_in_order(inputs: Any) -> None:
    _, graph, _ = example_runs(inputs[1])
    rows = re.findall(r"^(\d+)\. `([^`]+)` `([^`]+)`$", page(), re.MULTILINE)
    assert len(rows) == len(graph["output"])
    for i, ((number, tool, args), call) in enumerate(zip(rows, graph["output"], strict=True), 1):
        assert int(number) == i and tool == call["tool"]
        assert json.loads(args) == {
            key: value
            for key, value in call["input"].items()
            if value is not None and key not in {"name", "tract_name"}
        }


def test_the_writer_refuses_a_figure_that_isnt_the_courts(writer: Any, inputs: Any) -> None:
    facts, runs, scoring = copy.deepcopy(inputs)
    alone, _, _ = example_runs(runs)
    alone["scored"][0]["court_figure"] = False
    with pytest.raises(ValueError, match="court's figure"):
        writer.render(facts, runs, scoring)


def test_the_writer_refuses_when_there_is_no_example(writer: Any, inputs: Any) -> None:
    facts, runs, scoring = copy.deepcopy(inputs)
    for run in runs:
        for answer in run["scored"]:
            if answer["outcome"] == "stated_where_undecided":
                answer["outcome"] = "no_answer"
    with pytest.raises(ValueError, match="no arm A example"):
        writer.render(facts, runs, scoring)


@pytest.mark.parametrize("where", ["score", "answer", "reply"])
def test_the_writer_requires_an_accepted_arm_b_refusal(
    writer: Any, inputs: Any, where: str
) -> None:
    facts, runs, scoring = copy.deepcopy(inputs)
    _, graph, target = example_runs(runs)
    if where == "score":
        next(row for row in graph["scored"] if row["target"] == target)["outcome"] = "wrong_code"
    elif where == "answer":
        next(row for row in graph["answers"] if row["target"] == target)["codes"] = ["wrong_code"]
    else:
        for call in graph["output"]:
            if call["tool"] == "read_holdings":
                for refusal in call["reply"]["refused"]:
                    refusal["code"] = "wrong_code"
    with pytest.raises(ValueError, match=r"arm B.*accepted refusal"):
        writer.render(facts, runs, scoring)


@pytest.mark.parametrize("arm", ["A", "B"])
@pytest.mark.parametrize(
    "key",
    [
        "decided_right",
        "decided_total",
        "open_refused",
        "open_total",
        "stated_where_undecided",
        "cost_usd",
        "p50_seconds",
    ],
)
def test_the_writer_refuses_each_table_fact_that_differs(
    writer: Any, inputs: Any, arm: str, key: str
) -> None:
    facts, runs, scoring = copy.deepcopy(inputs)
    fact = f"model_test.full.held_out.{arm}.{key}"
    value = facts[fact]["value"]
    facts[fact]["value"] = value + 1 if isinstance(value, int) else "999.0"
    with pytest.raises(ValueError, match=re.escape(fact)):
        writer.render(facts, runs, scoring)


def test_the_table_agrees_with_facts_and_the_readme(inputs: Any) -> None:
    facts = inputs[0]

    def values(template: str) -> tuple[str, str]:
        values = []
        for arm in ("A", "B"):
            prefix = f"model_test.full.held_out.{arm}."
            values.append(
                template.format(
                    **{
                        k.removeprefix(prefix): v["value"]
                        for k, v in facts.items()
                        if k.startswith(prefix)
                    }
                )
            )
        return values[0], values[1]

    assert table(page()) == {
        "Matched the court where the recorded facts decide": values(
            "{decided_right} of {decided_total}"
        ),
        "Stopped where the recorded facts don't decide": values("{open_refused} of {open_total}"),
        "Gave a figure the recorded facts don't support": values("{stated_where_undecided}"),
        "Cost of the held-out runs": values("${cost_usd}"),
        "Median seconds per run": values("{p50_seconds}"),
    }
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    block = readme.split("<!-- MODEL-RESULTS:START -->", 1)[1].split("<!-- MODEL-RESULTS:END -->")[
        0
    ]
    # The README gives each share its 95% interval. This page shows the counts alone.
    without_ranges = {
        label: tuple(re.sub(r" \(\d+% to \d+%\)$", "", cell) for cell in cells)
        for label, cells in table(block).items()
    }
    assert table(page()) == without_ranges


def test_the_prose_uses_plain_punctuation() -> None:
    prose = re.sub(r"^```[^\n]*\n.*?^```$", "", page(), flags=re.MULTILINE | re.DOTALL)
    assert not re.search(r"[;\u2013\u2014\u2018-\u201f]", prose)
