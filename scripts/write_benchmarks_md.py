"""Write the timing page and the README timing block from the recorded runs.

Use --check to compare both files without writing them.
"""

from __future__ import annotations

import argparse
import json
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = "scripts/write_benchmarks_md.py"
MAC_RECORD = Path("benchmarks/time-to-first-answer.json")
GITHUB_RUNNER = "ubuntu-24.04"
GITHUB_MACHINE = f"github-{GITHUB_RUNNER}"
GITHUB_RECORD = MAC_RECORD.with_name(f"{MAC_RECORD.stem}-{GITHUB_MACHINE}.json")
START, END = "<!-- TIMING:START -->", "<!-- TIMING:END -->"
TIMES = ("first_answer_seconds", "sealed_line_seconds", "total_seconds")
CACHE_MODES = ("warm", "cold")

type Facts = dict[str, dict[str, int | str]]
type Modes = dict[str, dict[str, Any]]
type Records = dict[Path, Modes]


def first_seconds(facts: Facts, machine: str, mode: str) -> str:
    """The median seconds to the first answer, to one decimal: whole seconds hid the warm and
    cold gap (1.5 s and 2.1 s both read "about 2 s")."""
    value = facts[f"quickstart.{machine}.{mode}.first_answer_seconds"]["value"]
    return str(Decimal(value).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def is_busy(entry: dict[str, Any]) -> bool | None:
    cpus = entry["machine"].get("cpus")
    if cpus is None:
        return None
    return bool(entry["runs"]) and all(run["load_1m_at_start"] >= cpus / 2 for run in entry["runs"])


def render_block(facts: Facts, records: Records) -> str:
    mac = records[MAC_RECORD]
    chip = next(iter(mac.values()))["machine"]["chip"]
    machine = f"busy {chip}" if all(is_busy(entry) for entry in mac.values()) else chip
    article = "an" if machine.lower().startswith(tuple("aeiou")) else "a"
    caches = {
        "warm": "a warm uv cache",
        "cold": "an empty one" if "warm" in mac else "an empty uv cache",
    }
    dates = {
        mode: facts[f"quickstart.mac.{mode}.measured_on"]["value"] for mode in caches if mode in mac
    }
    date = next(iter(dates.values()))
    if len(set(dates.values())) > 1:
        date = " and ".join(f"{value} ({mode})" for mode, value in dates.items())
    times = " and ".join(
        f"about {first_seconds(facts, 'mac', mode)} s with {caches[mode]}" for mode in dates
    )
    lines = [
        START,
        f"On a fresh clone the first answer prints in {times}, measured on {article} "
        f"{machine} on {date}: [docs/benchmarks.md](docs/benchmarks.md).",
    ]
    if GITHUB_RECORD in records:
        runner = records[GITHUB_RECORD]
        times = " and ".join(
            f"about {first_seconds(facts, GITHUB_MACHINE, mode)} s {mode}"
            for mode in ("cold", "warm")
            if mode in runner
        )
        lines.append(f"On a GitHub Actions {GITHUB_RUNNER} runner it took {times}.")
    return "\n".join([*lines, END])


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


def render_machine(facts: Facts, record: Path, modes: Modes) -> list[str]:
    name = record.stem.removeprefix(MAC_RECORD.stem).removeprefix("-") or "mac"
    machine = facts[f"quickstart.{name}.machine"]["value"]
    lines = [
        "",
        f"## {name}",
        "",
        f"{machine}. [Timing record](../{record.as_posix()}).",
    ]
    for mode in CACHE_MODES:
        if mode not in modes:
            continue
        entry = modes[mode]
        prefix = f"quickstart.{name}.{mode}."
        commit, count, date, load = (
            facts[prefix + field]["value"] for field in ("commit", "runs", "measured_on", "load_1m")
        )
        median = " | ".join(str(facts[prefix + field]["value"]) for field in TIMES)
        lines += [
            "",
            f"### {mode.title()} uv cache",
            "",
            f"Timed on {date} at commit `{commit}` with {count} runs.",
            f"Used `{entry['uv']}` and Python `{entry['python']}`.",
            f"The one-minute load at the start ranged from {load}.",
        ]
        busy = is_busy(entry)
        if busy is None:
            lines.append("The CPU count is unknown for these runs.")
        elif busy:
            lines.append("The machine was busy at the start of every run.")
        lines += [
            "",
            "| Run | First answer (s) | Sealed line (s) | Total (s) | Load at start |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
        for index, run in enumerate(entry["runs"], 1):
            cells = " | ".join(f"{run[field]:.1f}" for field in (*TIMES, "load_1m_at_start"))
            lines.append(f"| {index} | {cells} |")
        lines.append(f"| Median | {median} | - |")
    return lines


def render_page(facts: Facts, records: Records) -> str:
    command = next(iter(records[MAC_RECORD].values()))["command"]
    lines = [
        f"<!-- Written by {SCRIPT}. Run it again to update this page. -->",
        "",
        "# Time to the first answer",
        "",
        "The timer makes a fresh clone of the current commit for each run.",
        f"It starts the clock when it launches `{command}`.",
        "The first answer is the first figure row.",
        "It arrives with the court report because `everyheir check-opinions` "
        "prints when it finishes.",
        "",
        "Warm runs use the existing uv package cache.",
        "Cold runs start with an empty uv package cache.",
        "uv downloads and installs the packages on each cold run.",
        "Both can use a Python that uv already installed.",
        "",
        "The machine counts as busy when the load is at least half its CPU count at every start.",
        "[Timer source](../scripts/time_first_answer.py).",
    ]
    for record in sorted(records, key=lambda path: (path != MAC_RECORD, path)):
        lines += render_machine(facts, record, records[record])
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
        pattern = MAC_RECORD.with_name(f"{MAC_RECORD.stem}*.json")
        records = {
            path.relative_to(ROOT): json.loads(path.read_text(encoding="utf-8"))["cache"]
            for path in ROOT.glob(pattern.as_posix())
        }
        page = render_page(facts, records).encode("utf-8")
        block = render_block(facts, records)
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
    except (ArithmeticError, KeyError, OSError, TypeError, ValueError) as error:
        print(f"{SCRIPT}: {error}", file=sys.stderr)
        return 1
    print(f"wrote {args.path.name} and the timing block in {args.readme.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
