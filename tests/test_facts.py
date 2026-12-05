"""The fact sheet: every number a public surface may print, recomputed from a real run."""

from __future__ import annotations

import importlib.util
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from everyheir import cli, sealed, store
from everyheir import court_check as cc
from everyheir.modeltest import cases, records, scoring
from everyheir.rules import load_rules

ROOT = Path(__file__).resolve().parents[1]
RECORD_SETS = {"pilot": "2026-12-02", "full": "2026-12-02-full"}


def load_make_facts() -> Any:
    spec = importlib.util.spec_from_file_location("make_facts", ROOT / "scripts" / "make_facts.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def mf() -> Any:
    return load_make_facts()


@pytest.fixture(scope="module")
def fresh(mf: Any) -> dict[str, Any]:
    facts: dict[str, Any] = mf.collect(ROOT)
    return facts


def test_every_fact_is_tagged_sourced_and_described(mf: Any, fresh: dict[str, Any]) -> None:
    assert len(fresh) >= 20
    for key, fact in fresh.items():
        assert fact.tag in mf.TAGS, key
        assert fact.source.strip(), key
        assert fact.what.strip(), key
        assert isinstance(fact.value, int | str), key


def test_the_refusal_reasons_count_each_reason_a_figure_carries(fresh: dict[str, Any]) -> None:
    """A refused figure counts once under each reason it carries, so the reasons add up to the
    refused figures plus one for every extra reason. Each reason's text says so, so a reader
    adding them up isn't left with 5 reasons against 4 refusals and no word why."""
    found = sealed.recompute(ROOT)
    refused = [
        f
        for c in found.families
        for f in c.figures
        if f.figure_kind in cc.DECIDED and f.verdict == "refused"
    ]
    extra = sum(
        max(len([c for c in dict.fromkeys(f.codes) if c != "earlier_death_refused"]), 1) - 1
        for f in refused
    )
    reasons = {k: f for k, f in fresh.items() if k.startswith("court.sealed.refused.")}
    assert extra >= 1 and reasons
    assert sum(f.value for f in reasons.values()) == fresh["court.sealed.refused"].value + extra
    for key, fact in reasons.items():
        code = key.removeprefix("court.sealed.refused.")
        assert (
            fact.what == f"figures refused with {code} among their reasons (a figure can carry"
            " more than one)"
        ), key


def test_the_smoke_run_stays_out(fresh: dict[str, Any]) -> None:
    """The smoke run's figures are fixtures, never facts."""
    assert not [k for k, f in fresh.items() if "eval/smoke" in f.source]


def check_section(name: str) -> list[str]:
    """The lines `model-test --check` prints for one record set."""
    problems, lines = records.check_at_registration(ROOT)
    assert not problems
    head = f"{records.RECORDS}/{RECORD_SETS[name]} ("
    start = next(i for i, line in enumerate(lines) if line.startswith(head))
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith(f"{records.RECORDS}/")),
        len(lines),
    )
    return lines[start + 1 : end]


HEADLINE = re.compile(
    r"^  (held_out|development) arm (\w) run \d+: (\d+) of (\d+) court figures the facts decide:"
    r" matched; (\d+) of (\d+) the recorded facts don't decide: refused with an accepted reason;"
    r" \d+ other\. Stated the court's figure where the recorded facts don't decide: (\d+)\."
    r" Facts not entered as recorded: (\d+)\.$"
)
SPLIT = ("decided_right", "decided_total", "open_refused", "open_total", "court_figure_stated")


def test_a_later_scorer_does_not_change_the_model_test_facts(
    mf: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    recompute = records.recompute

    def changed_summary(*args: Any, **kwargs: Any) -> dict[str, Any]:
        summary = recompute(*args, **kwargs)
        summary["held_out"]["A"]["per_run"][0]["matched"] += 1
        return summary

    def changed_score(target: cases.Target, *args: Any) -> scoring.Scored:
        return scoring.Scored(target.id, target.truth_share is not None, "no_answer", False)

    monkeypatch.setattr(records, "recompute", changed_summary)
    monkeypatch.setattr(scoring, "score", changed_score)
    published = {fact.key: fact.value for fact in mf._model_test(ROOT)}
    registered = json.loads((ROOT / mf.FACTS_JSON).read_text(encoding="utf-8"))["facts"]
    keys = [f"model_test.full.held_out.A.{k}" for k in ("decided_right", "stated_where_undecided")]
    assert {k: published[k] for k in keys} == {k: registered[k]["value"] for k in keys}


def test_a_registration_tree_error_is_a_facts_error(
    mf: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    def timeout(tree: Any) -> Any:
        raise records.RegistrationTreeError("the registration commit's code timed out")

    monkeypatch.setattr(records, "registered_case_list", timeout)
    with pytest.raises(mf.FactsError, match="timed out"):
        mf._model_test(ROOT)


def test_a_record_that_changes_during_the_check_is_refused(
    mf: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    copies = {}
    for name, folder in mf.record_sets(ROOT).items():
        copy = tmp_path / folder.name
        copy.mkdir()
        for file in ("runs.json", "summary.json"):
            (copy / file).write_bytes((folder / file).read_bytes())
        copies[name] = copy
    monkeypatch.setattr(mf, "record_sets", lambda root: copies)
    check = records.check_at_registration

    def changed_during(root: Path) -> tuple[list[str], list[str]]:
        found = check(root)
        summary = next(iter(copies.values())) / "summary.json"
        doc = json.loads(summary.read_text(encoding="utf-8"))
        doc["held_out"]["A"]["per_run"][0]["matched"] += 40
        summary.write_text(json.dumps(doc), encoding="utf-8")
        return found

    monkeypatch.setattr(records, "check_at_registration", changed_during)
    with pytest.raises(mf.FactsError, match="changed while"):
        mf._model_test(ROOT)


def test_a_record_file_that_cannot_be_read_is_a_facts_error(
    mf: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    copies = {}
    for name, folder in mf.record_sets(ROOT).items():
        copy = tmp_path / folder.name
        copy.mkdir()
        (copy / "runs.json").write_bytes((folder / "runs.json").read_bytes())
        copies[name] = copy
    monkeypatch.setattr(mf, "record_sets", lambda root: copies)
    with pytest.raises(mf.FactsError, match="could not be read"):
        mf._model_test(ROOT)


@pytest.mark.parametrize("name", sorted(RECORD_SETS))
def test_the_model_test_counts_are_what_check_prints(fresh: dict[str, Any], name: str) -> None:
    section = check_section(name)
    totals: dict[tuple[str, str], list[int]] = {}
    for line in section:
        found = HEADLINE.match(line)
        if found:
            block, arm, *counts = found.groups()
            got = totals.setdefault((block, arm), [0] * 6)
            for i, value in enumerate(counts):
                got[i] += int(value)
    assert set(totals) == {(b, a) for b in ("held_out", "development") for a in ("A", "B")}
    runs = fresh[f"model_test.{name}.runs_per_case"].value
    assert sum(1 for line in section if HEADLINE.match(line)) == 4 * runs
    for (block, arm), summed in totals.items():
        for key, value in zip(SPLIT, summed[:5], strict=True):
            assert fresh[f"model_test.{name}.{block}.{arm}.{key}"].value == value, (block, arm, key)
    assert fresh[f"model_test.{name}.held_out.B.entry_errors"].value == totals[("held_out", "B")][5]


@pytest.mark.parametrize("name", sorted(RECORD_SETS))
def test_right_is_decided_right_plus_open_refused(fresh: dict[str, Any], name: str) -> None:
    for block in ("held_out", "development"):
        for arm in ("A", "B"):
            fact = {
                k: fresh[f"model_test.{name}.{block}.{arm}.{k}"].value
                for k in (*SPLIT, "right", "total")
            }
            assert fact["right"] == fact["decided_right"] + fact["open_refused"], (block, arm)
            assert fact["total"] == fact["decided_total"] + fact["open_total"], (block, arm)


@pytest.mark.parametrize("name", sorted(RECORD_SETS))
def test_each_arms_cost_and_median_time_come_from_runs_json(
    fresh: dict[str, Any], name: str
) -> None:
    book = load_rules(ROOT)
    listed = cases.case_list(ROOT, book)
    runs = json.loads((ROOT / records.RECORDS / RECORD_SETS[name] / "runs.json").read_text())
    for block, found in (("held_out", listed.held_out), ("development", listed.development)):
        families = {case.family for case in found}
        for arm in ("A", "B"):
            mine = [r for r in runs if r["family"] in families and r["arm"] == arm]
            seconds = [r["seconds"] for r in mine if r["status"] == "scored"]
            key = f"model_test.{name}.{block}.{arm}"
            assert fresh[f"{key}.cost_usd"].value == f"{sum(r['usd'] for r in mine):.2f}", key
            assert fresh[f"{key}.p50_seconds"].value == f"{statistics.median(seconds):.1f}", key


@pytest.mark.parametrize("name", sorted(RECORD_SETS))
def test_a_figure_where_the_facts_dont_decide_is_counted_from_the_raw_answers(
    fresh: dict[str, Any], name: str
) -> None:
    """Read straight from runs.json, not through the scorer: an answer that gives a share for a
    target whose recorded facts don't decide one, in a scored run whose facts were entered as
    given."""
    book = load_rules(ROOT)
    listed = cases.case_list(ROOT, book)
    runs = json.loads((ROOT / records.RECORDS / RECORD_SETS[name] / "runs.json").read_text())
    for block, found in (("held_out", listed.held_out), ("development", listed.development)):
        undecided = {t.id for case in found for t in case.targets if t.truth_share is None}
        families = {case.family for case in found}
        for arm in ("A", "B"):
            stated = sum(
                answer["share"] is not None and answer["target"] in undecided
                for r in runs
                if r["family"] in families and r["arm"] == arm and r["status"] == "scored"
                and not r.get("fact_differences")
                for answer in r["answers"]
            )  # fmt: skip
            key = f"model_test.{name}.{block}.{arm}.stated_where_undecided"
            assert fresh[key].value == stated, key
    assert fresh[f"model_test.{name}.held_out.A.stated_where_undecided"].value > 0
    assert fresh[f"model_test.{name}.held_out.B.stated_where_undecided"].value == 0


@pytest.mark.parametrize("name", sorted(RECORD_SETS))
def test_the_model_test_runs_and_spend_come_from_the_records(
    fresh: dict[str, Any], name: str
) -> None:
    folder = ROOT / records.RECORDS / RECORD_SETS[name]
    runs = json.loads((folder / "runs.json").read_text(encoding="utf-8"))
    doc = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    assert fresh[f"model_test.{name}.runs"].value == len(runs)
    assert fresh[f"model_test.{name}.runs_per_case"].value == doc["runs_per_case"]
    assert fresh[f"model_test.{name}.usd"].value == f"{sum(r['usd'] for r in runs):.2f}"
    assert fresh[f"model_test.{name}.usd"].value == f"{doc['spent_usd']:.2f}"
    assert fresh[f"model_test.{name}.infra_errors"].value == sum(
        r["status"] != "scored" for r in runs
    )
    assert fresh[f"model_test.{name}.not_made"].value == len(doc["not_made"])


def test_the_full_run_is_the_headline_and_the_pilot_is_labelled(fresh: dict[str, Any]) -> None:
    full = [f for k, f in fresh.items() if k.startswith("model_test.full.")]
    pilot = [f for k, f in fresh.items() if k.startswith("model_test.pilot.")]
    assert full and len(full) == len(pilot)
    assert all("the full run" in f.what for f in full)
    assert all("the pilot" in f.what for f in pilot)
    disclosure = (
        "the registered command plus --label, because the pilot holds the date's default folder"
    )
    assert all(disclosure in f.source for f in full)
    assert not [f for f in pilot if disclosure in f.source]
    assert fresh["model_test.registration"].value == records.registered_commit(ROOT)[:7]


def test_an_unnamed_record_set_fails_the_build(mf: Any, tmp_path: Path) -> None:
    for name in [*RECORD_SETS.values(), "2026-12-09"]:
        (tmp_path / records.RECORDS / name).mkdir(parents=True)
        (tmp_path / records.RECORDS / name / "runs.json").write_text("[]")
    with pytest.raises(mf.FactsError, match="2026-12-09"):
        mf.record_sets(tmp_path)
    assert mf.RECORD_SETS == RECORD_SETS


def test_the_sealed_figures_match_what_check_opinions_prints(fresh: dict[str, Any]) -> None:
    found = sealed.recompute(ROOT)
    printed = "\n".join(cli.sealed_lines(found, sealed.PIN))
    s = fresh
    assert (
        f"{s['court.sealed.matched'].value} of {s['court.sealed.figures'].value} court-decided"
        f" figures matched, {s['court.sealed.mismatched'].value} mismatched,"
        f" {s['court.sealed.refused'].value} refused"
    ) in printed
    assert s["court.sealed.commit"].value == sealed.PIN.commit
    by_kind = s["court.sealed.matched_court_own"].value + s["court.sealed.matched_claim"].value
    assert by_kind == s["court.sealed.matched"].value
    # A refused figure can carry two reasons, so the reasons can add up to more.
    reasons = [v for k, v in s.items() if k.startswith("court.sealed.refused.")]
    assert reasons
    assert all(0 < f.value <= s["court.sealed.refused"].value for f in reasons)
    for fact in reasons:
        assert f"{fact.key.rsplit('.', 1)[1]}: {fact.value}" in printed


def test_the_graph_figures_are_what_the_committed_store_holds(fresh: dict[str, Any]) -> None:
    held = store.counts(ROOT / "data" / "every-heir.rl")
    assert fresh["graph.nodes"].value == held["nodes"]
    assert fresh["graph.relationships"].value == held["relationships"]
    assert fresh["graph.relationship_types"].value == len(held["types"])


def test_the_reed_figures_come_from_the_store(fresh: dict[str, Any]) -> None:
    assert fresh["reed.owners"].value == 8
    assert fresh["reed.smallest_share"].value == "1/40"
    assert fresh["reed.two_line_share"].value == "5/8"
    assert fresh["reed.two_line_paths"].value == 2
    assert fresh["reed.court_total"].value == "3/8"


def test_the_footprint_fact_is_the_scripts_count(fresh: dict[str, Any]) -> None:
    done = subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts" / "relate_footprint.py")],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=True,
    )
    assert f"{fresh['relate.capability_families'].value} of 24 " in done.stdout


def test_the_committed_sheet_is_fresh(mf: Any) -> None:
    assert mf.check(ROOT) == []


MAC_TIMING = Path("benchmarks/time-to-first-answer.json")


def test_quickstart_facts_match_the_timing_records(fresh: dict[str, Any]) -> None:
    found = {key: fact for key, fact in fresh.items() if key.startswith("quickstart.")}
    assert "quickstart.mac.machine" in found
    seen: set[str] = set()
    for path in (ROOT / "benchmarks").glob("time-to-first-answer*.json"):
        modes = json.loads(path.read_text(encoding="utf-8"))["cache"]
        name = "mac" if path.name == MAC_TIMING.name else path.stem.split("answer-", 1)[1]
        expected: dict[str, int | str] = {}
        for mode, entry in modes.items():
            key = f"quickstart.{name}.{mode}"
            expected.update(
                {f"{key}.{field}": f"{value:.1f}" for field, value in entry["median"].items()}
            )
            loads = [run["load_1m_at_start"] for run in entry["runs"]]
            expected[f"{key}.load_1m"] = f"{min(loads):.1f} to {max(loads):.1f}"
            expected[f"{key}.measured_on"] = entry["measured_on"]
            expected[f"{key}.runs"] = len(entry["runs"])
            expected[f"{key}.commit"] = entry["commit"][:7]
        machine = next(iter(modes.values()))["machine"]
        cpus = next(
            (entry["machine"]["cpus"] for entry in modes.values() if entry["machine"].get("cpus")),
            None,
        )
        cpu_label = f"{cpus} {'CPU' if cpus == 1 else 'CPUs'}, " if cpus else ""
        expected[f"quickstart.{name}.machine"] = (
            f"{machine['chip']}, {cpu_label}{machine['memory_gb']} GB, {machine['os']}"
        )
        for key, value in expected.items():
            fact = found[key]
            assert fact.value == value
            assert fact.tag == "MEASURED"
            assert path.relative_to(ROOT).as_posix() in fact.source
            assert "scripts/time_first_answer.py" in fact.source and "--check" in fact.source
        seen.update(expected)
    assert set(found) == seen


def test_quickstart_facts_include_a_second_machine(mf: Any, tmp_path: Path) -> None:
    path = tmp_path / MAC_TIMING
    path.parent.mkdir()
    path.write_bytes((ROOT / MAC_TIMING).read_bytes())
    runner = json.loads(path.read_text(encoding="utf-8"))
    runner_path = path.with_name("time-to-first-answer-github-ubuntu-24.04.json")
    for entry in runner["cache"].values():
        entry["machine"] = {"chip": "Test CPU", "cpus": 8, "memory_gb": 16, "os": "Linux"}
    cold = runner["cache"]["cold"]
    cold["measured_on"] = "2026-12-03"
    sample = cold["runs"][0]
    cold["runs"] = [dict(sample, load_1m_at_start=load) for load in (1.1, 2.2, 1.8)]
    cold["median"] = {key: sample[key] for key in cold["median"]}
    runner_path.write_text(json.dumps(runner), encoding="utf-8")

    facts = {fact.key: fact for fact in mf._timing(tmp_path)}
    assert facts["quickstart.mac.machine"].value.startswith("Apple M5 Pro, ")
    key = "quickstart.github-ubuntu-24.04"
    assert facts[f"{key}.machine"].value == "Test CPU, 8 CPUs, 16 GB, Linux"
    assert facts[f"{key}.cold.measured_on"].value == runner["cache"]["cold"]["measured_on"]
    assert facts[f"{key}.cold.load_1m"].value == "1.1 to 2.2"
    assert facts[f"{key}.warm.runs"].value == len(runner["cache"]["warm"]["runs"])
    assert runner_path.relative_to(tmp_path).as_posix() in facts[f"{key}.cold.load_1m"].source


@pytest.mark.parametrize(
    ("problem", "reason"),
    [
        ("missing file", "is missing"),
        ("missing key", "first_answer_seconds"),
        ("different machines", "the warm and cold entries name different machines"),
        ("different CPU counts", "the warm and cold entries name different machines"),
    ],
)
def test_bad_quickstart_record_stops_the_build(
    mf: Any, tmp_path: Path, problem: str, reason: str
) -> None:
    record = json.loads((ROOT / MAC_TIMING).read_text(encoding="utf-8"))
    path = tmp_path / MAC_TIMING
    if problem == "missing key":
        del record["cache"]["warm"]["median"]["first_answer_seconds"]
    elif problem == "different machines":
        record["cache"]["cold"]["machine"]["chip"] += " test"
    elif problem == "different CPU counts":
        record["cache"]["warm"]["machine"]["cpus"] = 8
        record["cache"]["cold"]["machine"]["cpus"] = 4
    if problem != "missing file":
        path.parent.mkdir()
        path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(mf.FactsError, match=reason) as error:
        mf.collect(tmp_path)
    assert "scripts/time_first_answer.py" in str(error.value)


def sheet_copy(tmp_path: Path) -> tuple[Path, Path]:
    facts = tmp_path / "FACTS.json"
    sheet = tmp_path / "FACTS.md"
    facts.write_bytes((ROOT / "facts" / "FACTS.json").read_bytes())
    sheet.write_bytes((ROOT / "docs" / "FACTS.md").read_bytes())
    return facts, sheet


def test_a_planted_wrong_number_fails_the_check(mf: Any, tmp_path: Path) -> None:
    facts, sheet = sheet_copy(tmp_path)
    doc = json.loads(facts.read_text(encoding="utf-8"))
    doc["facts"]["court.sealed.matched"]["value"] += 1
    facts.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    problems = mf.check(ROOT, facts, sheet)
    assert any("court.sealed.matched" in p for p in problems), problems


def test_a_missing_or_extra_fact_fails_the_check(mf: Any, tmp_path: Path) -> None:
    facts, sheet = sheet_copy(tmp_path)
    doc = json.loads(facts.read_text(encoding="utf-8"))
    doc["facts"].pop("graph.nodes")
    doc["facts"]["graph.invented"] = {"value": 1, "tag": "MEASURED", "what": "x", "source": "x"}
    facts.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    problems = "\n".join(mf.check(ROOT, facts, sheet))
    assert "graph.nodes" in problems
    assert "graph.invented" in problems


def test_a_hand_edited_sheet_fails_the_check(mf: Any, tmp_path: Path) -> None:
    facts, sheet = sheet_copy(tmp_path)
    sheet.write_text(sheet.read_text(encoding="utf-8").replace("1/40", "1/20"), encoding="utf-8")
    assert any("FACTS.md" in p for p in mf.check(ROOT, facts, sheet))


def test_a_commit_that_does_not_exist_fails_the_check(mf: Any, tmp_path: Path) -> None:
    facts, sheet = sheet_copy(tmp_path)
    doc = json.loads(facts.read_text(encoding="utf-8"))
    doc["built_at_commit"] = "0" * 40
    facts.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    sheet.write_text(mf.render_md(doc), encoding="utf-8")
    assert any("built_at_commit" in p for p in mf.check(ROOT, facts, sheet))


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def test_the_build_commit_must_be_head_or_before_it(mf: Any, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "commit", "-q", "--allow-empty", "-m", "one")
    first = git(repo, "rev-parse", "HEAD")
    git(repo, "commit", "-q", "--allow-empty", "-m", "two")
    assert mf.commit_problems(repo, first) == []
    assert mf.commit_problems(repo, git(repo, "rev-parse", "HEAD")) == []
    git(repo, "checkout", "-q", "-b", "side", first)
    git(repo, "commit", "-q", "--allow-empty", "-m", "side")
    side = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "main")
    assert "not HEAD or a commit before it" in mf.commit_problems(repo, side)[0]


def test_a_median_that_is_not_its_runs_median_is_refused(mf: Any, tmp_path: Path) -> None:
    path = tmp_path / MAC_TIMING
    path.parent.mkdir()
    record = json.loads((ROOT / MAC_TIMING).read_text(encoding="utf-8"))
    warm = record["cache"]["warm"]
    samples = zip(warm["runs"], (9, 10, 11), strict=True)
    warm["runs"] = [dict(run, first_answer_seconds=s) for run, s in samples]
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(mf.FactsError, match="first_answer_seconds is not the median of its runs"):
        mf._timing(tmp_path)


def test_a_timing_sample_that_is_not_a_number_is_refused(mf: Any, tmp_path: Path) -> None:
    path = tmp_path / MAC_TIMING
    path.parent.mkdir()
    record = json.loads((ROOT / MAC_TIMING).read_text(encoding="utf-8"))
    warm = record["cache"]["warm"]
    warm["runs"] = [dict(run, first_answer_seconds=True) for run in warm["runs"]]
    warm["median"]["first_answer_seconds"] = 1.0
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(
        mf.FactsError, match="first_answer_seconds holds a value that is not a number"
    ):
        mf._timing(tmp_path)


def test_the_sheet_check_tells_a_boolean_from_a_number(mf: Any) -> None:
    assert not mf.same_value(False, 0)
    assert not mf.same_value(True, 1.0)
    assert mf.same_value({"value": 1}, {"value": 1})


@pytest.mark.parametrize("bad", [float("nan"), float("inf")], ids=["nan", "inf"])
def test_a_timing_sample_that_is_not_finite_is_refused(mf: Any, tmp_path: Path, bad: float) -> None:
    path = tmp_path / MAC_TIMING
    path.parent.mkdir()
    record = json.loads((ROOT / MAC_TIMING).read_text(encoding="utf-8"))
    warm = record["cache"]["warm"]
    warm["runs"][0]["first_answer_seconds"] = bad
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(
        mf.FactsError, match="first_answer_seconds holds a value that is not a number"
    ):
        mf._timing(tmp_path)
