"""Every repo guard proves it can fail: its --selftest plants violations and must see them."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SELFTESTS = {
    "scripts/research_leak_guard.sh": [
        "PASS public files",
        "PASS rejected all eight planted violations",
    ],
    "scripts/no_ai_trailers.sh": ["PASS clean history", "PASS rejected both forbidden lines"],
    "scripts/relate_version_assert.py": ["PASS installed package", "PASS rejected different"],
}


@pytest.mark.parametrize("script", sorted(SELFTESTS))
def test_guard_selftest_catches_its_planted_violations(script: str) -> None:
    command = [str(ROOT / script), "--selftest"]
    if script.endswith(".py"):
        command = [sys.executable, "-I", *command]
    done = subprocess.run(command, capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    for line in SELFTESTS[script]:
        assert line in done.stdout, (line, done.stdout)


def test_the_leak_guard_passes_on_this_repo() -> None:
    done = subprocess.run(
        [str(ROOT / "scripts" / "research_leak_guard.sh")], capture_output=True, text=True, cwd=ROOT
    )
    assert done.returncode == 0, done.stdout + done.stderr
    count = int(done.stdout.split("checked ")[1].split()[0])
    assert count >= 40, "the guard walked too few files to mean anything"
