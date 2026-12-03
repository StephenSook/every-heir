"""web/src/evidence/model-test.json carries the model test's results to the court check page. It is
written by web/scripts/model-test-evidence.py from facts/FACTS.json alone, so the page shows the
same numbers as FACTS: the full run as the headline and the pilot labelled as the pilot."""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

from everyheir.rules import REPO_ROOT

SCRIPT = REPO_ROOT / "web" / "scripts" / "model-test-evidence.py"
EVIDENCE = REPO_ROOT / "web" / "src" / "evidence" / "model-test.json"
TABLE = REPO_ROOT / "web" / "src" / "ui" / "ModelTestTable.tsx"


def facts() -> dict[str, Any]:
    sheet = json.loads((REPO_ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))
    return {k: v["value"] for k, v in sheet["facts"].items() if k.startswith("model_test.")}


def generated() -> str:
    run = subprocess.run(
        [sys.executable, "-I", str(SCRIPT)], capture_output=True, text=True, timeout=60
    )
    assert run.returncode == 0, run.stderr
    return run.stdout


def test_the_committed_evidence_is_what_the_script_writes() -> None:
    assert EVIDENCE.read_text(encoding="utf-8") == generated()


def test_every_number_on_the_page_is_a_fact() -> None:
    sheet = facts()
    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    assert evidence["registration"] == sheet["model_test.registration"]
    assert evidence["held_out"] == {
        "targets": sheet["model_test.held_out.targets"],
        "families": sheet["model_test.held_out.families"],
    }
    assert list(evidence["sets"]) == ["full", "pilot"]
    checked = 0
    for name, block in evidence["sets"].items():
        for key in ("model", "runs", "runs_per_case", "usd", "infra_errors", "not_made"):
            assert block[key] == sheet[f"model_test.{name}.{key}"], (name, key)
            checked += 1
        for part in ("held_out", "development"):
            for arm in ("A", "B"):
                for key, value in block[part][arm].items():
                    assert value == sheet[f"model_test.{name}.{part}.{arm}.{key}"], (name, key)
                    checked += 1
    assert checked == 2 * (6 + 10)
    assert evidence["sets"]["full"]["held_out"]["A"] == {
        "right": 20,
        "total": 35,
        "court_figure_stated": 15,
    }


def test_a_missing_fact_stops_the_script(tmp_path: Any) -> None:
    sheet = json.loads((REPO_ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))
    del sheet["facts"]["model_test.full.held_out.A.right"]
    broken = tmp_path / "FACTS.json"
    broken.write_text(json.dumps(sheet), encoding="utf-8")
    run = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--facts", str(broken)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode != 0 and run.stdout == ""
    assert "model_test.full.held_out.A.right" in run.stderr


def test_the_table_reads_the_evidence_and_no_longer_says_not_run() -> None:
    source = TABLE.read_text(encoding="utf-8")
    assert "from '../evidence/model-test.json'" in source
    assert "Not run yet" not in source
