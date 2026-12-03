"""Bundle the model test's results from facts/FACTS.json for the court check page.

    python3 web/scripts/model-test-evidence.py > web/src/evidence/model-test.json

Every number comes from FACTS, which scripts/make_facts.py builds from the committed records only
after `everyheir model-test --check` passes. The full run comes first, as the headline, then the
pilot. A missing fact stops the script with nothing written.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SETS = ("full", "pilot")
SET_KEYS = ("model", "runs", "runs_per_case", "usd", "infra_errors", "not_made")
SPLIT = (
    "right",
    "total",
    "decided_right",
    "decided_total",
    "open_refused",
    "open_total",
    "court_figure_stated",
    "stated_where_undecided",
    "cost_usd",
    "p50_seconds",
)
ARM_KEYS = {
    "held_out": {"A": SPLIT, "B": (*SPLIT, "entry_errors")},
    "development": {"A": SPLIT, "B": SPLIT},
}


def evidence(facts: dict) -> dict:
    def fact(key: str) -> object:
        name = f"model_test.{key}"
        if name not in facts:
            raise SystemExit(f"facts/FACTS.json has no {name}: run python3 scripts/make_facts.py")
        return facts[name]["value"]

    return {
        "registration": fact("registration"),
        "held_out": {"targets": fact("held_out.targets"), "families": fact("held_out.families")},
        "sets": {
            name: {
                **{key: fact(f"{name}.{key}") for key in SET_KEYS},
                **{
                    part: {
                        arm: {key: fact(f"{name}.{part}.{arm}.{key}") for key in keys}
                        for arm, keys in arms.items()
                    }
                    for part, arms in ARM_KEYS.items()
                },
            }
            for name in SETS
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="model-test-evidence.py")
    parser.add_argument("--facts", type=Path, default=ROOT / "facts" / "FACTS.json")
    args = parser.parse_args()
    sheet = json.loads(args.facts.read_text(encoding="utf-8"))
    sys.stdout.write(json.dumps(evidence(sheet["facts"]), indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
