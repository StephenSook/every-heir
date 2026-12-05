"""`.env.example` and the code's real environment reads must agree, in both directions."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
READ_PATTERNS = [
    re.compile(r"os\.environ\.get\(\s*[\"']([A-Z][A-Z0-9_]*)[\"']"),
    re.compile(r"os\.getenv\(\s*[\"']([A-Z][A-Z0-9_]*)[\"']"),
    re.compile(r"os\.environ\[\s*[\"']([A-Z][A-Z0-9_]*)[\"']\s*\]"),
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]*)"),
    re.compile(r"import\.meta\.env\.([A-Z][A-Z0-9_]*)"),
]
# Variables the shipped product does not read, but the test or CI machinery does.
# PAGE_URL is the judge monitor's wrong-URL input (scripts/judge_monitor.py), set only by
# its workflow.
NOT_PRODUCT = {"CI", "PAGE_URL"}
# Keys listed for a feature that is not built yet. Each must stay unread until the feature
# lands, at which point it leaves this list. A key here that the code reads is a stale entry.
NOT_YET_READ: dict[str, str] = {}


def example_keys() -> set[str]:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    return set(re.findall(r"^([A-Z][A-Z0-9_]*)=", text, re.M))


def code_reads() -> set[str]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.split(b"\0")
    found: set[str] = set()
    for raw in listed:
        name = raw.decode()
        if not name.endswith((".py", ".ts", ".js", ".mjs", ".tsx")) or name.startswith("tests/"):
            continue
        text = (ROOT / name).read_text(encoding="utf-8")
        for pattern in READ_PATTERNS:
            found.update(pattern.findall(text))
    return found - NOT_PRODUCT


def test_every_variable_the_code_reads_is_in_env_example() -> None:
    missing = code_reads() - example_keys()
    assert not missing, f"read by the code but missing from .env.example: {sorted(missing)}"


def test_every_variable_in_env_example_is_read_or_named_as_not_yet_built() -> None:
    unused = example_keys() - code_reads() - set(NOT_YET_READ)
    assert not unused, f"in .env.example but nothing reads it: {sorted(unused)}"


def test_no_not_yet_built_entry_is_stale() -> None:
    stale = set(NOT_YET_READ) & code_reads()
    assert not stale, f"now read by the code; remove from NOT_YET_READ: {sorted(stale)}"
    assert set(NOT_YET_READ) <= example_keys()


def test_the_read_patterns_find_known_reads() -> None:
    sample = (
        'os.environ.get("A_KEY") os.getenv("B_KEY") os.environ["C_KEY"] '
        "process.env.D_KEY import.meta.env.E_KEY"
    )
    found = {m for p in READ_PATTERNS for m in p.findall(sample)}
    assert found == {"A_KEY", "B_KEY", "C_KEY", "D_KEY", "E_KEY"}
