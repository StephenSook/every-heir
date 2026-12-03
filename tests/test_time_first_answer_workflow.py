"""Check the benchmark workflow triggers, permissions and steps."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/time-first-answer.yml"


def test_timing_workflow() -> None:
    assert WORKFLOW.is_file(), f"Missing workflow: {WORKFLOW.name}"
    source = WORKFLOW.read_text(encoding="utf-8")
    triggers = re.search(r"(?m)^on:\n((?:[ \t]+[^\n]*\n|\n)+)", source)
    assert triggers is not None
    assert triggers[1].strip("\n").splitlines() == [
        "  push:",
        "    branches:",
        '      - "bench/**"',
        "  workflow_dispatch:",
    ]
    assert re.findall(r"(?m)^ +runs-on: (\S+)$", source) == ["ubuntu-24.04"]
    permissions = re.search(r"(?m)^permissions:\n((?:[ \t]+[^\n]*\n|\n)+)", source)
    assert permissions is not None and permissions[1].strip() == "contents: read"
    assert len(re.findall(r"(?m)^ *permissions:", source)) == 1

    uses = re.findall(r"(?m)^ *(?:- )?uses: (\S+)", source)
    assert all(re.fullmatch(r"[^@]+@[0-9a-f]{40}", action) for action in uses)
    assert [action.split("@")[0] for action in uses] == [
        "actions/checkout",
        "astral-sh/setup-uv",
        "actions/upload-artifact",
    ]
    assert 'python-version: "3.13"' in source
    assert "enable-cache: false" in source
    assert "secrets." not in source

    command = "python scripts/time_first_answer.py --cache {} --runs 3"
    arguments = ' --machine github-ubuntu-24.04 --out "$RUNNER_TEMP/record.json"'
    cold = source.index(command.format("cold") + arguments)
    fill = source.index("uv sync --frozen")
    warm = source.index(command.format("warm") + arguments)
    upload = source.index("uses: actions/upload-artifact@")
    assert cold < fill < warm < upload
    assert "name: time-first-answer" in source[upload:]
    assert "path: ${{ runner.temp }}/record.json" in source[upload:]
