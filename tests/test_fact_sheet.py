"""docs/fact-sheet.md is what scripts/write_fact_sheet.py builds from FACTS.json, claims.yml and
the code, and each count's proof command gives the same number."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "write_fact_sheet.py"


def load() -> Any:
    spec = importlib.util.spec_from_file_location("write_fact_sheet", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["write_fact_sheet"] = module
    spec.loader.exec_module(module)
    return module


def test_the_committed_fact_sheet_is_current() -> None:
    run = subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stderr


def test_every_readme_claims_literal_has_a_primitive_row() -> None:
    sheet = load()
    found = {literal for literal, _, _, _ in sheet.primitives(ROOT)}
    claims = sheet._script("claims_grep").read_claims(ROOT / "README.md")
    assert found == set(claims)


def test_a_count_whose_command_disagrees_stops_the_build() -> None:
    sheet = load()
    rows = [("Refusal codes", "1", "`grep -c '\"code\":' docs/refusals.json`")]
    with pytest.raises(ValueError, match="gives"):
        sheet.check_counts(ROOT, rows)


def test_a_fact_key_that_is_not_in_the_sheet_stops_the_build() -> None:
    sheet = load()
    with pytest.raises(ValueError, match=r"is not in facts/FACTS\.json"):
        sheet._fill("{court.no_such_fact}", {})


def test_every_count_proof_runs_and_prints_its_value() -> None:
    """Each count's proof command is run, and a wrong value fails it: no proof is exempt."""
    sheet = load()
    rows = sheet.code_counts(ROOT)
    sheet.check_counts(ROOT, rows)
    for name, _, proof in rows:
        with pytest.raises(ValueError, match="gives"):
            sheet.check_counts(ROOT, [(name, "WRONG", proof)])


def test_the_ledger_counts_come_from_the_parsed_rows() -> None:
    sheet = load()
    ledger = sheet._script("claims_grep").parse_ledger(
        (ROOT / "claims" / "claims.yml").read_text(encoding="utf-8")
    )
    counts = {name: value for name, value, _ in sheet.code_counts(ROOT)}
    assert counts["Claims ledger rows"] == str(len(ledger))
    assert counts["Of those, rows that name a test (each other row says why it has none)"] == str(
        sum(1 for row in ledger if row.get("test"))
    )


def test_the_labels_say_only_what_the_proofs_show() -> None:
    page = (ROOT / "docs" / "fact-sheet.md").read_text(encoding="utf-8")
    for overclaim in ("person's check", "every client runs", "all runs", "re-run by"):
        assert overclaim not in page, overclaim
    for key in (
        "model_test.held_out.families",
        "model_test.held_out.targets",
        "model_test.full.runs_per_case",
        "quickstart.mac.warm.commit",
    ):
        assert f"`{key}`" in page, key


def test_the_command_reference_example_runs_the_script_once() -> None:
    reference = (ROOT / "docs" / "commands.md").read_text(encoding="utf-8")
    section = reference.split("## `scripts/write_fact_sheet.py`", 1)[1].split("\n## ", 1)[0]
    assert section.count("scripts/write_fact_sheet.py") == 2, section
    assert "Observed exit `0`" in section, section


def test_a_failed_lookup_in_a_pipe_fails_the_proof(tmp_path: Path) -> None:
    sheet = load()
    with pytest.raises(ValueError, match="gives"):
        sheet.check_counts(tmp_path, [("Cypher files", "0", "`ls cypher/*.cypher \\| wc -l`")])


def test_the_proofs_check_without_uv_on_the_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """The check runs a uv run python proof with the interpreter running it, so a pip setup
    with no uv still checks every count. Published proofs that import repo code use uv run
    python, never a bare python3 that may be older than 3.12."""
    sheet = load()
    rows = sheet.code_counts(ROOT)
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    sheet.check_counts(ROOT, rows)
    for name, _, proof in rows:
        if "import claims_grep" in proof or "from everyheir" in proof:
            assert proof.startswith("`uv run python "), name


def test_each_timing_row_names_both_commits() -> None:
    sheet = load()
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    facts["quickstart.mac.cold.commit"] = dict(facts["quickstart.mac.cold.commit"], value="c01d000")
    assert "c01d000" in "\n".join(sheet.fact_tables(facts))


def test_the_sheet_holds_the_values_the_film_shows() -> None:
    """The film shows the model id, the registration commit and the Relate WASM version the page
    loads, so each has a row with a proof."""
    page = (ROOT / "docs" / "fact-sheet.md").read_text(encoding="utf-8")
    for key in ("model_test.full.model", "model_test.registration"):
        assert f"`{key}`" in page, key
    sheet = load()
    counts = {name: (value, proof) for name, value, proof in sheet.code_counts(ROOT)}
    value, proof = counts["@relate/relate-wasm version the web page loads (web/package-lock.json)"]
    lock = json.loads((ROOT / "web" / "package-lock.json").read_text(encoding="utf-8"))
    assert value == lock["packages"]["node_modules/@relate/relate-wasm"]["version"]
    assert "package-lock.json" in proof


def test_the_sheet_holds_the_iphone_release_from_the_mobile_record() -> None:
    """The public lookup supplies the version on the store. The last approval and the last
    read-back each name the version and build they describe, from their own newest record."""
    sheet = load()
    counts = {name: value for name, value, _ in sheet.code_counts(ROOT)}
    assert counts["iPhone app version on the App Store, with its build (docs/mobile.md)"] == (
        "1.6, build 15"
    )
    approval = "Last recorded App Review approval: version, build and date (docs/mobile.md)"
    assert counts[approval] == "1.6, build 15, December 10, 2026"
    readback = "Last recorded App Store Connect read-back: version, build and date (docs/mobile.md)"
    assert counts[readback] == "1.6, build 15, December 10, 2026"
