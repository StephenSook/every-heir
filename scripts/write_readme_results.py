"""Write the README's results block between its RESULTS markers: the sealed blind court check,
an equal split on the same figures, the development case, and the model test's held-out answers
alone and with the graph. Every number comes from facts/FACTS.json, and each held-out share
carries its 95% Wilson interval. The sentence on the figures
Claude stated alone is checked against the committed model-test records and eval/scoring.json:
it is written only while those records show it. With --check, exit 1 if the README's block is
not what a fresh run gives.

    uv run python scripts/write_readme_results.py [--path FILE] [--check]
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
START, END = "<!-- RESULTS:START -->", "<!-- RESULTS:END -->"
FLAT_START, FLAT_END = "<!-- FLAT-LOOKUP:START -->", "<!-- FLAT-LOOKUP:END -->"
WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}
HEADING = "### Answers the recorded facts support"
MODEL_NAMES = {"claude-opus-5-5": "Claude Opus 5.5"}
Z95 = 1.959963984540054  # the two-sided 95% point of the normal distribution


def wilson(k: int, n: int) -> tuple[float, float]:
    """The 95% Wilson score interval for k of n."""
    if n <= 0 or not 0 <= k <= n:
        raise ValueError(f"no interval for {k} of {n}")
    p, z2 = k / n, Z95 * Z95
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z95 * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def interval(k: int, n: int) -> str:
    low, high = wilson(int(k), int(n))
    return f"{low:.0%} to {high:.0%}"


def records_dir(facts: dict[str, Any]) -> Path:
    """The full run's record folder, as FACTS names it in that run's source."""
    source = str(facts["model_test.full.runs"]["source"])
    name = source.split("(eval/records/", 1)[1].split(",", 1)[0].split(")", 1)[0]
    return ROOT / "eval" / "records" / name


def stated_alone_without_survival(runs: list[dict[str, Any]], scoring: dict[str, Any]) -> int:
    """How many held-out answers Claude stated alone where the recorded facts don't decide the
    share. Each one must be the court's figure on a target whose only right answer is a refusal
    because nobody knows who died first, or this raises."""
    truth = {t["id"]: t["truth"] for f in scoring["held_out"] for t in f["targets"]}
    count = 0
    for run in runs:
        if run["set"] != "held-out" or run["arm"] != "A":
            continue
        for answer in run["scored"]:
            if answer["outcome"] != "stated_where_undecided":
                continue
            if not answer["court_figure"]:
                raise ValueError(f"{answer['target']}: a stated figure that isn't the court's")
            if truth[answer["target"]] != {"cannot_determine": ["survivorship_unclear"]}:
                raise ValueError(
                    f"{answer['target']}: undecided for a reason besides who died first"
                )
            count += 1
    return count


def render_block(facts: dict[str, Any], runs: list[dict[str, Any]], scoring: dict[str, Any]) -> str:
    def fact(key: str) -> Any:
        if key not in facts:
            raise ValueError(f"facts/FACTS.json has no {key}: run scripts/make_facts.py")
        return facts[key]["value"]

    def arm(name: str, key: str) -> Any:
        return fact(f"model_test.full.held_out.{name}.{key}")

    figures = fact("court.sealed.figures")
    if fact("court.rerun.figures") != figures:
        raise ValueError("the equal split's figures are not the sealed check's figures")
    model = fact("model_test.full.model")
    if model not in MODEL_NAMES:
        raise ValueError(f"no display name for {model}")
    stated = arm("A", "stated_where_undecided")
    if arm("A", "court_figure_stated") != stated:
        raise ValueError("not every figure Claude stated alone was the court's")
    if stated_alone_without_survival(runs, scoring) != stated:
        raise ValueError("the records and FACTS count the figures Claude stated alone differently")
    if arm("B", "open_refused") != arm("B", "open_total"):
        raise ValueError("the graph did not stop on every answer the facts don't decide")

    def both(show: Any) -> str:
        return f"| {show('A')} | {show('B')} |"

    def share(k: Any, n: Any) -> str:
        return f"{k} of {n} ({interval(k, n)})"

    rows = [
        (
            "Matched the court where the recorded facts decide",
            lambda a: share(arm(a, "decided_right"), arm(a, "decided_total")),
        ),
        (
            "Stopped where the recorded facts don't decide",
            lambda a: share(arm(a, "open_refused"), arm(a, "open_total")),
        ),
        (
            "Gave a figure the recorded facts don't support",
            lambda a: arm(a, "stated_where_undecided"),
        ),
        ("Cost of the held-out runs", lambda a: f"${arm(a, 'cost_usd')}"),
        ("Median seconds per run", lambda a: arm(a, "p50_seconds")),
    ]
    lines = [
        START,
        HEADING,
        "",
        "| Court check | Result |",
        "| --- | --- |",
        f"| Sealed blind test: {fact('court.sealed.families')} held-out Georgia court cases, the"
        f" engine's predictions committed in `{fact('court.sealed.commit')}` before the court's"
        f" answer file was added | {fact('court.sealed.matched')} of {figures}"
        f" court-decided figures matched, {fact('court.sealed.mismatched')} mismatched,"
        f" {fact('court.sealed.refused')} refused. 95% intervals: matched"
        f" {interval(fact('court.sealed.matched'), figures)}, mismatched"
        f" {interval(fact('court.sealed.mismatched'), figures)} |",
        f"| An equal split among the descendants, on the same {figures} figures"
        f" | {fact('court.rerun.equal_split_matched')} of {figures} matched"
        f" ({interval(fact('court.rerun.equal_split_matched'), figures)}) |",
        f"| Reed v. Norman, the development case | {fact('court.development.matched')} of"
        f" {fact('court.development.figures')} court-decided figures matched |",
        "",
        f"{MODEL_NAMES[model]} (`{model}`) on {fact('model_test.held_out.families')} of those"
        f" held-out families ({fact('model_test.held_out.targets')} court figures),"
        f" {fact('model_test.full.runs_per_case')} runs per case and arm, alone and entering the"
        " facts into the graph:",
        "",
        "| Held-out answers | Alone | With the graph |",
        "| --- | --- | --- |",
        *(f"| {label} {both(show)}" for label, show in rows),
        "",
        "Ranges are 95% Wilson intervals. They treat every figure and run as independent. Figures"
        " from one family aren't, and neither are the runs of one case, so the true ranges are"
        " wider. The development case has none, since the engine was built against it.",
        "",
        f"On those {stated}, Claude alone gave the court's own figure. The facts it was given don't"
        " say who died first, so the right answer was to stop. With the graph, Claude entered the"
        f" facts and the graph stopped on all {arm('B', 'open_total')} and named the reason.",
        "",
        "Every number here is written from [facts/FACTS.json](facts/FACTS.json) by"
        " `scripts/write_readme_results.py`, and its `--check` fails when they drift. The model"
        f" test was registered in `{fact('model_test.registration')}` before any held-out call"
        " ([eval/PREREG.md](eval/PREREG.md)), and `uv run everyheir model-test --check` checks"
        " the committed records.",
        END,
    ]
    return "\n".join(lines)


def render_flat(facts: dict[str, Any]) -> str:
    """The sentence on what a one-level lookup misses, from the flat.* facts."""

    def fact(key: str) -> Any:
        return facts[key]["value"]

    owners = fact("flat.reed.owners")
    return "\n".join(
        [
            FLAT_START,
            f"In Reed v. Norman, a one-level lookup of the first holder's heirs finds"
            f" {fact('flat.reed.one_level_owners')} of the {owners} owners and gives"
            f" {fact('flat.reed.multi_path_owner')} {fact('flat.reed.multi_path_one_level_share')}."
            f" Following every death finds all {owners} and gives him"
            f" {fact('flat.reed.multi_path_share')} by {WORDS[fact('flat.reed.multi_path_paths')]}"
            f" paths. The other {WORDS[fact('flat.other_settled_families')]} settled court families"
            " have one settled death each, so one level is enough there.",
            FLAT_END,
        ]
    )


def render_flat_into(readme: str, facts: dict[str, Any]) -> str:
    if readme.count(FLAT_START) != 1 or readme.count(FLAT_END) != 1:
        raise ValueError(f"the README needs one {FLAT_START} and one {FLAT_END}")
    head, rest = readme.split(FLAT_START, 1)
    _, tail = rest.split(FLAT_END, 1)
    return head + render_flat(facts) + tail


def load(root: Path = ROOT) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    facts = json.loads((root / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    runs = json.loads((records_dir(facts) / "runs.json").read_text(encoding="utf-8"))
    scoring = json.loads((root / "eval" / "scoring.json").read_text(encoding="utf-8"))
    return facts, runs, scoring


def render(readme: str, block: str) -> str:
    if readme.count(START) != 1 or readme.count(END) != 1:
        raise ValueError(f"the README needs one {START} and one {END}")
    head, rest = readme.split(START, 1)
    _, tail = rest.split(END, 1)
    return head + block + tail


def main(argv: list[str]) -> int:
    target = README
    if argv[:1] == ["--path"] and len(argv) >= 2:
        target, argv = Path(argv[1]), argv[2:]
    if argv not in ([], ["--check"]):
        print("usage: write_readme_results.py [--path FILE] [--check]", file=sys.stderr)
        return 2
    current = target.read_text(encoding="utf-8")
    inputs = load()
    text = render_flat_into(render(current, render_block(*inputs)), inputs[0])
    if argv == ["--check"]:
        if current != text:
            print(
                f"{target.name}'s results block is stale: run scripts/write_readme_results.py",
                file=sys.stderr,
            )
            return 1
        print(f"{target.name}'s results block is current")
        return 0
    target.write_text(text, encoding="utf-8")
    print(f"wrote the results block in {target.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
