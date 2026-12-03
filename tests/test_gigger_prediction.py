"""gigger-v-white first settled under the 1982 and 1985 eras. Its prediction was committed on its
own, before any results file compared it, and the committed results still predict the same."""

from __future__ import annotations

import json
import subprocess
from typing import Any

from everyheir import court_check as cc
from everyheir.rules import REPO_ROOT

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


def test_the_committed_results_predict_what_was_recorded() -> None:
    record = json.loads((REPO_ROOT / PREDICTION).read_text(encoding="utf-8"))
    assert record["mode"] == "development" and record["written_before_any_comparison"] is True
    assert set(record["prediction"]) == set(cc.PREDICTION_KEYS)
    results = json.loads((REPO_ROOT / DEVELOPMENT).read_text(encoding="utf-8"))
    now = gigger(results)
    assert {k: now[k] for k in cc.PREDICTION_KEYS} == record["prediction"]


def test_the_prediction_was_committed_alone_before_any_results_settled_it() -> None:
    (added,) = git("log", "--diff-filter=A", "--format=%H", "--", PREDICTION).split()
    assert git("show", "--name-only", "--format=", added).split() == [PREDICTION]
    at_record = json.loads(git("show", f"{added}:{DEVELOPMENT}"))
    assert not settled(at_record), "the results already settled gigger when it was recorded"
    git("merge-base", "--is-ancestor", added, "HEAD")
    now = json.loads((REPO_ROOT / DEVELOPMENT).read_text(encoding="utf-8"))
    assert settled(now), "the results don't settle gigger"
