"""scripts/install-relate.sh: four builds of relate 1.5.0, each checked against its own pinned
SHA-256 before it's installed. CI installs the CLI with it, a file whose hash differs is never
installed, and the version the README says it prints is the one the installed CLI prints."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from everyheir.rules import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "install-relate.sh"
README = REPO_ROOT / "README.md"
CI = REPO_ROOT / ".github" / "workflows" / "ci.yml"
PIN = re.compile(r"(?m)^  ([\w|\- ]+)\) asset=(relate-[\w-]+) sha=([0-9a-f]{64}) ;;$")


def pins() -> dict[str, tuple[str, str]]:
    """Each platform label the script matches, to its asset and pinned SHA-256."""
    found: dict[str, tuple[str, str]] = {}
    for labels, asset, sha in PIN.findall(SCRIPT.read_text(encoding="utf-8")):
        for label in labels.split("|"):
            found[label.strip()] = (asset, sha)
    return found


def run(*args: str, platform: str | None = None) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PLATFORM"} | {"DO_NOT_TRACK": "1"}
    if platform is not None:
        env["RELATE_PLATFORM"] = platform
    return subprocess.run(
        ["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env, timeout=120
    )


def readme_version() -> str:
    readme = README.read_text(encoding="utf-8")
    tail = readme[readme.index("`~/.local/bin/relate --version` prints:") :]
    match = re.search(r"(?m)^```text\n(.*?)^```$", tail, flags=re.DOTALL)
    assert match is not None
    return match[1]


def test_the_script_pins_four_builds_of_relate_1_5_0() -> None:
    assert "\nversion=1.5.0\n" in SCRIPT.read_text(encoding="utf-8")
    found = pins()
    assert set(found) == {
        "Darwin-arm64",
        "Darwin-x86_64",
        "Linux-x86_64",
        "Linux-aarch64",
        "Linux-arm64",
    }
    assert sorted({asset for asset, _ in found.values()}) == [
        "relate-darwin-amd64",
        "relate-darwin-arm64",
        "relate-linux-amd64",
        "relate-linux-arm64",
    ]
    assert len({sha for _, sha in found.values()}) == 4


def test_ci_installs_relate_with_the_script_and_pins_it_nowhere_else() -> None:
    ci = CI.read_text(encoding="utf-8")
    assert 'bash scripts/install-relate.sh "$RUNNER_TEMP/relate-bin"' in ci
    assert "relatedb/relate/releases" not in ci
    assert all(sha not in ci for _, sha in pins().values())


def test_a_file_matching_its_pin_installs_and_prints_the_readme_version(tmp_path: Path) -> None:
    cli = shutil.which("relate")
    assert cli is not None, "the relate CLI 1.5.0 is needed"
    target = tmp_path / "bin"
    done = run("--from", cli, str(target))
    assert done.returncode == 0, done.stderr
    shown = subprocess.run(
        [str(target / "relate"), "--version"],
        capture_output=True,
        text=True,
        env=os.environ | {"DO_NOT_TRACK": "1"},
        timeout=60,
    )
    assert shown.returncode == 0 and shown.stderr == ""
    assert shown.stdout == readme_version()


def test_a_file_that_differs_from_its_pin_is_refused_and_nothing_installed(tmp_path: Path) -> None:
    junk = tmp_path / "relate"
    junk.write_bytes(b"not the relate CLI\n")
    for platform, (asset, sha) in pins().items():
        target = tmp_path / platform
        refused = run("--from", str(junk), str(target), platform=platform)
        assert refused.returncode == 1, (platform, refused.stderr)
        assert asset in refused.stderr and f"not the pinned {sha}" in refused.stderr
        assert not target.exists()


def test_a_platform_with_no_build_or_a_missing_file_stops_with_exit_2(tmp_path: Path) -> None:
    junk = tmp_path / "relate"
    junk.write_bytes(b"x")
    none = run("--from", str(junk), str(tmp_path / "bin"), platform="Plan9-mips")
    assert none.returncode == 2 and "no relate 1.5.0 build for Plan9-mips" in none.stderr
    missing = run("--from", str(tmp_path / "absent"), str(tmp_path / "bin"))
    assert missing.returncode == 2
    assert not (tmp_path / "bin").exists()


def test_a_newer_relate_already_in_the_folder_is_kept_and_exit_4_names_another_folder(
    tmp_path: Path,
) -> None:
    cli = shutil.which("relate")
    assert cli is not None, "the relate CLI 1.5.0 is needed"
    target = tmp_path / "bin"
    target.mkdir()
    theirs = target / "relate"
    ran = tmp_path / "ran"
    # A stand-in that would hang if the script ran it, and leaves a mark if it starts at all.
    theirs.write_text(f"#!/bin/sh\ntouch '{ran}'\nsleep 60\n", encoding="utf-8")
    theirs.chmod(0o755)
    before = theirs.read_bytes()
    start = time.monotonic()
    kept = run("--from", cli, str(target))
    assert time.monotonic() - start < 30
    assert kept.returncode == 4, kept.stderr
    assert theirs.read_bytes() == before and not ran.exists()
    assert f"{theirs} is already there and isn't the pinned relate 1.5.0" in kept.stderr
    assert "Nothing was installed" in kept.stderr
    assert 'bash scripts/install-relate.sh "$HOME/.local/share/every-heir/bin"' in kept.stderr
    assert kept.stdout == ""
    dangling = tmp_path / "dangling"
    dangling.mkdir()
    (dangling / "relate").symlink_to(tmp_path / "gone")
    refused = run("--from", cli, str(dangling))
    assert refused.returncode == 4, refused.stderr
    assert (dangling / "relate").is_symlink()


def test_the_pinned_relate_already_in_the_folder_installs_again(tmp_path: Path) -> None:
    cli = shutil.which("relate")
    assert cli is not None, "the relate CLI 1.5.0 is needed"
    # A backslash in the path made shasum print an escaped digest, which never matched the pin.
    target = tmp_path / "back\\slash" / "bin"
    assert run("--from", cli, str(target)).returncode == 0
    again = run("--from", cli, str(target))
    assert again.returncode == 0, again.stderr


def test_the_readme_says_a_newer_relate_stays_and_how_to_add_1_5_0() -> None:
    readme = README.read_text(encoding="utf-8")
    section = readme.split("### Install the relate CLI\n", 1)[1].split("\n### ", 1)[0]
    assert "Already have a newer relate? Keep it." in section
    assert "It stops with exit 4 and leaves yours as it was." in section
    assert 'bash scripts/install-relate.sh "$HOME/.local/share/every-heir/bin"' in section
    header = SCRIPT.read_text(encoding="utf-8").split("set -euo pipefail", 1)[0]
    assert "4 when DIR already holds a relate that isn't this pinned 1.5.0" in header
