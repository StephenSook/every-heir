"""scripts/judge_path_check.py, which CI's judge-path job runs on what the quick start printed
from a fresh clone: the README's expected line is there, and with the relate CLI on PATH the
output ends with the README's "The last lines it prints" block."""

from __future__ import annotations

import importlib.util
from typing import Any

from everyheir.rules import REPO_ROOT
from test_readme import fence_after

SCRIPT = REPO_ROOT / "scripts" / "judge_path_check.py"
README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")


def load() -> Any:
    spec = importlib.util.spec_from_file_location("judge_path_check", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_readmes_own_last_lines_pass() -> None:
    output = "installing...\n" + fence_after(README, "The last lines it prints:")
    assert load().problems(README, output, relate_on_path=True) == []


def test_a_missing_expected_line_fails() -> None:
    assert load().problems(README, "nothing useful\n", relate_on_path=False) == [
        "the output has no line equal to the README's expected line"
    ]


def test_with_relate_the_output_must_end_with_the_readme_block() -> None:
    expected = README.split("<!-- JUDGE-EXPECTED:START -->\n```text\n")[1].split("\n")[0]
    output = f"{expected}\nrelate CLI is not on PATH.\n"
    assert load().problems(README, output, relate_on_path=True) == [
        "the output doesn't end with the README's 'The last lines it prints' block"
    ]
    assert load().problems(README, output, relate_on_path=False) == []
