"""gigger-v-white first settled under the 1982 and 1985 eras. Its prediction was committed on its
own, before any results file compared it, and the committed results still predict the same."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from everyheir import court_check as cc

# This checkout, from the test's own path, not wherever the installed package points.
REPO_ROOT = Path(__file__).resolve().parents[1]

PREDICTION = "results/gigger-v-white-prediction.json"
DEVELOPMENT = "results/check-opinions-development.json"


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


def gigger(results: dict[str, Any]) -> dict[str, Any]:
    (found,) = [f for f in results["families"] if f["id"] == "gigger-v-white"]
    return dict(found)


def settled(results: dict[str, Any]) -> bool:
    deaths = gigger(results)["deaths"]
    return bool(deaths) and all(d["settled"] for d in deaths)


def marks(node: Any) -> list[bool]:
    if isinstance(node, dict):
        found = [node["person_checked"]] if "person_checked" in node else []
        return found + [m for value in node.values() for m in marks(value)]
    if isinstance(node, list):
        return [m for value in node for m in marks(value)]
    return []


def unmarked(node: Any) -> Any:
    if isinstance(node, dict):
        return {k: unmarked(v) for k, v in node.items() if k != "person_checked"}
    if isinstance(node, list):
        return [unmarked(v) for v in node]
    return node


def test_the_committed_results_predict_what_was_recorded() -> None:
    """The person check of the 1982 and 1985 eras came after the prediction. It changes the
    recorded-check mark on gigger-v-white's death and nothing else the prediction recorded."""
    record = json.loads((REPO_ROOT / PREDICTION).read_text(encoding="utf-8"))
    assert record["mode"] == "development" and record["written_before_any_comparison"] is True
    assert set(record["prediction"]) == set(cc.PREDICTION_KEYS)
    results = json.loads((REPO_ROOT / DEVELOPMENT).read_text(encoding="utf-8"))
    now = {k: gigger(results)[k] for k in cc.PREDICTION_KEYS}
    assert unmarked(now) == unmarked(record["prediction"])
    assert False in marks(record["prediction"]["deaths"])
    assert all(marks(now["deaths"]))


def test_the_prediction_was_committed_alone_before_any_results_settled_it() -> None:
    (added,) = git("log", "--diff-filter=A", "--format=%H", "--", PREDICTION).split()
    assert git("show", "--name-only", "--format=", added).split() == [PREDICTION]
    # The file today is the file as recorded, so no later commit rewrote the prediction.
    recorded = subprocess.run(
        ["git", "show", f"{added}:{PREDICTION}"], cwd=REPO_ROOT, capture_output=True, check=True
    ).stdout
    assert (REPO_ROOT / PREDICTION).read_bytes() == recorded
    at_record = json.loads(git("show", f"{added}:{DEVELOPMENT}"))
    assert not settled(at_record), "the results already settled gigger when it was recorded"
    git("merge-base", "--is-ancestor", added, "HEAD")
    now = json.loads((REPO_ROOT / DEVELOPMENT).read_text(encoding="utf-8"))
    assert settled(now), "the results don't settle gigger"
