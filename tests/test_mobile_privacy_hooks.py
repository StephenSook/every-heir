"""The phones' app-switcher privacy is wired into the app, not only into a test.

The iPhone unit test drives SnapshotPrivacyCover on a window of its own, so it would stay green
if the cover were taken out of EveryHeirApp. These checks read the app sources: the root scene
attaches the cover, the Android activity turns off its recents screenshot, and nothing sets
FLAG_SECURE, which would also block the screenshots and screen recording the store and the film
need.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IOS_APP = ROOT / "ios/EveryHeir/App/EveryHeirApp.swift"
ANDROID_ACTIVITY = ROOT / "android/app/src/main/kotlin/com/stephensookra/everyheir/MainActivity.kt"

COVER = re.compile(r"^\s*\.background\(SnapshotPrivacyCover\(\)\)\s*$", re.M)
RECENTS = re.compile(r"^\s*setRecentsScreenshotEnabled\(false\)\s*$", re.M)


def code(text: str) -> str:
    """The source with // comments removed, so a commented-out hook does not count."""
    return re.sub(r"//[^\n]*", "", text)


def test_the_iphone_app_attaches_the_snapshot_cover() -> None:
    assert len(COVER.findall(code(IOS_APP.read_text()))) == 1


def test_the_android_activity_turns_off_its_recents_screenshot() -> None:
    assert len(RECENTS.findall(code(ANDROID_ACTIVITY.read_text()))) == 1


def test_no_phone_source_sets_flag_secure() -> None:
    sources = [
        *ROOT.glob("android/app/src/main/**/*.kt"),
        *ROOT.glob("android/app/src/main/**/*.xml"),
    ]
    assert sources, "no Android sources found"
    assert [str(p.relative_to(ROOT)) for p in sources if "FLAG_SECURE" in p.read_text()] == []


def test_a_removed_or_commented_hook_is_caught() -> None:
    """Control: the same checks reject the app source with the hook taken out or commented."""
    app = IOS_APP.read_text()
    assert len(COVER.findall(code(app.replace(".background(SnapshotPrivacyCover())", "")))) == 0
    commented = app.replace(
        ".background(SnapshotPrivacyCover())", "// .background(SnapshotPrivacyCover())"
    )
    assert len(COVER.findall(code(commented))) == 0
    activity = ANDROID_ACTIVITY.read_text()
    assert (
        len(RECENTS.findall(code(activity.replace("setRecentsScreenshotEnabled(false)", "")))) == 0
    )
