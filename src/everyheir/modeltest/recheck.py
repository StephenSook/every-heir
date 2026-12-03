"""What `model-test --check` needs from the code the runs ran under: the prompt files it sends,
its settings, each recorded run's problems once its reply is rebuilt (arm B's tool calls
replayed through a fresh graph), and each record set re-scored.

It imports nothing from everyheir. The caller passes the records module, so the same function
runs on this checkout's code and, in a fresh interpreter, on the registration commit's own code
(records.registered_values). It calls only functions the registration commit already had, with
the arguments it took then.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def values(
    records: Any, cases_root: Path, listed: Any, book: Any, loaded: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """loaded: per record set, its runs and its runs not made. Per run, the list of problems
    its reply gives, or None when its family isn't in the case list."""
    by_family = {c.family: c for c in (*listed.held_out, *listed.development)}
    specs = {(f, arm): records._spec(c, arm, book) for f, c in by_family.items() for arm in "AB"}
    found: dict[str, list[list[str] | None]] = {}
    rescored: dict[str, Any] = {}
    for name, data in loaded.items():
        found[name] = [
            None
            if r["family"] not in by_family
            else records.run_problems(
                r, by_family[r["family"]], book, specs[(r["family"], r["arm"])]
            )
            for r in data["runs"]
        ]
        rescored[name] = records.recompute(data["runs"], listed, data["not_made"])
    return {
        "prompts": records.prompt_files(cases_root, book),
        "config": records.config_document(),
        "runs": found,
        "rescored": rescored,
    }
