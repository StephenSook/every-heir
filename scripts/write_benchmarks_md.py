"""Write the timing page and the README timing block from the recorded runs.

Use --check to compare both files without writing them.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/write_benchmarks_md.py"
RECORD = "benchmarks/time-to-first-answer.json"
START, END = "<!-- TIMING:START -->", "<!-- TIMING:END -->"
TIMES = ("first_answer_seconds", "sealed_line_seconds", "total_seconds")

# getconf _NPROCESSORS_ONLN on the machine that made this timing record.
TIMED_CORES = {("de3ccee1011621c450520a6759d8df908e20088d", "Apple M5 Pro, 48 GB, macOS 27.0"): 15}

type Facts = dict[str, dict[str, int | str]]
type Modes = dict[str, dict[str, Any]]


def render_block(facts: Facts) -> str:
    warm = "quickstart.warm."
    cold = "quickstart.cold."
    first = facts[warm + "first_answer_seconds"]["value"]
    total = facts[warm + "total_seconds"]["value"]
    sentence = f"In a fresh clone with uv's cache warm, the first answer printed after {first} s"
    sentence += f" and the whole run took {total} s"
    commit, count = (facts[warm + field]["value"] for field in ("commit", "runs"))
    detail = f"{count} runs at commit `{commit}`"
    if cold + "first_answer_seconds" in facts:
        first = facts[cold + "first_answer_seconds"]["value"]
        sentence += f", and an empty uv cache took {first} s to the first answer"
        cold_commit, cold_count = (facts[cold + field]["value"] for field in ("commit", "runs"))
        if (commit, count) == (cold_commit, cold_count):
            detail = f"{count} runs per cache mode at commit `{commit}`"
        else:
            detail += (
                f" with a warm cache and {cold_count} runs at `{cold_commit}` with an empty cache"
            )
    machine = facts["quickstart.machine"]["value"]
    return (
        f"{START}\n{sentence}.\n"
        f"The full report followed almost at once on {machine} "
        f"({detail}, see [the timing runs](docs/benchmarks.md)).\n{END}"
    )


def render_readme(readme: str, block: str) -> str:
    if (
        readme.count(START) != 1
        or readme.count(END) != 1
        or readme.index(START) > readme.index(END)
    ):
        raise ValueError(f"the README needs one {START} followed by one {END}")
    head, rest = readme.split(START, 1)
    _, tail = rest.split(END, 1)
    return head + block + tail


def render_page(facts: Facts, modes: Modes) -> str:
    machine = facts["quickstart.machine"]["value"]
    runs = [run for entry in modes.values() for run in entry["runs"]]
    span = max(run["total_seconds"] - run["first_answer_seconds"] for run in runs)
    loads = [run["load_1m_at_start"] for run in runs]
    cores = TIMED_CORES.get((modes["warm"]["commit"], str(machine)))
    core_note = f" on {cores} cores" if cores is not None else ""
    command = modes["warm"]["command"]
    lines = [
        f"<!-- Written by {SCRIPT}. Run it again to update this page. -->",
        "",
        "# Time to the first answer",
        "",
        f"We timed `{command}` on one machine, {machine}.",
        "Your time will differ.",
        "",
        "The timer makes a fresh clone of the current commit for each run.",
        "It starts the clock when it launches the script.",
        "The first answer is the first figure row.",
        f"The first answer, sealed line and end came within about {span:.1f} s of each other"
        " because `everyheir check-opinions` prints its report when it finishes.",
        "",
        "Warm runs use the existing uv package cache.",
        "Cold runs start with an empty uv package cache.",
        "uv downloads and installs the packages on each cold run.",
        "Both can use a Python that uv already installed.",
        "",
        "Other work was running on the machine.",
        f"The one-minute load at the start ranged from {min(loads):.1f} to {max(loads):.1f}"
        f"{core_note}.",
        "A quiet machine may be faster.",
        "",
        "Sources [timing record](../benchmarks/time-to-first-answer.json) and"
        " [timer](../scripts/time_first_answer.py).",
    ]
    for mode in ("warm", "cold"):
        if mode not in modes:
            continue
        entry = modes[mode]
        prefix = f"quickstart.{mode}."
        commit, count = (facts[prefix + field]["value"] for field in ("commit", "runs"))
        median = " | ".join(str(facts[prefix + field]["value"]) for field in TIMES)
        lines += [
            "",
            f"## {mode.title()} uv cache",
            "",
            f"Timed on {entry['measured_on']} at commit `{commit}` with {count} runs.",
            f"Used `{entry['uv']}` and Python `{entry['python']}`.",
            "",
            "| Run | First answer (s) | Sealed line (s) | Total (s) | Load at start |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
        for index, run in enumerate(entry["runs"], 1):
            cells = " | ".join(f"{run[field]:.1f}" for field in (*TIMES, "load_1m_at_start"))
            lines.append(f"| {index} | {cells} |")
        lines.append(f"| Median | {median} | - |")
    lines += [
        "",
        "## Model test",
        "",
        "The full model test took these median times per scored run.",
        "",
        "| Set | Model alone (s) | Model with the graph (s) |",
        "| --- | ---: | ---: |",
    ]
    for key, label in (("held_out", "Held-out"), ("development", "Development")):
        alone, graph = (
            facts[f"model_test.full.{key}.{arm}.p50_seconds"]["value"] for arm in ("A", "B")
        )
        lines.append(f"| {label} | {alone} | {graph} |")
    lines += [
        "",
        "Source [facts/FACTS.json](../facts/FACTS.json).",
        "",
        "## Time it yourself",
        "",
        "Run from the repo root with a clean worktree and uv installed.",
        "These commands save the results in a local file.",
        "",
        "```bash",
        "uv run --frozen python scripts/time_first_answer.py --cache warm"
        " --out .local/time-to-first-answer.json",
        "uv run --frozen python scripts/time_first_answer.py --cache cold"
        " --out .local/time-to-first-answer.json",
        "```",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write or check the timing page and README block.")
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    parser.add_argument("--path", type=Path, default=ROOT / "docs/benchmarks.md", help="the page")
    parser.add_argument("--readme", type=Path, default=ROOT / "README.md", help="the README")
    args = parser.parse_args(argv)
    if args.path.resolve() == args.readme.resolve():
        parser.error("--path and --readme must name different files")
    try:
        facts = json.loads((ROOT / "facts/FACTS.json").read_text(encoding="utf-8"))["facts"]
        modes = json.loads((ROOT / RECORD).read_text(encoding="utf-8"))["cache"]
        page = render_page(facts, modes).encode("utf-8")
        block = render_block(facts)
        readme = args.readme.read_bytes() if args.readme.is_file() else b""
        fresh_readme: bytes | None
        try:
            fresh_readme = render_readme(readme.decode("utf-8"), block).encode("utf-8")
        except ValueError:
            if not args.check:
                raise
            fresh_readme = None
        if args.check:
            stale = []
            if not args.path.is_file() or args.path.read_bytes() != page:
                stale.append(args.path)
            if readme != fresh_readme:
                stale.append(args.readme)
            for path in stale:
                print(f"{path.name} is stale: run {SCRIPT}", file=sys.stderr)
            if stale:
                return 1
            print(f"{args.path.name} and {args.readme.name} are current")
            return 0

        assert fresh_readme is not None
        args.path.write_bytes(page)
        args.readme.write_bytes(fresh_readme)
    except (KeyError, OSError, TypeError, ValueError) as error:
        print(f"{SCRIPT}: {error}", file=sys.stderr)
        return 1
    print(f"wrote {args.path.name} and the timing block in {args.readme.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
