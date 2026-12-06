"""Write the README's two results blocks. Between its RESULTS markers, at the top: one plain
sentence on the held-out court test, then the table (the held-out test, an equal split on the
same figures, the development case), why it refused, what was sealed, and the intervals. Between
its MODEL-RESULTS markers, in "The model test": the model test's held-out answers alone and with
the graph. Between its STORE markers, in "How it uses Relate": the committed store's size and how
many rule eras are checked. Every number comes from facts/FACTS.json, and each held-out share
carries its 95% Wilson interval. The sentence on the figures Claude stated alone
is checked against the committed model-test records and eval/scoring.json: it is written only
while those records show it. With --check, exit 1 if a block is not what a fresh run gives.

    uv run python scripts/write_readme_results.py [--path FILE] [--check]
"""

from __future__ import annotations

import json
import math
import sys
from datetime import date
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
STORE_START, STORE_END = "<!-- STORE:START -->", "<!-- STORE:END -->"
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


def day(iso: str) -> str:
    """An ISO date as the README writes one: "December 2, 2026"."""
    when = date.fromisoformat(iso)
    return f"{when:%B} {when.day}, {when.year}"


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
        f"{none} of the {families} cases have no figure the court decided, so the {figures}"
        f" figures come from the other {used}. Those {used} are the families the model test uses."
    )


def lead(facts: dict[str, Any]) -> str:
    """The held-out result in one plain sentence a judge can repeat, then the refusals and the
    wrong answers, each said only while the facts show it."""
    fact = _fact_reader(facts)
    families, figures = fact("court.sealed.families"), fact("court.sealed.figures")
    matched, mismatched = fact("court.sealed.matched"), fact("court.sealed.mismatched")
    refused = fact("court.sealed.refused")
    if matched + mismatched + refused != figures:
        raise ValueError("the held-out figures don't add up to matched, mismatched and refused")
    answered = matched + mismatched
    if mismatched:
        got = f" and got {matched} right and {mismatched} wrong"
    elif matched:
        got = " and got it right" if matched == 1 else f" and got all {matched} right"
    else:
        got = ""
    said = [
        f"Checked on {families} Georgia court cases: the engine answered"
        f" {answered or 'none'} of the {figures} court figures{got}."
    ]
    if refused:
        which = "the other" if answered else "all"
        said.append(f"It refused {which} {refused} and named the missing fact.")
    if mismatched == 0:
        said.append("It gave no wrong answer.")
    return " ".join(said)


def refused_gloss(facts: dict[str, Any]) -> str:
    """Why the held-out test refused each figure it refused, in plain words. A figure can carry
    two reasons, so the reasons can add up to more than the refused figures, and the gloss says
    how many carry two."""
    fact = _fact_reader(facts)
    refused = fact("court.sealed.refused")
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
    return f"The engine refused {refused} because {listed}.{two}"


SEALED_HASHES = ("engine_sha256", "rules_sha256", "answers_sha256")


def sealed_hashes(root: Path = ROOT) -> None:
    """The sentence on what was sealed names three hashes: stop unless the sealed record holds
    each one."""
    sealed = json.loads((root / "results" / "held-out-sealed.json").read_text(encoding="utf-8"))
    missing = [key for key in SEALED_HASHES if not str(sealed.get(key) or "").strip()]
    if missing:
        raise ValueError(f"results/held-out-sealed.json has no {missing[0]}")


# Who encoded each set of families, as each family file's encoded_by says. The sentence below
# names both, so it stops unless every family file still says the same.
ENCODED_BY = {"held-out": "held-out agent", "development": "builder session"}
ANSWERS = "held-out-answers.json"
# The one development case the sentence names.
DEVELOPMENT = "reed-v-norman"


def encoders(held_out: int, root: Path = ROOT) -> None:
    """Stop unless every family file names one of the two sets and that set's encoder, and the
    held-out files number as many as the sentence says."""
    seen: dict[str, int] = {}
    for path in sorted((root / "families").glob("*.json")):
        # The court's answer file is never opened here, under its own name or through a link.
        if path.name == ANSWERS:
            continue
        if path.is_symlink():
            raise ValueError(f"families/{path.name} is a link, so it isn't read")
        family = json.loads(path.read_text(encoding="utf-8"))
        kind = family.get("set") if isinstance(family, dict) else None
        if kind not in ENCODED_BY:
            raise ValueError(f"families/{path.name} names no set the sentence covers")
        if family.get("encoded_by") != ENCODED_BY[kind]:
            raise ValueError(
                f"families/{path.name} says it was encoded by {family.get('encoded_by')!r},"
                f" not {ENCODED_BY[kind]!r}"
            )
        seen[kind] = seen.get(kind, 0) + 1
        if kind == "development" and family.get("id") != DEVELOPMENT:
            raise ValueError(
                f"families/{path.name} is development, but the sentence names only {DEVELOPMENT}"
            )
    if seen.get("held-out") != held_out or seen.get("development") != 1:
        raise ValueError(f"the family files' sets don't match the sentence: {seen}")


def render_block(facts: dict[str, Any], runs: list[dict[str, Any]], scoring: dict[str, Any]) -> str:
    """The court results at the top of the README: one plain sentence first, then the table, why
    it refused, what was sealed and when, and the intervals last."""
    fact = _fact_reader(facts)
    figures = fact("court.sealed.figures")
    # The split-check row says every family settled the same or refused the same way, which
    # holds only when every one matched.
    if fact("split_check.matched") != fact("split_check.families"):
        raise ValueError("the split check's row says every family matched, and not every one did")
    if fact("court.rerun.figures") != figures:
        raise ValueError("the equal split's figures are not the sealed check's figures")
    sealed_hashes()
    encoders(fact("court.sealed.families"))
    matched, mismatched = fact("court.sealed.matched"), fact("court.sealed.mismatched")
    split = fact("court.rerun.equal_split_matched")
    lines = [
        START,
        HEADING,
        "",
        lead(facts),
        "",
        "| Court check | Result |",
        "| --- | --- |",
        f"| Held-out test: {fact('court.sealed.families')} Georgia court cases | {matched} of"
        f" {figures} court figures matched, {mismatched} wrong, {fact('court.sealed.refused')}"
        " refused |",
        f"| An equal split among the descendants, on the same {figures} figures | {split} of"
        f" {figures} matched |",
        f"| Reed v. Norman, the development case | {fact('court.development.matched')} of"
        f" {fact('court.development.figures')} court figures matched |",
        f"| {fact('split_check.families'):,} generated family trees, each worked out again by a"
        " plain recursive walk without the graph"
        f" | {fact('split_check.matched'):,} of {fact('split_check.families'):,} matched:"
        f" {fact('split_check.settled')} settled with the same {fact('split_check.shares'):,}"
        f" shares, {fact('split_check.refused')} refused for the same reason |",
        "",
        f"{cases_clause(facts)} {refused_gloss(facts)}",
        "",
        "What was sealed: the engine's predictions were committed in"
        f" `{fact('court.sealed.commit')}` on {day(fact('court.sealed.committed_on'))}, with"
        " SHA-256 hashes of the engine, the rules and the court's answer file, before that answer"
        " file was added to the repo. The opinions, which state the court's figures, were already"
        " in `sources/`. So the predictions came before the answer file, not before anyone could"
        " read the cases.",
        "",
        f"Who encoded the cases: a separate Claude Code agent found the"
        f" {fact('court.sealed.families')} held-out cases and wrote their facts from the opinions,"
        " with the court's figures only in the answer file. Reed v. Norman was encoded in the"
        " Claude Code session I built the engine in. Each family file's `encoded_by` says which.",
        "",
        f"95% Wilson intervals: matched {interval(matched, figures)}, wrong"
        f" {interval(mismatched, figures)}, and the equal split {interval(split, figures)}. They"
        " treat every figure as independent. Figures from one family aren't, so the true ranges"
        " are wider. The development case has none, since the engine was built against it.",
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
        f"{MODEL_NAMES[model]} (`{model}`) on the {fact('model_test.held_out.families')}"
        f" held-out families with a figure a court decided"
        f" ({fact('model_test.held_out.targets')} figures; the other"
        f" {fact('court.sealed.families') - fact('model_test.held_out.families')} have none),"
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


# Who may make the recorded check behind a checked era, as the fact says it. The store sentence
# names both, so it's written only while the fact still counts both.
CHECKERS = ("a Claude session Stephen delegated the check to", "Stephen's own read")


def render_store(facts: dict[str, Any]) -> str:
    """The committed store's size and the rule eras behind it, from the graph.* and rules.*
    facts, said in plain words."""
    fact = _fact_reader(facts)
    eras, checked = fact("rules.eras"), fact("rules.eras_checked")
    if not 0 < checked <= eras:
        raise ValueError(f"{checked} checked eras of {eras} can't be said this way")
    what = str(facts["rules.eras_checked"]["what"])
    if not all(checker in what for checker in CHECKERS):
        raise ValueError("rules.eras_checked no longer counts the checks this sentence names")
    other = eras - checked
    which = {0: "", 1: "the other one", 2: "either of the other 2"}.get(
        other, f"any of the other {other}"
    )
    refused = f" By default the engine refuses a death that falls in {which}." if other else ""
    return "\n".join(
        [
            STORE_START,
            "The committed store, `data/every-heir.rl`, holds Reed v. Norman's family with the"
            " Georgia rule eras and the statute lines they quote: "
            f"{fact('graph.nodes')} nodes and {fact('graph.relationships')} relationships of"
            f" {fact('graph.relationship_types')} types. The rules file has {eras} Georgia rule"
            f" eras, and {checked} of them are checked: their quotes match the source text, and"
            " each has a recorded check, either my own read or a cross-check against a second"
            f" copy by a Claude session I handed the check to.{refused}",
            STORE_END,
        ]
    )


def render_store_into(readme: str, facts: dict[str, Any]) -> str:
    return _between(readme, STORE_START, STORE_END, render_store(facts))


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
    text = render_store_into(text, inputs[0])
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
