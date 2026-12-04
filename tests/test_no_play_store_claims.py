"""Check how the judge pages describe the Android app."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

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
    # Until the repository goes public it isn't published; the flip adds the release link.
    assert re.search(r"\bAndroid app\b.*\bThe Android APK is not published yet\.", phone_apps), (
        "The phone apps paragraph must say where the Android APK stands."
    )
    # Only what has a record: the 1.1 approval and the live listing, read back in docs/mobile.md.
    assert "Apple approved version 1.1 on December 4, 2026." in phone_apps
    assert "It's on the [App Store](https://apps.apple.com/us/app/id6841860270)." in phone_apps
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
