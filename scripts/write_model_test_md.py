"""Write docs/model-test.md, the model test walkthrough, from the committed records.

The page shows one held-out answer arm A gave alone where the recorded facts decide nothing, the
arm B run for the same case and run number with every tool call in order and the refusal it
read back, and the results table. The example is picked the same way every time, the table comes
from facts/FACTS.json, and the writer refuses when the records and FACTS disagree. With --check,
exit 1 if the committed page is not what a fresh run gives.

    uv run python scripts/write_model_test_md.py [--path FILE] [--check]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from fractions import Fraction
from pathlib import Path
from statistics import median
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path("docs/model-test.md")
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from everyheir.families import load_family  # noqa: E402
from everyheir.modeltest.facts import aliases, question_id  # noqa: E402
from everyheir.modeltest.tools import TOOLS  # noqa: E402
from write_readme_results import MODEL_NAMES, load, records_dir  # noqa: E402

STATED = "stated_where_undecided"


def arm_a_example(runs: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    alone = sorted(
        (run for run in runs if (run["set"], run["arm"]) == ("held-out", "A")),
        key=lambda run: (run["family"], run["run"]),
    )
    for run in alone:
        if run["status"] != "scored":
            continue
        for answer in run["scored"]:
            if answer["outcome"] == STATED:
                if answer["court_figure"] is not True or answer["right"] is not False:
                    raise ValueError(
                        "the arm A example must give the court's figure and score wrong"
                    )
                return run, answer
    raise ValueError("there is no arm A example of a share stated where the facts don't decide")


def stated_fraction(run: dict[str, Any], target: dict[str, Any], alias: str) -> str:
    entries = json.loads(run["reply_text"])["answers"]
    matches = [entry for entry in entries if entry["target_id"] == alias]
    if len(matches) != 1:
        raise ValueError(f"{target['id']} needs one arm A reply for {alias}")
    entry = matches[0]
    num, den = entry["num"], entry["den"]
    if (
        type(num) is not int
        or type(den) is not int
        or den <= 0
        or entry["refusal_code"] is not None
    ):
        raise ValueError(f"{target['id']} needs a fraction in the arm A reply")
    if Fraction(num, den) != Fraction(*target["court"]):
        raise ValueError(f"{target['id']} does not give the court's figure in the arm A reply")
    return f"{num}/{den}"


def arm_b_reply(
    run: dict[str, Any], target: dict[str, Any], accepted: list[str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    target_id = target["id"]
    error = f"arm B needs an accepted refusal for {target_id} in run {run['run']}"
    score: dict[str, Any] = next((row for row in run["scored"] if row["target"] == target_id), {})
    answer: dict[str, Any] = next((row for row in run["answers"] if row["target"] == target_id), {})
    if score.get("outcome") != "refused_accepted" or score.get("right") is not True:
        raise ValueError(error)
    codes = set(accepted).intersection(answer.get("codes", []))
    if not codes or answer.get("share") is not None:
        raise ValueError(error)

    _, tracts = aliases(load_family(ROOT / "families" / f"{run['family']}.json"))
    read_input = {"tract": tracts[target["tract"]], "as_of": target["as_of"]}
    reply: dict[str, Any] = next(
        (
            call["reply"]
            for call in reversed(run["output"])
            if call["tool"] == "read_holdings" and call["input"] == read_input
        ),
        {},
    )
    if not codes.intersection(item["code"] for item in reply.get("refused", [])):
        raise ValueError(f"{error} in the read_holdings reply")
    return reply, score


def example_lines(runs: list[dict[str, Any]], scoring: dict[str, Any]) -> list[str]:
    alone, answer = arm_a_example(runs)
    family, number, target_id = alone["family"], alone["run"], answer["target"]
    case = next(case for case in scoring["held_out"] if case["family"] == family)
    index, target = next(
        (i, target) for i, target in enumerate(case["targets"], 1) if target["id"] == target_id
    )
    accepted = target["truth"].get("cannot_determine", [])
    if "survivorship_unclear" not in accepted:
        raise ValueError(f"{target_id} must accept a refusal about who died first")
    share = stated_fraction(alone, target, question_id(index))
    graph = next(
        (
            run
            for run in runs
            if (run["set"], run["arm"], run["family"], run["run"], run["status"])
            == ("held-out", "B", family, number, "scored")
        ),
        None,
    )
    if graph is None:
        raise ValueError(f"arm B needs a scored run for {family}, run {number}")
    reply, score = arm_b_reply(graph, target, accepted)
    accepted_text = " or ".join(f"`{code}`" for code in accepted)
    reference = f"Family `{family}`, run `{number}`, target `{target_id}`."
    return [
        "## One question the facts don't decide",
        "",
        "### Arm A worked alone",
        "",
        reference,
        f"Arm A gave `{share}`, the court's figure"
        f" (`court_figure: {json.dumps(answer['court_figure'])}`).",
        f"The scorer marked it wrong (`{answer['outcome']}`).",
        f"The right answer was to stop with {accepted_text}.",
        "The facts don't say who died first.",
        "",
        "### Arm B entered the same facts",
        "",
        reference,
        "The calls are in the order Claude sent them. Each shows its tool and every input"
        " that has a value, except the display names.",
        "",
        *[call_line(i, call) for i, call in enumerate(graph["output"], 1)],
        "",
        "`read_holdings` returned this reply.",
        "",
        "```json",
        json.dumps(reply, indent=2),
        "```",
        "",
        f"The scorer marked `{target_id}` as `{score['outcome']}`"
        f" (`right: {json.dumps(score['right'])}`).",
    ]


def call_line(number: int, call: dict[str, Any]) -> str:
    args = {
        key: value
        for key, value in call["input"].items()
        if value is not None and key not in {"name", "tract_name"}
    }
    return f"{number}. `{call['tool']}` `{json.dumps(args)}`"


def check_table(facts: dict[str, Any], runs: list[dict[str, Any]], scoring: dict[str, Any]) -> None:
    decided = {
        target["id"]: "share" in target["truth"]
        for case in scoring["held_out"]
        for target in case["targets"]
    }
    for arm in ("A", "B"):
        held = [run for run in runs if (run["set"], run["arm"]) == ("held-out", arm)]
        scored = [run for run in held if run["status"] == "scored"]
        if not scored:
            raise ValueError(f"arm {arm} has no scored held-out runs")
        answers = [answer for run in scored for answer in run["scored"]]
        right = Counter(answer["outcome"] for answer in answers if answer["right"])
        decided_total = sum(decided[answer["target"]] for answer in answers)
        spent = round(sum(run["usd"] for run in held), 6)
        counts = {
            "decided_right": right["matched"],
            "decided_total": decided_total,
            "open_refused": right["refused_accepted"],
            "open_total": len(answers) - decided_total,
            STATED: sum(answer["outcome"] == STATED for answer in answers),
            "cost_usd": f"{spent:.2f}",
            "p50_seconds": f"{median(run['seconds'] for run in scored):.1f}",
        }
        for key, actual in counts.items():
            fact = f"model_test.full.held_out.{arm}.{key}"
            if facts[fact]["value"] != actual:
                raise ValueError(f"{fact} differs between FACTS and the recorded runs")


def table_lines(facts: dict[str, Any]) -> list[str]:
    def cell(arm: str, template: str) -> str:
        prefix = f"model_test.full.held_out.{arm}."
        values = {
            key.removeprefix(prefix): fact["value"]
            for key, fact in facts.items()
            if key.startswith(prefix)
        }
        return template.format(**values)

    rows = [
        ("Matched the court where the recorded facts decide", "{decided_right} of {decided_total}"),
        ("Stopped where the recorded facts don't decide", "{open_refused} of {open_total}"),
        ("Gave a figure the recorded facts don't support", "{stated_where_undecided}"),
        ("Cost of the held-out runs", "${cost_usd}"),
        ("Median seconds per run", "{p50_seconds}"),
    ]
    return [
        "| Held-out answers | Alone | With the graph |",
        "| --- | --- | --- |",
        *(
            f"| {label} | {cell('A', template)} | {cell('B', template)} |"
            for label, template in rows
        ),
    ]


def render(facts: dict[str, Any], runs: list[dict[str, Any]], scoring: dict[str, Any]) -> str:
    example = example_lines(runs, scoring)
    check_table(facts, runs, scoring)

    def fact(key: str) -> Any:
        return facts[f"model_test.{key}"]["value"]

    full_record = (records_dir(facts) / "runs.json").relative_to(ROOT).as_posix()
    model = MODEL_NAMES[fact("full.model")]
    return "\n".join(
        [
            "<!-- Written by scripts/write_model_test_md.py. Don't edit it by hand."
            " Run `uv run python scripts/write_model_test_md.py`. -->",
            "",
            "# The Every Heir model test",
            "",
            f"Does {model} answer more inheritance questions correctly when it uses Every Heir's"
            " graph?",
            "The cases concern land in Georgia that passed after a death without a will.",
            "Both arms get the same facts, rule text and questions.",
            "The facts come from the family files. A separate Claude Code agent encoded the"
            " held-out ones from their opinions.",
            "",
            "- Arm A works out each share alone. It gives a fraction or a code for why it stopped.",
            f"- Arm B uses {len(TOOLS)} tools to enter the facts into Every Heir's graph."
            " The scorer reads the answers from that graph.",
            "",
            f"Commit `{fact('registration')}` registered the test before the first held-out call."
            " See the [test plan](../eval/PREREG.md).",
            "",
            *example,
            "",
            "## Results on the held-out cases",
            "",
            f"The full test ran each arm {fact('full.runs_per_case')} times per case."
            f" The held-out set covered {fact('held_out.families')} families and"
            f" {fact('held_out.targets')} court figures.",
            "",
            *table_lines(facts),
            "",
            "Reed v. Norman was the development case."
            f" Arm A matched {fact('full.development.A.decided_right')} of"
            f" {fact('full.development.A.decided_total')} answers and arm B matched"
            f" {fact('full.development.B.decided_right')} of"
            f" {fact('full.development.B.decided_total')}.",
            f"The pilot made {fact('pilot.runs')} runs for ${fact('pilot.usd')}.",
            "",
            "## Check it yourself",
            "",
            "Run this from the repo root.",
            "",
            "```bash",
            "uv run everyheir model-test --check",
            "```",
            "",
            "See the [full run](../" + full_record + "), the [record sets](../eval/records/),"
            " and the [scoring rules](../eval/scoring.json).",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="write_model_test_md.py")
    parser.add_argument("--check", action="store_true", help="compare the page without writing")
    parser.add_argument("--path", type=Path, default=ROOT / OUTPUT, help="the page")
    args = parser.parse_args(argv)
    try:
        text = render(*load())
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    if args.check:
        if not args.path.is_file() or args.path.read_text(encoding="utf-8") != text:
            print(f"{args.path.name} is stale: run scripts/write_model_test_md.py", file=sys.stderr)
            return 1
        print(f"{args.path.name} is current")
        return 0
    args.path.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
