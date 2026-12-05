"""The "Check it yourself with the relate CLI" block in docs/try-it.md runs as printed: each line
on the committed store, the output exactly what the page shows, the store's bytes unchanged and no
file left beside it. The last line is a write that the read-only open refuses with exit 6."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

from everyheir import store
from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "docs" / "try-it.md"
HEADING = "### Check it yourself with the relate CLI"


def section() -> str:
    text = README.read_text(encoding="utf-8")
    return text.split(f"\n{HEADING}\n", 1)[1].split("\n### ", 1)[0]


def fences(language: str) -> list[str]:
    return re.findall(rf"(?ms)^```{language}\n(.*?)^```$", section())


def run(line: str) -> subprocess.CompletedProcess[str]:
    # relate prints errors differently when it thinks an agent is running it (CLAUDECODE or
    # AI_AGENT set: stderr only) than in a plain shell or CI (JSON on stdout too). The lines run
    # with only what a plain shell has, so a local run sees what CI and a judge see.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
    return subprocess.run(
        ["bash", "-euo", "pipefail", "-c", line],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )


def test_the_block_prints_what_the_readme_shows_and_leaves_the_store_alone() -> None:
    (commands,) = fences("bash")
    (shown,) = fences("text")
    lines = commands.splitlines()
    assert len(lines) == 3 and all("--read-only" in line for line in lines)
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    files = sorted(p.name for p in store.STORE.parent.iterdir())
    out = []
    for line in lines:
        result = run(line)
        assert result.returncode == 0, (line, result.stderr)
        out.append(result.stdout)
    assert "".join(out) == shown
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in store.STORE.parent.iterdir()) == files


def test_the_refused_write_exits_6_and_says_why() -> None:
    write = fences("bash")[0].splitlines()[-1].split(" > /dev/null")[0]
    assert " SET " in write
    result = run(write)
    assert result.returncode == 6
    assert "WriteOnReadOnlyAccessDatabase" in result.stdout + result.stderr


def test_the_same_write_works_on_a_copy_opened_for_writing(tmp_path: Path) -> None:
    """So the read-only open is the only reason the README's write is refused."""
    write = fences("bash")[0].splitlines()[-1].split(" > /dev/null")[0]
    copy = tmp_path / "copy.rl"
    shutil.copyfile(store.STORE, copy)
    writable = write.replace("data/every-heir.rl --read-only", f"'{copy}'")
    assert writable != write
    result = run(writable)
    assert result.returncode == 0, result.stderr
    check = run(
        f"DO_NOT_TRACK=1 relate --database '{copy}' --read-only --mode jsonl "
        "'MATCH (p:Person {id: \"jc-reed\"}) RETURN p.name AS name'"
    )
    assert check.stdout == '{"name":"Someone else"}\n'


def test_the_parameterized_lines_pass_their_values_as_parameters() -> None:
    lines = fences("bash")[0].splitlines()
    assert "--param id=jc-reed" in lines[0] and "{id: $id}" in lines[0]
