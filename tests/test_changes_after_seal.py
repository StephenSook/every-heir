"""docs/CHANGES-AFTER-SEAL.md lists every engine change made after the held-out test was
sealed, so nobody can read a later run as the blind one. An engine change with no row, or a
row whose digest is not the engine's, fails here."""

from __future__ import annotations

import json
import re
import subprocess

from everyheir import court_check as cc
from everyheir.rules import REPO_ROOT

DOC = REPO_ROOT / "docs" / "CHANGES-AFTER-SEAL.md"
SEAL_COMMIT = "2da54fc"
SEALED = json.loads((REPO_ROOT / "results" / "held-out-sealed.json").read_text(encoding="utf-8"))
ROW = re.compile(r"^\| (?P<commit>[0-9a-f]{7,40}|this commit) \| `(?P<digest>[0-9a-f]{64})` \|")


def git(*args: str) -> str:
    run = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    return run.stdout


def rows(text: str) -> list[tuple[str, str]]:
    return [(m["commit"], m["digest"]) for m in map(ROW.match, text.splitlines()) if m]


def engine_commits_after_seal() -> list[str]:
    """Full SHAs, oldest first, of commits after the seal that touched an engine file."""
    paths = [*cc.ENGINE_FILES, "cypher"]
    out = git("log", "--reverse", "--format=%H", f"{SEAL_COMMIT}..HEAD", "--", *paths)
    return out.split()


def problems(text: str, head: str, touched: list[str], current: str) -> list[str]:
    found = []
    listed = rows(text)
    if not listed:
        return ["no rows"]
    if listed[-1][1] != current:
        found.append("the last row's digest is not the engine's")
    for i, (commit, _) in enumerate(listed):
        if commit == "this commit" and (i != len(listed) - 1 or head not in touched):
            found.append("'this commit' is only for the newest row, in the engine change itself")
    for sha in touched:
        has_row = any(c != "this commit" and sha.startswith(c) for c, _ in listed)
        pending = sha == head and listed[-1][0] == "this commit"
        if not (has_row or pending):
            found.append(f"{sha[:7]} changed the engine and has no row")
    return found


def test_the_doc_names_the_sealed_engine_and_commit() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert SEALED["engine_sha256"] in text and f"`{SEAL_COMMIT}`" in text
    at_seal = json.loads(git("show", f"{SEAL_COMMIT}:results/held-out-sealed.json"))
    assert at_seal["engine_sha256"] == SEALED["engine_sha256"]
    assert "rerun, not blind" in text


def test_every_engine_change_after_the_seal_has_a_row() -> None:
    touched = engine_commits_after_seal()
    assert len(touched) >= 2
    head = git("rev-parse", "HEAD").strip()
    text = DOC.read_text(encoding="utf-8")
    assert problems(text, head, touched, cc.engine_sha256()) == []


def test_a_missing_row_a_stale_digest_and_a_stray_pending_row_are_caught() -> None:
    a, b = "a" * 40, "b" * 40
    d1, d2 = "1" * 64, "2" * 64
    good = f"| aaaaaaa | `{d1}` | x | y |\n| bbbbbbb | `{d2}` | x | y |\n"
    assert problems(good, "c" * 40, [a, b], d2) == []
    assert problems(good, "c" * 40, [a, b], d1) == ["the last row's digest is not the engine's"]
    one = f"| aaaaaaa | `{d1}` | x | y |\n"
    assert problems(one, "c" * 40, [a, b], d1) == ["bbbbbbb changed the engine and has no row"]
    pending = f"| aaaaaaa | `{d1}` | x | y |\n| this commit | `{d2}` | x | y |\n"
    assert problems(pending, b, [a, b], d2) == []
    assert problems(pending, "c" * 40, [a, b], d2) == [
        "'this commit' is only for the newest row, in the engine change itself",
        "bbbbbbb changed the engine and has no row",
    ]
