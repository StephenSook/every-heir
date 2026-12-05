"""The README's "Where Relate runs" table: one row per surface, and every file a row links holds
the literal that row quotes, so the table can't drift from the code that runs Relate."""

from __future__ import annotations

import re

from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
HEADING = "### Where Relate runs"
SURFACES = ["CLI and Python", "Web page", "iPhone", "Android"]
ANDROID = "android/app/src/main/kotlin/com/stephensookra/everyheir/engine/"

# One claims row per file the table links: the literal the row quotes, which the file must hold.
CLAIMS = {
    "src/everyheir/engine.py": "read_only=not writable",
    "scripts/store_opens.py": "Graph.open(path)",
    "web/src/engine/verify.ts": "checkBytes",
    "web/src/engine/replay.ts": "new RelateDb()",
    "ios/EveryHeir/Engine/BundledStore.swift": "verifiedURL",
    "ios/EveryHeir/Engine/FamilySession.swift": "copyItem(at: url, to: copy)",
    ANDROID + "BundledStore.kt": "DigestOutputStream",
    ANDROID + "FamilyStore.kt": 'dir.resolve("working.rl")',
}


def table(readme: str) -> list[list[str]]:
    """The table's body rows, split into cells."""
    section = readme.split(HEADING, 1)[1].split("\n#", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith("| ")]
    assert len(lines) >= 3, "no table under " + HEADING
    assert re.fullmatch(r"\|( --- \|)+", lines[1]), lines[1]
    return [[cell.strip() for cell in line.strip("|").split(" | ")] for line in lines[2:]]


def problems(readme: str) -> list[str]:
    """What is wrong with the table: a surface missing, a link with no claims row, a quoted
    literal missing from the row or from the file."""
    found: list[str] = []
    rows = table(readme)
    if [row[0] for row in rows] != SURFACES:
        found.append(f"surfaces {[row[0] for row in rows]}")
    linked: list[str] = []
    for row in rows:
        text = " | ".join(row)
        quoted = re.findall(r"`([^`]+)`", text)
        for path in re.findall(r"\]\(([^)]+)\)", text):
            linked.append(path)
            literal = CLAIMS.get(path)
            if literal is None:
                found.append(f"{path}: no claims row")
                continue
            if literal not in quoted:
                found.append(f"{row[0]}: does not quote `{literal}`")
            file = REPO_ROOT / path
            if not file.is_file() or literal not in file.read_text(encoding="utf-8"):
                found.append(f"{path}: does not hold {literal}")
    if sorted(linked) != sorted(CLAIMS):
        found.append(f"linked {sorted(linked)}")
    return found


def test_every_linked_file_holds_what_its_row_quotes() -> None:
    assert problems(README.read_text(encoding="utf-8")) == []


def test_a_row_quoting_code_its_file_lacks_is_caught() -> None:
    readme = README.read_text(encoding="utf-8")
    planted = readme.replace("`new RelateDb()`", "`new RelateDb(path)`", 1)
    assert planted != readme
    assert any("new RelateDb()" in problem for problem in problems(planted))


def test_the_manifest_pins_each_single_file_store() -> None:
    """The table's note says each phone checks one SHA-256 for one file: the manifest has it."""
    manifest = (REPO_ROOT / "data" / "MANIFEST.sha256").read_text(encoding="utf-8")
    pinned = re.findall(r"(?m)^[0-9a-f]{64}  (data/[\w-]+\.rl)$", manifest)
    assert pinned == ["data/every-heir.rl", "data/rules-only.rl", "data/court-families.rl"]
