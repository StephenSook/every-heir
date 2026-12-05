"""The README's License section: the derived-data line names folders that exist, and the
third-party table lists every direct dependency the manifests declare, at the version they pin,
with the license the lockfile or the package itself states."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tomllib
from importlib import metadata

from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
LICENSES = REPO_ROOT / "docs/licenses.md"
OFL = "SIL OPEN FONT LICENSE Version 1.1"
FONT_LICENSES = {
    "Geist Mono font files": (
        "ios/EveryHeir/Fonts/GeistMono-OFL.txt",
        "android/app/src/main/assets/licenses/GeistMono-OFL.txt",
    ),
    "Phudu font files": (
        "ios/EveryHeir/Fonts/Phudu-OFL.txt",
        "android/app/src/main/assets/licenses/Phudu-OFL.txt",
    ),
}


def license_section(text: str) -> str:
    return text.split("\n### License\n", 1)[1]


def table(text: str) -> dict[str, tuple[str, str]]:
    """Package name to (version, license), the name being the first column's backticked part."""
    rows = re.findall(r"(?m)^\| (.+?) \| (.+?) \| (.+?) \| (.+?) \|$", text)
    found: dict[str, tuple[str, str]] = {}
    for name, version, licence, _ in rows:
        if name == "Package" or set(name) <= {"-", " "}:
            continue
        ticked = re.match(r"`([^`]+)`", name)
        key = ticked.group(1) if ticked else name
        assert key not in found, key
        found[key] = (version, licence)
    return found


def declared() -> dict[str, tuple[str, str | None]]:
    """Every direct dependency each manifest declares: name to (version, license if stated)."""
    want: dict[str, tuple[str, str | None]] = {}
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    pins = [*project["dependencies"], *project["optional-dependencies"]["model-test"]]
    for pin in pins:
        name, version = pin.split("==")
        want[name] = (version, None)
    package = json.loads((REPO_ROOT / "web" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((REPO_ROOT / "web" / "package-lock.json").read_text(encoding="utf-8"))
    for name, version in package["dependencies"].items():
        locked = lock["packages"][f"node_modules/{name}"]
        assert locked["version"] == version, name
        want[name] = (version, locked["license"])
    core = lock["packages"]["node_modules/workbox-core"]
    want["workbox"] = (core["version"], core["license"])
    cli = (REPO_ROOT / "scripts" / "install-relate.sh").read_text(encoding="utf-8")
    want["relate"] = (re.search(r"(?m)^version=(\S+)$", cli).group(1), None)  # type: ignore[union-attr]
    project_yml = (REPO_ROOT / "ios" / "project.yml").read_text(encoding="utf-8")
    for url, version in re.findall(r"url: https://(\S+)\n\s+exactVersion: (\S+)", project_yml):
        want[url] = (version, None)
    resolved = json.loads(
        (REPO_ROOT / "ios" / "EveryHeirCore" / "Package.resolved").read_text(encoding="utf-8")
    )
    for pin in resolved["pins"]:
        want[pin["location"].removeprefix("https://")] = (pin["state"]["version"], None)
    gradle = (REPO_ROOT / "android" / "app" / "build.gradle.kts").read_text(encoding="utf-8")
    android_lock = (REPO_ROOT / "android" / "relate-android.lock").read_text(encoding="utf-8")
    relate_android = re.search(r"(?m)^version=(\S+)$", android_lock).group(1)  # type: ignore[union-attr]
    for coordinate in re.findall(r'(?m)^\s+implementation\((?:platform\()?"([^"]+)"', gradle):
        group, artifact, *rest = coordinate.split(":")
        version = rest[0] if rest else "from the BOM"
        if version == "$relateLockVersion":
            version = relate_android
        want[f"{group}:{artifact}"] = (version, None)
    return want


def missing(text: str) -> list[str]:
    shown = table(text)
    problems = []
    for name, (version, licence) in declared().items():
        if name not in shown:
            problems.append(f"{name} is not in the table")
            continue
        if not shown[name][0].startswith(version):
            problems.append(f"{name} is {version}, the table says {shown[name][0]}")
        if licence is not None and shown[name][1] != licence:
            problems.append(f"{name} is {licence}, the table says {shown[name][1]}")
    return problems


def test_every_direct_dependency_is_listed_at_its_pin_and_license() -> None:
    assert missing(LICENSES.read_text(encoding="utf-8")) == []
    assert len(declared()) >= 15


def test_a_dropped_or_stale_row_is_caught() -> None:
    text = LICENSES.read_text(encoding="utf-8")
    dropped = re.sub(r"(?m)^\| `preact` \|.*\n", "", text, count=1)
    stale = text.replace("| `@dagrejs/dagre` | 3.1.4 |", "| `@dagrejs/dagre` | 3.1.3 |", 1)
    relicensed = text.replace("| `preact` | 10.29.8 | MIT |", "| `preact` | 10.29.8 | ISC |", 1)
    for planted, said in (
        (dropped, "preact is not in the table"),
        (stale, "@dagrejs/dagre is 3.1.4"),
        (relicensed, "preact is MIT"),
    ):
        assert planted != text
        assert any(said in p for p in missing(planted)), said


def test_the_relate_rows_carry_the_license_relate_states() -> None:
    shown = table(LICENSES.read_text(encoding="utf-8"))
    relate = [
        "relate-db",
        "relate",
        "@relate/relate-wasm",
        "github.com/relatedb/relate",
        "ai.relatedb:relate-android",
    ]
    assert {shown[name][1] for name in relate} == {"Apache-2.0"}
    classifiers = metadata.metadata("relate-db").get_all("Classifier") or []
    assert "License :: OSI Approved :: Apache Software License" in classifiers
    assert metadata.version("relate-db") == shown["relate-db"][0]
    executable = shutil.which("relate")
    assert executable, "install the relate CLI 1.5.0 (scripts/install-relate.sh)"
    said = subprocess.run([executable, "--version"], capture_output=True, text=True, timeout=20)
    assert "License: Apache 2.0" in said.stdout
    android_lock = (REPO_ROOT / "android" / "relate-android.lock").read_text(encoding="utf-8")
    commit = re.search(r"(?m)^source_commit=(\w+)$", android_lock).group(1)  # type: ignore[union-attr]
    assert f"built from relatedb/relate at {commit[:7]}" in shown["ai.relatedb:relate-android"][0]


def test_the_font_rows_match_the_shipped_license_texts() -> None:
    shown = table(LICENSES.read_text(encoding="utf-8"))
    for name, paths in FONT_LICENSES.items():
        assert shown[name][1] == "OFL-1.1"
        for path in paths:
            assert OFL in (REPO_ROOT / path).read_text(encoding="utf-8"), path


def test_the_derived_data_line_names_folders_that_exist() -> None:
    section = license_section(README.read_text(encoding="utf-8"))
    line = next(p for p in section.split("\n\n") if "CC0 1.0" in p)
    folders = re.findall(r"`([a-z]+)/`", line)
    assert folders == ["data", "families", "vectors", "eval"]
    for folder in folders:
        assert (REPO_ROOT / folder).is_dir(), folder
    for words in ("public domain", "Caselaw Access Project", "attribution", "same terms"):
        assert words in line, words
    assert "keeps that source's license" in line


def test_the_code_is_under_the_apache_license_the_readme_names() -> None:
    section = license_section(README.read_text(encoding="utf-8"))
    assert "The code is under the [Apache License 2.0](LICENSE)." in section
    head = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8").split()[:5]
    assert head == ["Apache", "License", "Version", "2.0,", "January"]
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "Apache-2.0"
