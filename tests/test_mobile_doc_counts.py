"""The counts docs/mobile.md and docs/mobile-test.md quote come from the files they describe.

Each number is recomputed here from the committed vectors, exports, test sources and build
files, so a vector rebuild or a new test that changes one fails this test until the doc says so.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MOBILE = ROOT / "docs" / "mobile.md"
MOBILE_TEST = ROOT / "docs" / "mobile-test.md"

CORE_SENTENCE = (
    r"It holds (\d+) deaths in (\d+) families: (\d+) settle and (\d+) refuse, "
    r"across (\d+) refusal codes\."
)
SHARES_SENTENCE = (
    r"There are (\d+) settled shares, (\d+) with a line and (\d+) through two links or more\."
)
EXPORT_SENTENCE = r"died unsettled\)\. (\d+) deaths, (\d+) settled, owners at (\d+) dates\."
RANDOM_FAMILIES = r"The (\d+) test families in `vectors/random.json` \(seed (\d+)\)"
RANDOM_SENTENCE = (
    r"the same way: (\d+) deaths, (\d+) settled and (\d+) refused across (\d+) refusal codes, "
    r"owners at (\d+) dates\."
)
REMOTE_SENTENCE = (
    r"The (\d+) made-up families in `vectors/remote-heirs.json` for the nearest-degree and "
    r"after-born rules\. Of their (\d+) deaths, (\d+) settle and (\d+) are refused across (\d+) "
    r"refusal codes, with owners at (\d+) dates\."
)


def one(pattern: str, text: str) -> tuple[int, ...]:
    """The integers in the single match of `pattern`, so a doc with two or no matches fails."""
    found = re.findall(pattern, text)
    assert len(found) == 1, f"{pattern!r} matched {len(found)} times"
    groups = found[0] if isinstance(found[0], tuple) else (found[0],)
    return tuple(int(group) for group in groups)


def flat(path: Path) -> str:
    """The doc with every run of whitespace as one space, so a sentence may wrap anywhere."""
    return " ".join(path.read_text().split())


def core_deaths() -> tuple[list[dict[str, Any]], int]:
    vectors = json.loads((ROOT / "ios/EveryHeirCore/Tests/Vectors/core-vectors.json").read_text())
    deaths = [death for family in vectors["deaths"] for death in family["deaths"]]
    return deaths, len(vectors["deaths"])


def test_core_vector_counts_match_the_file() -> None:
    deaths, families = core_deaths()
    codes = {refusal["code"] for death in deaths for refusal in death.get("refused", [])}
    shares = [s for death in deaths if "settled" in death for s in death["settled"]["shares"]]
    settled = sum("settled" in death for death in deaths)
    refused = sum("refused" in death for death in deaths)
    text = flat(MOBILE)

    assert one(CORE_SENTENCE, text) == (len(deaths), families, settled, refused, len(codes))
    assert one(SHARES_SENTENCE, text) == (
        len(shares),
        sum(bool(share["line"]) for share in shares),
        sum(len(share["line"]) >= 2 for share in shares),
    )


def test_export_and_random_counts_match_the_files() -> None:
    skip = {"schema.json", "rules-only.json"}
    exports = [p for p in sorted((ROOT / "data/export").glob("*.json")) if p.name not in skip]
    export_deaths = [death for p in exports for death in json.loads(p.read_text())["deaths"]]
    export_settled = sum(bool(death.get("settled")) for death in export_deaths)

    corpus = json.loads((ROOT / "vectors/random.json").read_text())
    deaths = [death for family in corpus["vectors"] for death in family["deaths"]]
    settled = sum(death["settled"] for death in deaths)
    codes = {code for death in deaths for code in death["codes"]}
    text = flat(MOBILE)

    assert len(exports) == 9 and "The nine committed families in `data/export`" in text
    assert one(EXPORT_SENTENCE, text) == (len(export_deaths), export_settled, export_settled)
    assert one(RANDOM_FAMILIES, text) == (len(corpus["vectors"]), corpus["seed"])
    assert one(RANDOM_SENTENCE, text) == (
        len(deaths),
        settled,
        len(deaths) - settled,
        len(codes),
        settled,
    )


def test_remote_heirs_counts_match_the_file() -> None:
    corpus = json.loads((ROOT / "vectors/remote-heirs.json").read_text())
    deaths = [death for family in corpus["vectors"] for death in family["deaths"]]
    settled = sum(death["settled"] for death in deaths)
    codes = {code for death in deaths for code in death["codes"]}
    dates = sum(len(family["expected"]) for family in corpus["vectors"])
    assert one(REMOTE_SENTENCE, flat(MOBILE)) == (
        len(corpus["vectors"]),
        len(deaths),
        settled,
        len(deaths) - settled,
        len(codes),
        dates,
    )


def count(pattern: str, directory: str, glob: str) -> int:
    files = (ROOT / directory).rglob(glob)
    return sum(len(re.findall(pattern, path.read_text(), re.M)) for path in files)


def test_test_function_counts_match_the_sources() -> None:
    text = MOBILE_TEST.read_text()
    swift = r"\bfunc\s+test\w*\s*\("
    kotlin = r"^\s*@Test\b"
    for directory, pattern, glob in (
        ("ios/EveryHeirTests", swift, "*.swift"),
        ("ios/EveryHeirUITests", swift, "*.swift"),
        ("android/app/src/androidTest", kotlin, "*.kt"),
        ("android/core/src/test", kotlin, "*.kt"),
    ):
        row = rf"\| `{re.escape(directory)}` \| (\d+) \|"
        assert one(row, text) == (count(pattern, directory, glob),), directory
    # The sentence under the table names the iPhone UI count again.
    ui = count(swift, "ios/EveryHeirUITests", "*.swift")
    assert one(r"One of the (\d+) iPhone UI functions", text) == (ui,)


def test_the_record_names_the_versions_the_build_files_set() -> None:
    project = (ROOT / "ios/project.yml").read_text()
    version = re.search(r'MARKETING_VERSION: "([^"]+)"', project)
    build = re.search(r'CURRENT_PROJECT_VERSION: "([^"]+)"', project)
    gradle = (ROOT / "android/app/build.gradle.kts").read_text()
    name = re.search(r'versionName\s*=\s*"([^"]+)"', gradle)
    code = re.search(r"versionCode\s*=\s*(\d+)", gradle)
    assert version and build and name and code
    text = flat(MOBILE_TEST)
    assert f"`ios/project.yml` sets the iPhone app to {version[1]} ({build[1]})." in text
    assert f"`android/app/build.gradle.kts` sets the Android app to {name[1]} ({code[1]})." in text


def test_a_count_one_off_is_caught() -> None:
    """Control: the doc's real sentence with its death count raised by one no longer matches."""
    deaths, _ = core_deaths()
    text = flat(MOBILE)
    real = re.search(CORE_SENTENCE, text)
    assert real
    changed = text.replace(real[0], real[0].replace(real[1], str(int(real[1]) + 1), 1))
    assert one(CORE_SENTENCE, changed)[0] == len(deaths) + 1 != len(deaths)
