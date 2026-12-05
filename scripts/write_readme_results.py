"""Write the README's two results blocks. Between its RESULTS markers, at the top: the sealed
blind court check, an equal split on the same figures, the development case, and a plain gloss
of the refusals. Between its MODEL-RESULTS markers, in "The model test": the model test's
held-out answers alone and with the graph. Every number comes from facts/FACTS.json, and each
held-out share carries its 95% Wilson interval. The sentence on the figures Claude stated alone
is checked against the committed model-test records and eval/scoring.json: it is written only
while those records show it. With --check, exit 1 if a block is not what a fresh run gives.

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
MODEL_START, MODEL_END = "<!-- MODEL-RESULTS:START -->", "<!-- MODEL-RESULTS:END -->"
# Each refusal reason in plain words, for the gloss under the blind test, said as
# docs/refusals.json says it. A reason with no entry stops the writer, so a new code can't
# reach the page without its words.
PLAIN = {
    "survivorship_unclear": "the record doesn't show whether an heir outlived the person who died",
    "election_unknown": "it doesn't say whether the widow took dower or a child's part",
    "spouse_not_covered": "that era's rule covers only widows and the spouse isn't recorded as one",
}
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


def _fact_reader(facts: dict[str, Any]) -> Any:
    def fact(key: str) -> Any:
        if key not in facts:
            raise ValueError(f"facts/FACTS.json has no {key}: run scripts/make_facts.py")
        return facts[key]["value"]

    return fact


def cases_clause(facts: dict[str, Any]) -> str:
    """Why 8 held-out cases give 7 figures, and why the model test uses 5 of them. Written only
    while the facts agree: the model test's families are the cases with a decided figure, and
    its targets are those figures. tests/test_readme_results.py checks the family names."""
    fact = _fact_reader(facts)
    families, none = fact("court.sealed.families"), fact("court.sealed.families_no_decided_figure")
    figures, used = fact("court.sealed.figures"), fact("model_test.held_out.families")
    if families - none != used:
        raise ValueError("the model test's families aren't the cases with a decided figure")
    if fact("model_test.held_out.targets") != figures:
        raise ValueError("the model test's targets aren't the figures the court decided")
    return (
        f"In plain words: {none} of the {families} cases have no figure the court decided, so the"
        f" {figures} figures come from the other {used}, and those {used} are the families the"
        " model test uses."
    )


def refused_gloss(facts: dict[str, Any]) -> str:
    """The blind test's refusals in plain words: how many it answered, how many were wrong, and
    why it refused each of the rest. A figure can carry two reasons, so the reasons can add up
    to more than the refused figures, and the gloss says how many carry two."""
    fact = _fact_reader(facts)
    figures, matched = fact("court.sealed.figures"), fact("court.sealed.matched")
    mismatched, refused = fact("court.sealed.mismatched"), fact("court.sealed.refused")
    prefix = "court.sealed.refused."
    reasons = sorted(
        ((k.removeprefix(prefix), v["value"]) for k, v in facts.items() if k.startswith(prefix)),
        key=lambda item: (-item[1], item[0]),
    )
    unknown = [code for code, _ in reasons if code not in PLAIN]
    if unknown:
        raise ValueError(f"no plain words for the refusal reason {unknown[0]}")
    excess = sum(n for _, n in reasons) - refused
    if excess < 0:
        raise ValueError("the refusal reasons count fewer figures than were refused")
    answered = matched + mismatched
    wrong = (
        "none of its answers was wrong"
        if mismatched == 0
        else f"{mismatched} of its answers {'was' if mismatched == 1 else 'were'} wrong"
    )
    named = [f"{PLAIN[code]} ({n})" for code, n in reasons]
    named[0] = named[0][:-1] + (" figures)" if reasons[0][1] != 1 else " figure)")
    listed = (
        named[0]
        if len(named) == 1
        else ", ".join(named[:-1]) + (", and " if len(named) > 2 else " and ") + named[-1]
    )
    two = {0: "", 1: " One figure has two of these reasons."}.get(
        excess, f" {str(WORDS.get(excess, excess)).capitalize()} figures have two of these reasons."
    )
    return (
        f"On those {figures} the engine answered {answered}, and {wrong}. It refused the other"
        f" {refused} and named why: {listed}.{two} Refusing is the right answer when the record"
        " doesn't decide a share."
    )


def render_block(facts: dict[str, Any], runs: list[dict[str, Any]], scoring: dict[str, Any]) -> str:
    """The court results at the top of the README, with the plain gloss."""
    fact = _fact_reader(facts)
    figures = fact("court.sealed.figures")
    if fact("court.rerun.figures") != figures:
        raise ValueError("the equal split's figures are not the sealed check's figures")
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
        f"{cases_clause(facts)} {refused_gloss(facts)}",
        "",
        "Ranges are 95% Wilson intervals. They treat every figure as independent. Figures from"
        " one family aren't, so the true ranges are wider. The development case has none, since"
        " the engine was built against it.",
        "",
        f"How Claude does on {fact('model_test.held_out.families')} of these held-out cases, alone"
        " and entering the facts into the graph, is in [The model test](#the-model-test)."
        " Every number here is written from"
        " [facts/FACTS.json](facts/FACTS.json) by `scripts/write_readme_results.py`, and its"
        " `--check` fails when they drift.",
        END,
    ]
    return "\n".join(lines)


def render_model_block(
    facts: dict[str, Any], runs: list[dict[str, Any]], scoring: dict[str, Any]
) -> str:
    """The model test's results, in its own section below the graph story."""
    fact = _fact_reader(facts)

    def arm(name: str, key: str) -> Any:
        return fact(f"model_test.full.held_out.{name}.{key}")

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
        MODEL_START,
        f"{MODEL_NAMES[model]} (`{model}`) on {fact('model_test.held_out.families')} of the"
        f" {fact('court.sealed.families')} held-out families"
        f" ({fact('model_test.held_out.targets')} court figures),"
        f" {fact('model_test.full.runs_per_case')} runs per case and arm, alone and entering the"
        " facts into the graph:",
        "",
        "| Held-out answers | Alone | With the graph |",
        "| --- | --- | --- |",
        *(f"| {label} {both(show)}" for label, show in rows),
        "",
        "Ranges are 95% Wilson intervals. They treat every figure and run as independent. Figures"
        " from one family aren't, and neither are the runs of one case, so the true ranges are"
        " wider.",
        "",
        f"In {stated} of the {arm('A', 'open_total')} answers where the recorded facts don't"
        " decide the share, Claude alone still printed a number. Each time the number matched the"
        " court's, but the facts Claude was given don't say who died first, so they don't support"
        " any number and the right answer was to stop. The court decided from the whole case, and"
        " Claude saw only those recorded facts, never the opinion. With the graph, Claude entered"
        " the same facts, and the engine refused all"
        f" {arm('B', 'open_total')} and named the missing fact.",
        "",
        "Every number here is written from [facts/FACTS.json](facts/FACTS.json) by"
        " `scripts/write_readme_results.py`, and its `--check` fails when they drift. The model"
        f" test was registered in `{fact('model_test.registration')}` before any held-out call"
        " ([eval/PREREG.md](eval/PREREG.md)), and `uv run everyheir model-test --check` checks"
        " the committed records.",
        MODEL_END,
    ]
    return "\n".join(lines)


def render_blocks(
    facts: dict[str, Any], runs: list[dict[str, Any]], scoring: dict[str, Any]
) -> tuple[str, str]:
    return render_block(facts, runs, scoring), render_model_block(facts, runs, scoring)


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


def _between(readme: str, start: str, end: str, block: str) -> str:
    if readme.count(start) != 1 or readme.count(end) != 1:
        raise ValueError(f"the README needs one {start} and one {end}")
    head, rest = readme.split(start, 1)
    _, tail = rest.split(end, 1)
    return head + block + tail


def render(readme: str, block: str) -> str:
    return _between(readme, START, END, block)


def render_model(readme: str, block: str) -> str:
    return _between(readme, MODEL_START, MODEL_END, block)


def main(argv: list[str]) -> int:
    target = README
    if argv[:1] == ["--path"] and len(argv) >= 2:
        target, argv = Path(argv[1]), argv[2:]
    if argv not in ([], ["--check"]):
        print("usage: write_readme_results.py [--path FILE] [--check]", file=sys.stderr)
        return 2
    current = target.read_text(encoding="utf-8")
    inputs = load()
    court, model = render_blocks(*inputs)
    text = render_flat_into(render_model(render(current, court), model), inputs[0])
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
