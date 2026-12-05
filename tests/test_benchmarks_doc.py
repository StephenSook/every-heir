"""Check the timing page and README block against the timing sources."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path("scripts/write_benchmarks_md.py")
PAGE = ROOT / "docs/benchmarks.md"
README = ROOT / "README.md"
MAC_RECORD = Path("benchmarks/time-to-first-answer.json")
GITHUB_RECORD = Path("benchmarks/time-to-first-answer-github-ubuntu-24.04.json")
START, END = "<!-- TIMING:START -->", "<!-- TIMING:END -->"
TIMES = ("first_answer_seconds", "sealed_line_seconds", "total_seconds")

spec = importlib.util.spec_from_file_location("write_benchmarks_md", ROOT / SCRIPT)
assert spec and spec.loader
writer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(writer)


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
    record = json.loads((ROOT / MAC_RECORD).read_text(encoding="utf-8"))
    machine = facts["quickstart.mac.machine"]["value"]
    assert machine in page and record["cache"]["warm"]["machine"]["chip"] in readme
    for mode, entry in record["cache"].items():
        prefix = f"quickstart.mac.{mode}."
        section = page.split(f"### {mode.title()} uv cache\n", 1)[1].split("\n##", 1)[0]
        commit, count = (facts[prefix + key]["value"] for key in ("commit", "runs"))
        assert f"`{commit}`" in section and f"{count} runs" in section
        assert entry["measured_on"] in section and entry["measured_on"] in readme
        assert facts[prefix + "load_1m"]["value"] in section
        assert entry["uv"] in section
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

    assert re.search(
        r"about \d+\.\d s with a warm uv cache and about \d+\.\d s with an empty one", readme
    )
    assert "[docs/benchmarks.md](docs/benchmarks.md)" in readme
    assert "`everyheir check-opinions` prints when it finishes" in page
    for key, label in (("held_out", "Held-out"), ("development", "Development")):
        alone, graph = (facts[f"model_test.full.{key}.{arm}.p50_seconds"]["value"] for arm in "AB")
        assert f"| {label} | {alone} | {graph} |" in page


@pytest.mark.parametrize(
    ("cpus", "warm_load", "cold_load", "busy"),
    [(None, 4.0, 4.0, False), (8, 4.0, 4.0, True), (8, 4.0, 3.9, False)],
)
def test_readme_shows_fact_values_to_one_decimal_and_checks_every_run(
    cpus: int | None, warm_load: float, cold_load: float, busy: bool
) -> None:
    modes = json.loads((ROOT / MAC_RECORD).read_text(encoding="utf-8"))["cache"]
    facts = {}
    # 0.45 rounds half up to 0.5, so a two-decimal value still prints one decimal.
    for mode, load, seconds in (("warm", warm_load, "0.45"), ("cold", cold_load, "2.5")):
        entry = modes[mode]
        entry["machine"].pop("cpus", None)
        if cpus is not None:
            entry["machine"]["cpus"] = cpus
        for run in entry["runs"]:
            run["load_1m_at_start"] = 4.0
        entry["runs"][0]["load_1m_at_start"] = load
        facts[f"quickstart.mac.{mode}.first_answer_seconds"] = {"value": seconds}
        facts[f"quickstart.mac.{mode}.measured_on"] = {"value": entry["measured_on"]}

    block = writer.render_block(facts, {MAC_RECORD: modes})
    machine = modes["warm"]["machine"]["chip"]
    date = modes["warm"]["measured_on"]
    assert "about 0.5 s with a warm uv cache and about 2.5 s with an empty one" in block
    qualifier = "a busy" if busy else "an"
    assert f"measured on {qualifier} {machine} on {date}" in block


def test_github_runner_timing_is_added_to_both_outputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mac = json.loads((ROOT / MAC_RECORD).read_text(encoding="utf-8"))
    runner = json.loads((ROOT / MAC_RECORD).read_text(encoding="utf-8"))
    facts_doc = json.loads((ROOT / "facts/FACTS.json").read_text(encoding="utf-8"))
    facts = facts_doc["facts"]
    runner_machine = {"chip": "Test CPU", "cpus": 8, "memory_gb": 16, "os": "Linux"}
    for entry in mac["cache"].values():
        entry["machine"].pop("cpus", None)
    for mode, seconds in (("warm", 3.5), ("cold", 5.5)):
        entry = runner["cache"][mode]
        entry["machine"] = runner_machine
        entry["median"] = dict.fromkeys(TIMES, seconds)
        load_samples = (3.9, 4.0) if mode == "warm" else (4.0, 4.0)
        entry["runs"] = [dict(entry["median"], load_1m_at_start=load) for load in load_samples]

    for name, label, record, path in (
        ("mac", "Test Mac", mac, MAC_RECORD),
        ("github-ubuntu-24.04", "Test CPU, 8 CPUs, 16 GB, Linux", runner, GITHUB_RECORD),
    ):
        (tmp_path / path).parent.mkdir(exist_ok=True)
        (tmp_path / path).write_text(json.dumps(record), encoding="utf-8")
        facts[f"quickstart.{name}.machine"] = {"value": label}
        for mode, entry in record["cache"].items():
            loads = [run["load_1m_at_start"] for run in entry["runs"]]
            values: dict[str, Any] = {
                **{key: f"{entry['median'][key]:.1f}" for key in TIMES},
                "commit": entry["commit"][:7],
                "runs": len(entry["runs"]),
                "measured_on": entry["measured_on"],
                "load_1m": f"{min(loads):.1f} to {max(loads):.1f}",
            }
            for key, value in values.items():
                facts[f"quickstart.{name}.{mode}.{key}"] = {"value": value}
    (tmp_path / "facts").mkdir()
    (tmp_path / "facts/FACTS.json").write_text(json.dumps(facts_doc), encoding="utf-8")
    (tmp_path / "docs").mkdir()
    readme = tmp_path / "README.md"
    readme.write_text(f"{START}\nold text\n{END}\n", encoding="utf-8")

    monkeypatch.setattr(writer, "ROOT", tmp_path)
    assert writer.main([]) == 0
    assert writer.main(["--check"]) == 0
    block = timing_block(readme.read_text(encoding="utf-8"))
    assert (
        "On a GitHub Actions ubuntu-24.04 runner it took about 5.5 s cold and about 3.5 s warm."
        in block
    )
    page = (tmp_path / "docs/benchmarks.md").read_text(encoding="utf-8")
    assert "The CPU count is unknown" in page.split("## github-ubuntu-24.04", 1)[0]
    runner_page = page.split("## github-ubuntu-24.04", 1)[1].split("## Model test", 1)[0]
    assert "Test CPU, 8 CPUs, 16 GB, Linux" in runner_page
    assert f"(../{GITHUB_RECORD})" in runner_page
    warm, cold = runner_page.split("### Cold uv cache", 1)
    assert "3.9 to 4.0" in warm and "was busy" not in warm
    assert "| Median | 3.5 | 3.5 | 3.5 | - |" in warm
    assert "4.0 to 4.0" in cold and "was busy" in cold
    assert "| Median | 5.5 | 5.5 | 5.5 | - |" in cold


def test_page_prose_uses_plain_punctuation() -> None:
    page = PAGE.read_text(encoding="utf-8")
    prose = re.sub(r"^```[^\n]*\n.*?^```$", "", page, flags=re.M | re.S)
    prose += timing_block(README.read_text(encoding="utf-8"))
    assert not set("\u2014\u2013;\u2018\u2019\u201c\u201d") & set(prose)
    assert re.search(r"\b(?:we|leverage|robust|seamless|comprehensive)\b", prose, re.I) is None
