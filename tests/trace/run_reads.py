"""Print, as JSON, every file inside the repository that a model-test run opens. An audit hook
is installed before the package is imported, then this does what `everyheir model-test` does:
load the rules, run the preflight, read the registration, build the case list, and run both arms
of every case once against a scripted client (arm B enters each case's facts through the tools).
Called by tests/test_run_inputs.py in a fresh interpreter."""

from __future__ import annotations

import contextlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
opened: set[str] = set()


def hook(event: str, args: tuple[object, ...]) -> None:
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        path = Path(os.fsdecode(args[0]))
        with contextlib.suppress(ValueError, OSError):
            opened.add((Path.cwd() / path).resolve().relative_to(ROOT).as_posix())


sys.addaudithook(hook)

from everyheir.modeltest import cases, command, facts, records, runner, smoke  # noqa: E402
from everyheir.rules import load_rules  # noqa: E402

book = load_rules(ROOT)
# The registered scoring file still gives gigger-v-white's reason as of registration, so this
# one problem is expected until a new registration. test_modeltest_offline.py pins that drift.
assert command.preflight(ROOT, book) in ([], [f"{cases.SCORING} is not the scoring the cases give"])
records.registration(ROOT)
listed = cases.case_list(ROOT, book)
found = [*listed.held_out, *listed.development]


def reply(content: list[dict[str, object]], stop: str = "end_turn") -> dict[str, object]:
    usage = {"input_tokens": 10, "output_tokens": 10}
    return {"model": runner.MODEL, "stop_reason": stop, "content": content, "usage": usage}


class Scripted:
    def __init__(self) -> None:
        self.messages = self

    def create(self, **body: object) -> dict[str, object]:
        messages = body["messages"]
        assert isinstance(messages, list)
        if "tools" not in body:
            return reply([{"type": "text", "text": json.dumps({"answers": []})}])
        if len(messages) > 1:
            return reply([{"type": "text", "text": "done"}])
        case = next(c for c in found if facts.shared_text(c, book) in messages[0]["content"])
        calls = smoke.tool_calls(facts.presented(case))
        uses: list[dict[str, object]] = [
            {"type": "tool_use", "id": f"u{n}", "name": name, "input": arguments}
            for n, (name, arguments) in enumerate(calls)
        ]
        return reply(uses, stop="tool_use")


batch = runner.run_batch(found, 1, book, Scripted(), 75, lambda e: False, 1)
assert {r.status for r in batch.runs} == {"scored"}, {r.status for r in batch.runs}
print(json.dumps(sorted(opened)))
