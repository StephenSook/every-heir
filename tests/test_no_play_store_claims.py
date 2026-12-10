"""Check how the judge pages describe the Android app."""

from __future__ import annotations

import importlib.util
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SURFACES = {
    "README.md": None,
    "AGENTS.md": None,
    "docs": "*.md",
    "web/index.html": None,
    "web/src": "*",
    "web/public": "*",
    "ios/app-store/listing.json": None,
    "ios/app-store/STORE-TEXT.md": None,
    "ios/app-store/review-notes.txt": None,
    "ios/app-store/privacy-and-review-answers.md": None,
}
SKIP_FOLDERS = {"research", "private", "heldout", "heldout-handoff"}
PLAY_STORE_CLAIM = re.compile(r"google play|play store|play console|get it on play", re.IGNORECASE)


def _surface_files(root: Path) -> Iterator[Path]:
    for name, pattern in SURFACES.items():
        relative = Path(name)
        prefixes = (*reversed(relative.parents), relative)
        if any((root / prefix).is_symlink() for prefix in prefixes):
            continue
        path = root / relative
        if pattern is None:
            yield path
            continue
        for directory, folders, filenames in path.walk():
            folders[:] = [folder for folder in folders if folder.casefold() not in SKIP_FOLDERS]
            for filename in filenames:
                file = directory / filename
                if file.match(pattern):
                    yield file


def _scan(root: Path) -> tuple[set[str], list[str]]:
    scanned: set[str] = set()
    hits: list[str] = []
    for path in sorted(_surface_files(root)):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if "\x00" in content:
            continue
        name = path.relative_to(root).as_posix()
        scanned.add(name)
        hits.extend(
            f"{name}:{number}: {line}"
            for number, line in enumerate(content.splitlines(), start=1)
            if PLAY_STORE_CLAIM.search(line)
        )
    return scanned, hits


def test_judge_facing_text_has_no_play_store_claims() -> None:
    scanned, hits = _scan(ROOT)
    assert not hits, "\n".join(hits)
    assert "README.md" in scanned
    assert len(scanned) >= 10, f"The scan read only {len(scanned)} text files."


def test_readme_says_where_the_android_apk_stands() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    paragraphs = re.split(r"\n[ \t]*\n", readme)
    start = "The iPhone app is SwiftUI"
    paragraph = next((text for text in paragraphs if text.startswith(start)), "")
    phone_apps = " ".join(paragraph.split())
    # The signed APK is a GitHub release, linked from the phone apps paragraph.
    release = "https://github.com/StephenSook/every-heir/releases/tag/android-1.6.0"
    assert re.search(
        r"\bAndroid app\b.*\bThe signed Android APK is a \[GitHub release\]\("
        + re.escape(release)
        + r"\)",
        phone_apps,
    ), "The phone apps paragraph must say where the Android APK stands."
    assert "not published" not in phone_apps
    sheet = fact_sheet()
    version, _, release_date = sheet.public_app_store_release()
    assert (
        f"Version {version} is on the [App Store](https://apps.apple.com/us/app/id6841860270), "
        f"released {release_date}."
    ) in phone_apps
    # The feature table moved from the README to docs/mobile.md's Phone apps section.
    mobile = (ROOT / "docs" / "mobile.md").read_text(encoding="utf-8")
    header = (
        f"| Feature | Web page | iPhone (App Store {version}) | Android ([APK 1.6.0]({release})) |"
    )
    assert header in mobile.split("\n## Phone apps\n", 1)[1].split("\n## ", 1)[0]
    assert "in review" not in phone_apps and "not on the App Store" not in phone_apps


def test_scan_reports_planted_claims(tmp_path: Path) -> None:
    public = tmp_path / "web" / "public"
    public.mkdir(parents=True)
    (public / "download.txt").write_text(
        "Android (APK)\nGet it on Google Play\nGOOGLE PLAY\n"
        "Play Store\nplay console\nget IT on Play\nget it on your phone\n",
        encoding="utf-8",
    )
    (public / "asset.bin").write_bytes(b"\x00Get it on Google Play")

    scanned, hits = _scan(tmp_path)

    assert hits == [
        "web/public/download.txt:2: Get it on Google Play",
        "web/public/download.txt:3: GOOGLE PLAY",
        "web/public/download.txt:4: Play Store",
        "web/public/download.txt:5: play console",
        "web/public/download.txt:6: get IT on Play",
    ]
    assert scanned == {"web/public/download.txt"}


def fact_sheet() -> Any:
    spec = importlib.util.spec_from_file_location(
        "write_fact_sheet", Path(__file__).resolve().parents[1] / "scripts" / "write_fact_sheet.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_app_store_release_is_the_newest_read_back(tmp_path: Path) -> None:
    """The newest read-back (by version), the newest recorded approval (by build) and the public
    release come from three different records, and each names its own version."""
    sheet = fact_sheet()
    assert sheet.app_store_readback() == ("1.6", "15", "December 10, 2026")
    assert sheet.app_store_approval() == ("1.6", "15", "December 10, 2026")
    assert sheet.public_app_store_release() == ("1.6", "15", "December 10, 2026")
    (tmp_path / "docs").mkdir()
    page = (ROOT / "docs" / "mobile.md").read_text(encoding="utf-8")
    planted = page + (
        "\nApple approved build 13 on December 7, 2026.\n"
        "App Store Connect read back on December 7, 2026 at 09:00 EST: App Store version 1.4,"
        " with build 13 attached.\n"
        "Version 1.4 (build 13) was released on December 7, 2026.\n"
    )
    (tmp_path / "docs" / "mobile.md").write_text(planted, encoding="utf-8")
    # A later line for an older version or build replaces nothing.
    assert sheet.app_store_readback(tmp_path) == ("1.6", "15", "December 10, 2026")
    assert sheet.app_store_approval(tmp_path) == ("1.6", "15", "December 10, 2026")
    assert sheet.public_app_store_release(tmp_path) == ("1.6", "15", "December 10, 2026")
    # Apple's lookup is a check: once it names the released version, its date must agree.
    seen = "showed version 1.5 with `currentVersionReleaseDate` `2026-12-09T14:57:52Z`"
    assert page.count(seen) == 1
    agrees = page.replace(
        seen, "showed version 1.6 with `currentVersionReleaseDate` `2026-12-10T21:26:00Z`"
    )
    (tmp_path / "docs" / "mobile.md").write_text(agrees, encoding="utf-8")
    assert sheet.public_app_store_release(tmp_path) == ("1.6", "15", "December 10, 2026")
    differs = page.replace(
        seen, "showed version 1.6 with `currentVersionReleaseDate` `2026-12-12T15:00:00Z`"
    )
    (tmp_path / "docs" / "mobile.md").write_text(differs, encoding="utf-8")
    with pytest.raises(ValueError, match=r"lookup dates 1\.6"):
        sheet.public_app_store_release(tmp_path)
