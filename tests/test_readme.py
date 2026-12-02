"""The README's quick start: the JUDGE blocks have the one-line form the submission kit's smoke
test reads, the expected text and the pasted output come from a real run, and every other
command the README prints runs on the committed store without changing it."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess

import pytest

from everyheir import cli, store
from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
COMMAND = "uv run everyheir check-opinions"


def text() -> str:
    return README.read_text(encoding="utf-8")


def field(readme: str, name: str, language: str) -> str:
    """The value between a JUDGE block's markers, read with the kit's own pattern: exactly one
    block, holding one fenced line."""
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    assert readme.count(start) == 1 and readme.count(end) == 1, name
    match = re.search(rf"(?m)^{start}\n```{language}\n([^\n]+)\n```\n{end}$", readme)
    assert match is not None, f"{name} must hold a single {language} line"
    return match[1].strip()


def fence_after(readme: str, marker: str) -> str:
    """The body of the first fenced block after the line that holds `marker`."""
    tail = readme[readme.index(marker) :]
    match = re.search(r"(?m)^```[a-z]*\n(.*?)^```$", tail, flags=re.DOTALL)
    assert match is not None, marker
    return match[1]


def test_the_quick_start_is_one_keyless_command() -> None:
    assert field(text(), "JUDGE-QUICK-START", "bash") == COMMAND


def test_the_expected_text_and_the_pasted_output_come_from_a_run(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["check-opinions"]) == 0
    out = capsys.readouterr().out
    expected = field(text(), "JUDGE-EXPECTED", "text")
    assert expected.startswith("Sealed blind result (engine 552ba1d7, commit 2da54fc): ")
    assert expected in out.splitlines()
    pasted = fence_after(text(), "The last lines it prints:")
    assert len(pasted.splitlines()) >= 8
    assert out.endswith(pasted)


def test_every_other_command_runs_and_leaves_the_store_as_it_was() -> None:
    lines = fence_after(text(), "### Ask the store yourself").splitlines()
    assert len(lines) == 3
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"}
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    files = sorted(p.name for p in store.STORE.parent.iterdir())
    outputs = []
    for line in lines:
        run = subprocess.run(
            ["bash", "-euo", "pipefail", "-c", line],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
        )
        assert run.returncode == 0, f"{line}\n{run.stdout}\n{run.stderr}"
        outputs.append(run.stdout)
    assert "J. C. Reed" in outputs[0] and "Not legal advice." in outputs[0]
    assert "matches data/MANIFEST.sha256" in outputs[1]
    row = fence_after(text(), "J. C. Reed's row:").strip()
    assert row in outputs[2].splitlines()
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in store.STORE.parent.iterdir()) == files
