"""The "Where Relate runs" tables. The full table, in docs/relate-notes.md, has one row per surface,
and every file a row links holds the literal that row quotes, so the table can't drift from the
code that runs Relate. The README keeps a short table: one row per client, the Relate build it
runs, and one code link, which holds the literal that row quotes."""

from __future__ import annotations

import os
import re
from pathlib import Path

from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
NOTES = REPO_ROOT / "docs" / "relate-notes.md"
README_HEADING = "### Where Relate runs"
HEADING = "## Where Relate runs"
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

# The Relate build each client runs, as the README's short table names it.
BUILDS = {
    "CLI and Python": "`relate-db` 1.5.0",
    "Web page": "`@relate/relate-wasm` 1.5.0",
    "iPhone": "The Relate Swift package 1.5.0",
    "Android": "relate-android 1.5.1",
}


def table(text: str, heading: str = HEADING) -> list[list[str]]:
    """The body rows of the table under a heading, split into cells."""
    section = text.split(f"\n{heading}\n", 1)[1].split("\n#", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith("| ")]
    assert len(lines) >= 3, "no table under " + heading
    assert re.fullmatch(r"\|( --- \|)+", lines[1]), lines[1]
    return [[cell.strip() for cell in line.strip("|").split(" | ")] for line in lines[2:]]


def repo_path(link: str, page: Path) -> str:
    """A link on a page, as a path from the repo root."""
    return Path(os.path.relpath(os.path.normpath(page.parent / link), REPO_ROOT)).as_posix()


def problems(notes: str) -> list[str]:
    """What is wrong with the full table: a surface missing, a link with no claims row, a quoted
    literal missing from the row or from the file."""
    found: list[str] = []
    rows = table(notes)
    if [row[0] for row in rows] != SURFACES:
        found.append(f"surfaces {[row[0] for row in rows]}")
    linked: list[str] = []
    for row in rows:
        text = " | ".join(row)
        quoted = re.findall(r"`([^`]+)`", text)
        for link in re.findall(r"\]\(([^)]+)\)", text):
            path = repo_path(link, NOTES)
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


def short_problems(readme: str) -> list[str]:
    """What is wrong with the README's short table: a client missing, a row that doesn't name its
    Relate build or has other than one code link, a link with no claims row, a quoted literal
    missing from the row or from the file."""
    found: list[str] = []
    rows = table(readme, README_HEADING)
    if [row[0] for row in rows] != SURFACES:
        found.append(f"clients {[row[0] for row in rows]}")
    for row in rows:
        text = " | ".join(row)
        build = BUILDS.get(row[0], "")
        if not build or build not in text:
            found.append(f"{row[0]}: does not name {build or 'a build'}")
        links = re.findall(r"\]\(([^)]+)\)", text)
        if len(links) != 1:
            found.append(f"{row[0]}: {len(links)} code links")
        quoted = re.findall(r"`([^`]+)`", text)
        for link in links:
            path = repo_path(link, README)
            literal = CLAIMS.get(path)
            if literal is None:
                found.append(f"{path}: no claims row")
                continue
            if literal not in quoted:
                found.append(f"{row[0]}: does not quote `{literal}`")
            file = REPO_ROOT / path
            if not file.is_file() or literal not in file.read_text(encoding="utf-8"):
                found.append(f"{path}: does not hold {literal}")
    return found


def test_every_linked_file_holds_what_its_row_quotes() -> None:
    assert problems(NOTES.read_text(encoding="utf-8")) == []


def test_a_row_quoting_code_its_file_lacks_is_caught() -> None:
    notes = NOTES.read_text(encoding="utf-8")
    planted = notes.replace("`new RelateDb()`", "`new RelateDb(path)`", 1)
    assert planted != notes
    assert any("new RelateDb()" in problem for problem in problems(planted))


def test_the_readme_short_table_names_each_build_and_its_code() -> None:
    assert short_problems(README.read_text(encoding="utf-8")) == []
    # The builds the short table names are the ones each client pins.
    assert '"relate-db==1.5.0"' in read("pyproject.toml")
    assert '"@relate/relate-wasm": "1.5.0"' in read("web/package.json")
    assert "exactVersion: 1.5.0" in read("ios/project.yml")
    assert "\nversion=1.5.1\n" in read("android/relate-android.lock")


def test_a_short_row_with_a_wrong_build_or_code_is_caught() -> None:
    readme = README.read_text(encoding="utf-8")
    code = readme.replace("`verifiedURL`", "`verifiedURL(path)`", 1)
    assert code != readme
    assert any("verifiedURL" in problem for problem in short_problems(code))
    build = readme.replace("| relate-android 1.5.1 ", "| relate-android 1.5.0 ", 1)
    assert build != readme
    assert any("relate-android 1.5.1" in problem for problem in short_problems(build))


def test_the_manifest_pins_each_single_file_store() -> None:
    """The table's note says each phone checks one SHA-256 for one file: the manifest has it."""
    manifest = (REPO_ROOT / "data" / "MANIFEST.sha256").read_text(encoding="utf-8")
    pinned = re.findall(r"(?m)^[0-9a-f]{64}  (data/[\w-]+\.rl)$", manifest)
    assert pinned == ["data/every-heir.rl", "data/rules-only.rl", "data/court-families.rl"]


def section() -> str:
    """The full Where Relate runs section in docs/relate-notes.md, on one line."""
    text = " ".join(NOTES.read_text(encoding="utf-8").split())
    return text.split(f" {HEADING} ", 1)[1].split(" ## ", 1)[0]


def readme_section() -> str:
    """The README's short Where Relate runs section, on one line."""
    text = " ".join(README.read_text(encoding="utf-8").split())
    return text.split(f" {README_HEADING} ", 1)[1].split(" ### ", 1)[0]


def read(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def test_each_client_runs_the_shared_cypher_and_draws_its_lines_as_the_readme_says() -> None:
    """All four clients load their statements from cypher/ and read a court family's owners with
    holdings.cypher. Land in other states reads them with holdings.cypher on the page and the
    iPhone, and in Kotlin on Android. Each client draws an owner's lines of descent its own way,
    and docs/relate-notes.md says which. The README keeps the first two sentences."""
    said = section()
    shared = (
        "All four clients run their Cypher from the same [cypher/]({}) folder, and all four"
        " get a court family's owners from `holdings.cypher`. For land in other states, the page"
        " and the iPhone run `holdings.cypher` on each state's own store, and the Android app's"
        " Land in other states screen works its owners out in Kotlin (`FamilyGraph.holdings`),"
        " with no Relate store."
    )
    assert shared.format("cypher/") in readme_section()
    assert shared.format("../cypher/") in said
    # Land in other states: the page and the iPhone read holdings.cypher, Android its own graph.
    assert "owners.set(id, readHoldings(db, id, asof))" in read("web/src/engine/state-worksheet.ts")
    assert "StoreHoldings.owners(of: id, asOf: asOf, in: tx)" in read(
        "ios/EveryHeir/Engine/StateWorksheet.swift"
    )
    assert 'BundledCypher.statement(named: "holdings"' in read(
        "ios/EveryHeir/Engine/StoreSettle.swift"
    )
    android_states = read(
        "android/core/src/main/kotlin/com/stephensookra/everyheir/core/StateWorksheet.kt"
    )
    assert "db: FamilyGraph" in android_states and "db.holdings(id, date)" in android_states
    assert "fun holdings(tract: String, asOf: CivilDate)" in read(
        "android/core/src/main/kotlin/com/stephensookra/everyheir/core/FamilyGraph.kt"
    )
    assert "StateWorksheets(book(assets)).read(family, asOf)" in read(f"{ANDROID}StateLand.kt")
    # The shared folder: the CLI's loader, the page's glob, the iPhone bundle, Android's assets.
    assert 'query("holdings")' in read("src/everyheir/engine.py")
    assert "cypher/*.cypher" in read("web/src/engine/queries.ts")
    assert "loadCypher('holdings')" in read("web/src/engine/replay.ts")
    assert "- path: ../cypher" in read("ios/project.yml")
    assert 'BundledCypher.statement(named: "holdings"' in read(
        "ios/EveryHeir/Screens/LandView.swift"
    )
    assert 'rootDir.resolve("../cypher")' in read("android/app/build.gradle.kts")
    assert 'queries.run(conn, "holdings"' in read(f"{ANDROID}StoreRunner.kt")
    # Each owner's lines of descent.
    assert (
        "The page reads them with `owner_path_steps.cypher`, the Android app reads the"
        " `PASSED_TO` edges and joins them in Kotlin, and the iPhone walks its settlement plans"
        " in Swift." in said
    )
    assert "query<StepRow>(db, 'owner_path_steps'" in read("web/src/engine/paths.ts")
    store = read(f"{ANDROID}FamilyStore.kt")
    assert 'queries.run(conn, "store_relationships").filter { it["type"] == "PASSED_TO" }' in store
    worksheet = read("ios/EveryHeir/Engine/Worksheet.swift")
    assert "let plans = Dictionary(snapshot.plans.map" in worksheet
    assert "owner_path_steps" not in worksheet


def test_the_readme_names_the_relate_build_each_client_pins() -> None:
    said = section()
    assert (
        "The CLI and Python use the `relate-db` Python package 1.5.0, which runs the engine, and"
        " the `relate` CLI 1.5.0, which writes the stores." in said
    )
    assert '"relate-db==1.5.0"' in read("pyproject.toml")
    assert 'PIN = "1.5.0"' in read("scripts/relate_version_assert.py")
    assert (
        "The page uses `@relate/relate-wasm` 1.5.0, and the iPhone app the Relate Swift package"
        " 1.5.0." in said
    )
    assert '"@relate/relate-wasm": "1.5.0"' in read("web/package.json")
    assert "exactVersion: 1.5.0" in read("ios/project.yml")
    lock = read("android/relate-android.lock")
    assert "\nversion=1.5.1\n" in lock
    assert "\nsource_commit=567c79367b47c22fe0f706a25dbabed9d6cb4d69\n" in lock
    assert "relatedb/relate PR #1108" in lock
    assert (
        "Relate's v1.5.0 release has no Android build, so I built relate-android 1.5.1 from the"
        " relatedb/relate commit that merged PR #1108." in said
    )
    assert "The v1.5.0\n# release has no Android build." in lock
