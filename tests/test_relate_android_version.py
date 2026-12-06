"""The Android app runs an unreleased Relate build, and every surface that names it says so.

Relate's v1.5.0 release has no Android build, so android/relate-android.lock pins an AAR built
from relatedb/relate main at the PR #1108 merge. That commit is 41 commits after the v1.5.0 tag,
and an upstream commit on the way moved main to 1.5.1, so the engine inside reports 1.5.1. The
app's engine cell reads that version from the engine itself, so the Android app shows
"RELATE 1.5.1" while the iPhone shows "RELATE 1.5.0".

The upstream facts (the commit count and the commit that moved the version) can't be checked
offline. The lock file records them with the command that re-checks them, and these tests keep
the README and docs/mobile.md in step with the lock file. On a phone, EngineShellTest checks that
the engine reports the lock file's version.
"""

from __future__ import annotations

import re
from pathlib import Path

from everyheir.rules import REPO_ROOT

LOCK = REPO_ROOT / "android" / "relate-android.lock"
README = REPO_ROOT / "README.md"
MOBILE = REPO_ROOT / "docs" / "mobile.md"
MOBILE_TEST = REPO_ROOT / "docs" / "mobile-test.md"
ANDROID_MAIN = REPO_ROOT / "android" / "app" / "src" / "main"
ENGINE_VERSION_KT = ANDROID_MAIN / "kotlin/com/stephensookra/everyheir/engine/EngineVersion.kt"
ENGINE_SHELL_TEST = (
    REPO_ROOT / "android/app/src/androidTest/kotlin/com/stephensookra/everyheir/EngineShellTest.kt"
)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def flat(path: Path) -> str:
    """The file with every run of whitespace as one space, so wrapped lines read as one."""
    return " ".join(read(path).split())


def lock() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in read(LOCK).splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            values[key] = value
    return values


def ios_relate_version() -> str:
    found = re.search(r"exactVersion: (\S+)", read(REPO_ROOT / "ios" / "project.yml"))
    assert found, "ios/project.yml pins no Relate exactVersion"
    return found.group(1)


def test_the_lock_file_names_the_unreleased_engine() -> None:
    pins = lock()
    assert pins["version"] == "1.5.1"
    # EngineShellTest checks the engine reports `version`, so the engine version is the same.
    assert pins["engine_version"] == pins["version"]
    assert pins["base_release"] == "v1.5.0"
    assert re.fullmatch(r"[0-9a-f]{40}", pins["base_release_commit"])
    assert re.fullmatch(r"[0-9a-f]{40}", pins["version_commit"])
    assert re.fullmatch(r"[0-9a-f]{40}", pins["source_commit"])
    assert int(pins["commits_after_base_release"]) > 0
    text = read(LOCK)
    assert "The engine inside is unreleased too." in text
    compare = (
        f"gh api repos/relatedb/relate/compare/{pins['base_release']}...{pins['source_commit']}"
        " --jq .ahead_by"
    )
    assert compare in text


def test_the_readme_names_the_android_engine_precisely() -> None:
    pins = lock()
    said = read(README)
    assert (
        f"That commit is on relatedb/relate main, {pins['commits_after_base_release']} commits"
        f" after the {pins['base_release']} release, and isn't a release itself." in said
    )
    assert (
        f"Its engine reports {pins['engine_version']}, so the Android app shows"
        f" RELATE {pins['engine_version']} where the iPhone app shows"
        f" RELATE {ios_relate_version()}." in said
    )
    assert (
        "On the emulator and on two Android phones, its parity tests get the same shares, court"
        " checks and law search results as the Python engine on Relate 1.5.0." in said
    )


def test_the_mobile_doc_pins_the_same_facts() -> None:
    pins = lock()
    doc = flat(MOBILE)
    assert (
        f"| relate-android AAR | 1.5.1, built from `relatedb/relate@{pins['source_commit']}`"
        f" (the PR #1108 merge on main, {pins['commits_after_base_release']} commits after"
        f" {pins['base_release']}, not a release) |" in doc
    )
    assert f"Upstream commit `{pins['version_commit']}` moved main past" in doc
    assert (
        f"so the engine in the AAR reports {pins['engine_version']}, not"
        f" {ios_relate_version()}." in doc
    )
    assert (
        f"`gh api repos/relatedb/relate/compare/{pins['base_release']}...{pins['source_commit']}"
        f" --jq .ahead_by` prints {pins['commits_after_base_release']}." in doc
    )


def test_the_parity_claim_has_its_phone_record() -> None:
    record = flat(MOBILE_TEST)
    assert (
        "Pixel 10 (Android 17) and Galaxy A16 (SM-A166U, Android 16), from `528ac7cc`:"
        " `StoreParityTest`, `CourtVerdictTest` and `LawSearchTest` passed 17 of 17 on each"
        in record
    )


def test_the_banner_is_read_from_the_engine_not_typed() -> None:
    code = read(ENGINE_VERSION_KT)
    assert 'BundledCypher.text(assets, "engine_version")' in code
    assert '"RELATE ${read(it, assets)}"' in code
    statement = read(REPO_ROOT / "cypher" / "engine_version.cypher")
    assert "CALL dbms.components()" in statement
    sources = sorted(ANDROID_MAIN.rglob("*.kt"))
    assert len(sources) >= 10, f"walked only {len(sources)} Kotlin files"
    typed = [p for p in sources if re.search(r"RELATE \d", read(p))]
    assert typed == []
    shell = read(ENGINE_SHELL_TEST)
    assert "assertEquals(lockVersion, version)" in shell
    gradle = read(REPO_ROOT / "android" / "app" / "build.gradle.kts")
    assert '.single { it.startsWith("version=") }' in gradle
    assert 'testInstrumentationRunnerArguments["relateLockVersion"] = relateLockVersion' in gradle


def android_engine_called_1_5_0(text: str) -> list[str]:
    """Sentences that put the Android app or relate-android beside a 1.5.0 engine."""
    sentences = re.split(r"(?<=[.!?])\s+", text.replace("\n", " "))
    return [
        s
        for s in sentences
        if re.search(r"android", s, re.IGNORECASE)
        and re.search(r"engine 1\.5\.0|1\.5\.0 engine", s, re.IGNORECASE)
    ]


def test_the_engine_sentence_check_catches_a_planted_sentence() -> None:
    planted = "The Android app runs relate-android 1.5.1 (Relate engine 1.5.0). It works."
    assert android_engine_called_1_5_0(planted) == [
        "The Android app runs relate-android 1.5.1 (Relate engine 1.5.0)."
    ]
    assert android_engine_called_1_5_0("The iPhone app runs the Relate engine 1.5.0.") == []


def test_no_doc_calls_the_android_engine_1_5_0() -> None:
    docs = [README, *sorted((REPO_ROOT / "docs").glob("*.md"))]
    assert len(docs) >= 10, f"walked only {len(docs)} docs"
    found = {p.name: android_engine_called_1_5_0(read(p)) for p in docs}
    assert {name: hits for name, hits in found.items() if hits} == {}


def test_the_mobile_doc_names_the_app_versions_the_build_files_set() -> None:
    project = read(REPO_ROOT / "ios" / "project.yml")
    marketing = re.search(r'MARKETING_VERSION: "([^"]+)"', project)
    build = re.search(r'CURRENT_PROJECT_VERSION: "([^"]+)"', project)
    gradle = read(REPO_ROOT / "android" / "app" / "build.gradle.kts")
    name = re.search(r'versionName = "([^"]+)"', gradle)
    code = re.search(r"versionCode = (\d+)", gradle)
    assert marketing and build and name and code
    doc = flat(MOBILE)
    assert (
        f"`ios/project.yml` sets the iPhone app to {marketing.group(1)} ({build.group(1)})." in doc
    )
    assert (
        f"`android/app/build.gradle.kts` sets the Android app to {name.group(1)}"
        f" ({code.group(1)})." in doc
    )
