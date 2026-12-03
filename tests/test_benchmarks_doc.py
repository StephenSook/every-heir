"""Check the timing page and README block against the timing sources."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path("scripts/write_benchmarks_md.py")
PAGE = ROOT / "docs/benchmarks.md"
README = ROOT / "README.md"
START, END = "<!-- TIMING:START -->", "<!-- TIMING:END -->"
TIMES = ("first_answer_seconds", "sealed_line_seconds", "total_seconds")


def run_writer(*args: str) -> subprocess.CompletedProcess[str]:
    assert (ROOT / SCRIPT).is_file(), f"Missing timing page writer: {SCRIPT}"
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )


def timing_block(text: str) -> str:
    assert text.count(START) == text.count(END) == 1
    return text.split(START)[1].split(END)[0]


def test_docs_match_a_fresh_write_and_check(tmp_path: Path) -> None:
    page, readme = tmp_path / PAGE.name, tmp_path / README.name
    stub = f"Keep this line.\n{START}\nold text\n{END}\nKeep this line too.\n"
    readme.write_text(stub, encoding="utf-8")
    written = run_writer("--path", str(page), "--readme", str(readme))
    assert written.returncode == 0, written.stderr
    assert page.read_bytes() == PAGE.read_bytes()
    main_readme = README.read_text(encoding="utf-8")
    expected = timing_block(main_readme)
    assert f"<!-- JUDGE-EXPECTED:END -->\n{START}" in main_readme
    assert readme.read_text(encoding="utf-8") == stub.replace("\nold text\n", expected)
    checked = run_writer("--check")
    assert checked.returncode == 0, checked.stderr
    assert checked.stdout == "benchmarks.md and README.md are current\n"


@pytest.mark.parametrize("stale", [PAGE, README], ids=["page", "README"])
def test_check_finds_a_stale_file_without_writing_it(stale: Path, tmp_path: Path) -> None:
    page, readme = tmp_path / PAGE.name, tmp_path / README.name
    page.write_bytes(PAGE.read_bytes())
    readme.write_bytes(README.read_bytes())
    copy = tmp_path / stale.name
    text = copy.read_text(encoding="utf-8")
    text = text.replace(START, START + "\nstale", 1) if stale == README else text + "stale\n"
    copy.write_text(text, encoding="utf-8")
    checked = run_writer("--check", "--path", str(page), "--readme", str(readme))
    assert checked.returncode == 1
    assert checked.stderr == f"{stale.name} is stale: run {SCRIPT}\n"
    assert copy.read_text(encoding="utf-8") == text


def test_bad_usage_exits_two() -> None:
    assert run_writer("--readme").returncode == 2


def test_timing_numbers_match_facts_and_the_record() -> None:
    page = PAGE.read_text(encoding="utf-8")
    readme = timing_block(README.read_text(encoding="utf-8"))
    facts = json.loads((ROOT / "facts/FACTS.json").read_text(encoding="utf-8"))["facts"]
    record = json.loads((ROOT / "benchmarks/time-to-first-answer.json").read_text(encoding="utf-8"))
    machine = facts["quickstart.machine"]["value"]
    assert machine in page and machine in readme
    for mode, entry in record["cache"].items():
        prefix = f"quickstart.{mode}."
        section = page.split(f"## {mode.title()} uv cache\n", 1)[1].split("\n## ", 1)[0]
        commit, count = (facts[prefix + key]["value"] for key in ("commit", "runs"))
        assert f"`{commit}`" in section and f"`{commit}`" in readme
        assert f"{count} runs" in section and f"{count} runs" in readme
        assert entry["measured_on"] in section and entry["uv"] in section
        assert entry["python"] in section

        rows = [
            line.strip("|").strip().split(" | ")
            for line in section.splitlines()
            if re.match(r"\| (\d+|Median) \|", line)
        ]
        assert rows[:-1] == [
            [str(i), *(f"{run[key]:.1f}" for key in (*TIMES, "load_1m_at_start"))]
            for i, run in enumerate(entry["runs"], 1)
        ]
        assert rows[-1] == ["Median", *(facts[prefix + key]["value"] for key in TIMES), "-"]

    readme_seconds = re.findall(r"\b(\d+\.\d+) s\b", readme)
    assert readme_seconds == [
        facts[f"quickstart.{key}"]["value"]
        for key in ("warm.first_answer_seconds", "warm.total_seconds", "cold.first_answer_seconds")
    ]
    for key, label in (("held_out", "Held-out"), ("development", "Development")):
        alone, graph = (facts[f"model_test.full.{key}.{arm}.p50_seconds"]["value"] for arm in "AB")
        assert f"| {label} | {alone} | {graph} |" in page


def test_page_prose_uses_plain_punctuation() -> None:
    page = PAGE.read_text(encoding="utf-8")
    prose = re.sub(r"^```[^\n]*\n.*?^```$", "", page, flags=re.M | re.S)
    assert not set("\u2014\u2013;") & set(prose)
