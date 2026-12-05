"""docs/CHANGES-AFTER-SEAL.md lists every engine change made after the held-out test was
sealed, so nobody can read a later run as the blind one. An engine change with no row, or a
row whose digest is not the engine's, fails here."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from everyheir import court_check as cc
from everyheir.rules import REPO_ROOT

DOC = REPO_ROOT / "docs" / "CHANGES-AFTER-SEAL.md"
SEAL_COMMIT = "2da54fc"
SEALED = json.loads((REPO_ROOT / "results" / "held-out-sealed.json").read_text(encoding="utf-8"))
ROW = re.compile(r"^\| (?P<commit>[0-9a-f]{7,40}|this commit) \| `(?P<digest>[0-9a-f]{64})` \|")


def git(*args: str, repo: Path = REPO_ROOT) -> str:
    run = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    return run.stdout


def rows(text: str) -> list[tuple[str, str]]:
    return [(m["commit"], m["digest"]) for m in map(ROW.match, text.splitlines()) if m]


def engine_commits_after_seal() -> list[str]:
    """Full SHAs, oldest first, of commits after the seal that touched an engine file: the
    files cc.engine_sha256 digests, so cypher/*.cypher and not the folders under cypher/."""
    paths = [*cc.ENGINE_FILES, ":(glob)cypher/*.cypher"]
    out = git("log", "--reverse", "--format=%H", f"{SEAL_COMMIT}..HEAD", "--", *paths)
    return out.split()


def introduced_by(digest: str, rev: str = "HEAD", repo: Path = REPO_ROOT) -> str | None:
    """The commit that added the row "| this commit | `digest`" to the doc, read at rev: the
    newest commit up to rev that changed how often the row's start appears. None when the doc
    at rev doesn't hold the row (the row isn't committed yet)."""
    start = f"| this commit | `{digest}` |"
    if start not in git("show", f"{rev}:docs/CHANGES-AFTER-SEAL.md", repo=repo):
        return None
    doc = "docs/CHANGES-AFTER-SEAL.md"
    out = git("log", "-n1", "--format=%H", "-S", start, rev, "--", doc, repo=repo)
    return out.strip() or None


def problems(text: str, touched: list[str], current: str, added: str | None) -> list[str]:
    """What is wrong with the doc's rows. `touched` is every engine commit after the seal, and
    `added` the commit that added the "this commit" row (None if it isn't committed yet). That
    row stands for the commit that added it, so it stays valid on every later commit, such as
    a lane's merge, while any later engine commit still needs a row of its own."""
    found = []
    listed = rows(text)
    if not listed:
        return ["no rows"]
    if listed[-1][1] != current:
        found.append("the last row's digest is not the engine's")
    if any(c == "this commit" for c, _ in listed[:-1]):
        found.append("'this commit' is only for the newest row, in the engine change itself")
    pending = listed[-1][0] == "this commit"
    if pending and added is not None and added not in touched:
        found.append(f"'this commit' was added in {added[:7]}, which didn't change the engine")
    for sha in touched:
        has_row = any(c != "this commit" and sha.startswith(c) for c, _ in listed)
        if not (has_row or (pending and sha == added)):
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
    text = DOC.read_text(encoding="utf-8")
    pending = [d for c, d in rows(text) if c == "this commit"]
    added = introduced_by(pending[-1]) if pending else None
    assert problems(text, touched, cc.engine_sha256(), added) == []


def test_a_pending_row_resolves_to_the_commit_that_added_it() -> None:
    """9aa92aa added its row as "this commit"; 3b9c02a later named it. Read at 9aa92aa or at
    any later commit that still has the row, it resolves to 9aa92aa."""
    digest = "7458752c6071589cbbac63d3840ed2cb15bfb9bc0bc85c1c09892e1cc35dfbb2"
    full = git("rev-parse", "9aa92aa").strip()
    assert introduced_by(digest, "9aa92aa") == full
    assert introduced_by(digest, "3b9c02a") is None
    assert introduced_by("0" * 64) is None


def test_a_pending_row_resolves_from_a_later_commit(tmp_path: Path) -> None:
    """A lane merges the pin and commits on top: the row still resolves to the pin."""
    digest = "9" * 64

    def commit(path: str, text: str) -> str:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
        git("add", path, repo=tmp_path)
        who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        git(*who, "-c", "commit.gpgsign=false", "commit", "-q", "-m", path, repo=tmp_path)
        return git("rev-parse", "HEAD", repo=tmp_path).strip()

    git("init", "-q", repo=tmp_path)
    commit("docs/CHANGES-AFTER-SEAL.md", "| aaaaaaa | `" + "1" * 64 + "` | x | y |\n")
    row = f"| this commit | `{digest}` | x | y |\n"
    pin = commit("docs/CHANGES-AFTER-SEAL.md", "| aaaaaaa | `" + "1" * 64 + f"` | x | y |\n{row}")
    later = commit("app/screen.txt", "a lane's own work")
    assert introduced_by(digest, later, tmp_path) == pin != later


def test_a_missing_row_a_stale_digest_and_a_stray_pending_row_are_caught() -> None:
    a, b, c, d = "a" * 40, "b" * 40, "c" * 40, "d" * 40
    d1, d2 = "1" * 64, "2" * 64
    good = f"| aaaaaaa | `{d1}` | x | y |\n| bbbbbbb | `{d2}` | x | y |\n"
    assert problems(good, [a, b], d2, None) == []
    assert problems(good, [a, b], d1, None) == ["the last row's digest is not the engine's"]
    one = f"| aaaaaaa | `{d1}` | x | y |\n"
    assert problems(one, [a, b], d1, None) == ["bbbbbbb changed the engine and has no row"]
    pending = f"| aaaaaaa | `{d1}` | x | y |\n| this commit | `{d2}` | x | y |\n"
    # Added in b, the engine change: green at b and at any later commit, such as a lane's merge.
    assert problems(pending, [a, b], d2, b) == []
    # Not committed yet: green before the commit, as long as every committed change has a row.
    assert problems(pending, [a], d2, None) == []
    assert problems(pending, [a, b], d2, None) == ["bbbbbbb changed the engine and has no row"]
    # A later engine change with no row of its own still fails.
    assert problems(pending, [a, b, d], d2, b) == ["ddddddd changed the engine and has no row"]
    # Added by a commit that didn't change the engine.
    assert problems(pending, [a, b], d2, c) == [
        "'this commit' was added in ccccccc, which didn't change the engine",
        "bbbbbbb changed the engine and has no row",
    ]
    stray = f"| this commit | `{d1}` | x | y |\n| bbbbbbb | `{d2}` | x | y |\n"
    assert problems(stray, [a, b], d2, a) == [
        "'this commit' is only for the newest row, in the engine change itself",
        "aaaaaaa changed the engine and has no row",
    ]
