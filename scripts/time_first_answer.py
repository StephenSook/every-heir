"""Measure how long a fresh clone takes to print its first answer with the README's quick start.

The timer clones the committed HEAD into a temp folder before each run.
It starts the clock when it launches `bash scripts/judge-demo.sh`.
It saves the time to the first figure row, the sealed line and the end.
The record gives the median for each time and the one-minute load at each start.
Warm runs use your uv cache. Cold runs give uv an empty package cache each time.
Both can use a Python that uv already installed.

    uv run --frozen python scripts/time_first_answer.py --cache warm|cold
        [--runs N] [--repo PATH] [--machine NAME] [--out FILE]
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Sequence
from datetime import date
from pathlib import Path
from statistics import median
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
DEMO = ["bash", "scripts/judge-demo.sh"]
NOTE = "Timing record written by scripts/time_first_answer.py, don't edit by hand"
TIMES = ("first_answer_seconds", "sealed_line_seconds", "total_seconds")

# Match the rows from family_lines and sealed_lines in src/everyheir/cli.py.
FIGURE_HEADER = (
    "  figure                                    court   graph   verdict     equal split"
)
SHARE = r"(?:-|-?\d+(?:/\d+)?)"
VERDICT = r"(?:matched|mismatched|refused)"
FIGURE_ROW = re.compile(
    rf"    (?:\d{{4}}-\d{{2}}-\d{{2}}|-) .{{30,}}? +{SHARE} +{SHARE} +{VERDICT}"
    rf" +{SHARE} {VERDICT}   \[[^\]]+\](?: \([^)]*\))?"
)
SEALED_ROW = re.compile(
    r"Sealed blind result \(engine [0-9a-f]{8}, commit [0-9a-f]{7,64}\): "
    r"\d+ of \d+ court-decided figures matched, \d+ mismatched, \d+ refused"
)

type TimedLine = tuple[float, str]


class TimedRun(NamedTuple):
    lines: list[TimedLine]
    returncode: int
    total_seconds: float
    stderr: str


class MeasurementError(Exception):
    pass


def first_answer(lines: Sequence[TimedLine]) -> TimedLine | None:
    in_table = False
    for seconds, line in lines:
        if line == FIGURE_HEADER:
            in_table = True
        elif not line.startswith("    "):
            in_table = False
        elif in_table and FIGURE_ROW.fullmatch(line):
            return seconds, line
    return None


def sealed_line(lines: Sequence[TimedLine]) -> TimedLine | None:
    return next((item for item in lines if SEALED_ROW.fullmatch(item[1])), None)


def time_lines(argv: list[str], cwd: Path, env: dict[str, str]) -> TimedRun:
    # A file keeps stderr separate and lets the child write while we read stdout.
    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8", errors="replace") as stderr:
        start = time.monotonic()
        with subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=stderr,
            encoding="utf-8",
            errors="replace",
        ) as process:
            assert process.stdout is not None
            lines = [(time.monotonic() - start, line.removesuffix("\n")) for line in process.stdout]
            returncode = process.wait()
            total = time.monotonic() - start
        stderr.seek(0)
        return TimedRun(lines, returncode, total, stderr.read())


def command_output(argv: list[str], cwd: Path, env: dict[str, str] | None = None) -> str:
    run = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, check=False)
    if run.returncode != 0:
        stderr = os.fsdecode(run.stderr).strip()
        detail = f": {stderr}" if stderr else ""
        raise MeasurementError(f"{' '.join(argv)} exited {run.returncode}{detail}")
    stdout = os.fsdecode(run.stdout)
    return stdout if stdout.endswith("\0") else stdout.strip()


def git_output(args: list[str], cwd: Path) -> str:
    return command_output(["git", "--no-optional-locks", *args], cwd)


def changed_paths(status: str) -> Iterator[str]:
    entries = iter(status.split("\0"))
    for entry in entries:
        if not entry:
            break
        code, path = entry[:2], entry[3:]
        yield path
        # The second path is the source. A rename also removes that path.
        if "R" in code:
            yield next(entries)
        elif "C" in code:
            next(entries)


def linux_chip() -> str:
    try:
        lines = Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in lines:
        field, _, value = line.partition(":")
        if field.strip() == "model name" and value.strip():
            return value.strip()
    return ""


def machine_info() -> dict[str, str | int | None]:
    system = platform.system()
    if system == "Darwin":
        chip = command_output(["sysctl", "-n", "machdep.cpu.brand_string"], ROOT)
        memory = int(command_output(["sysctl", "-n", "hw.memsize"], ROOT))
        os_name = f"macOS {platform.mac_ver()[0]}"
    else:
        chip = linux_chip() if system == "Linux" else ""
        chip = chip or platform.processor() or platform.machine()
        memory = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        os_name = f"{system} {platform.release()}"
    return {
        "chip": chip,
        "cpus": os.cpu_count(),
        "memory_gb": round(memory / 1024**3),
        "os": os_name,
        "arch": platform.machine(),
    }


def python_version(clone: Path, env: dict[str, str]) -> str:
    try:
        return (
            command_output(
                [
                    "uv",
                    "run",
                    "--frozen",
                    "python",
                    "-c",
                    "import platform; print(platform.python_version())",
                ],
                clone,
                env,
            )
            or "unknown"
        )
    except (OSError, MeasurementError):
        return "unknown"


def measure(repo: Path, cache: str, count: int, out: Path) -> dict[str, Any]:
    commit = git_output(["rev-parse", "HEAD"], repo)
    target = out.parent.resolve() / out.name
    relative_out = target.relative_to(repo).as_posix() if target.is_relative_to(repo) else None
    runs: list[dict[str, float]] = []
    first_line = ""
    python = "unknown"
    for index in range(count):
        status = git_output(["status", "--porcelain", "--untracked-files=all", "-z"], repo)
        if any(path != relative_out for path in changed_paths(status)):
            raise MeasurementError("source repo has uncommitted changes")
        with tempfile.TemporaryDirectory(prefix="every-heir-time-") as tmp:
            clone = Path(tmp) / "every-heir"
            git_output(["clone", "--quiet", "--no-local", str(repo), str(clone)], repo)
            actual = git_output(["rev-parse", "HEAD"], clone)
            if actual != commit:
                raise MeasurementError(f"clone HEAD is {actual}, expected {commit}")

            env = os.environ.copy()
            env.pop("VIRTUAL_ENV", None)
            env.pop("UV_PROJECT_ENVIRONMENT", None)
            env["PYTHONUNBUFFERED"] = "1"
            if cache == "cold":
                cache_dir = Path(tmp) / "uv-cache"
                cache_dir.mkdir()
                env["UV_CACHE_DIR"] = str(cache_dir)

            # Other work on the machine slows a run, so record how busy it was at the start.
            load = round(os.getloadavg()[0], 1)
            run = time_lines(DEMO, clone, env)
            if run.returncode != 0:
                detail = f": {run.stderr.strip()}" if run.stderr.strip() else ""
                raise MeasurementError(f"judge-demo.sh exited {run.returncode}{detail}")
            first = first_answer(run.lines)
            sealed = sealed_line(run.lines)
            if first is None:
                raise MeasurementError("judge-demo.sh did not print a first figure row")
            if sealed is None:
                raise MeasurementError("judge-demo.sh did not print the Sealed blind result line")
            if index == 0:
                first_line = first[1]
            runs.append(
                {
                    "first_answer_seconds": round(first[0], 1),
                    "sealed_line_seconds": round(sealed[0], 1),
                    "total_seconds": round(run.total_seconds, 1),
                    "load_1m_at_start": load,
                }
            )
            if index == count - 1:
                python = python_version(clone, env)

    return {
        "commit": commit,
        "measured_on": date.today().isoformat(),
        "machine": machine_info(),
        "uv": command_output(["uv", "--version"], repo),
        "python": python,
        "command": " ".join(DEMO),
        "runs": runs,
        "median": {key: median(run[key] for run in runs) for key in TIMES},
        "first_answer_line": first_line,
    }


def write_record(out: Path, cache: str, entry: dict[str, Any]) -> None:
    modes = {}
    if out.exists():
        record = json.loads(out.read_text(encoding="utf-8"))
        if not isinstance(record, dict) or not isinstance(record.get("cache"), dict):
            raise MeasurementError(f"{out} does not have a cache object")
        modes = record["cache"]
    modes[cache] = entry
    text = json.dumps({"note": NOTE, "cache": modes}, indent=2) + "\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        path = Path(tmp) / out.name
        path.write_text(text, encoding="utf-8")
        path.replace(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--cache", choices=("warm", "cold"), required=True)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--repo", type=Path, default=ROOT)
    parser.add_argument("--machine", metavar="NAME", help="record name (default: mac or linux)")
    parser.add_argument("--out", type=Path, help="write the record to this path")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be a positive integer")
    machine = args.machine
    if machine is None:
        machine = "mac" if platform.system() == "Darwin" else "linux"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", machine):
        parser.error(
            "--machine must start with a letter or digit and use only letters, digits,"
            " dots, hyphens and underscores"
        )
    suffix = "" if machine == "mac" else f"-{machine}"
    out = args.out or ROOT / "benchmarks" / f"time-to-first-answer{suffix}.json"

    try:
        entry = measure(args.repo.resolve(), args.cache, args.runs, out)
        write_record(out, args.cache, entry)
    except (MeasurementError, OSError, ValueError) as error:
        print(f"time_first_answer.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
