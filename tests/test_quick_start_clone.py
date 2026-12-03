"""Check the clone command at the start of the keyless quick start."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_clone_block_comes_before_the_judge_command_and_matches_origin() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    _, heading, tail = readme.partition("### Keyless quick start, without Docker\n")
    assert heading, "The README must have a keyless quick start."
    section = re.split(r"^#{2,3} ", tail, maxsplit=1, flags=re.MULTILINE)[0]
    before, marker, _ = section.partition("<!-- JUDGE-QUICK-START:START -->")
    assert marker, "The judge command must be in the keyless quick start."
    clone = re.search(
        r"^```bash\ngit clone https://github\.com/(StephenSook)/(every-heir)\.git"
        r" && cd every-heir\n```$",
        before,
        re.MULTILINE,
    )
    assert clone is not None, "The clone block must come before the judge command."

    origin = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if origin.returncode != 0 and "No such remote 'origin'" in origin.stderr:
        return
    assert origin.returncode == 0, origin.stderr
    target = re.search(r"[:/]([^:/\s]+)/([^/\s]+?)(?:\.git)?/?$", origin.stdout.strip())
    assert target is not None, origin.stdout
    assert tuple(part.casefold() for part in clone.groups()) == tuple(
        part.casefold() for part in target.groups()
    )
