"""Prepare store releases against an in-memory App Store Connect test fixture."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from contextlib import nullcontext
from copy import deepcopy
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any
from urllib.request import Request

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = "/v1/apps/test-app"
AVAILABILITY = f"{APP}/appAvailabilityV2"
AVAILABILITY_ROWS = "/v2/appAvailabilities/test-availability/territoryAvailabilities"
VERSION_LOCALE = "/v1/appStoreVersionLocalizations/test-en-1.1"
TARGET_SET = "/v1/appScreenshotSets/test-set-1.1"
TARGET_SHOTS = f"{TARGET_SET}/appScreenshots"
SHOT_RESOURCE = "/v1/appScreenshots/"
FIXTURE_OLD_CHECKSUM = hashlib.md5(
    b"test fixture old screenshot", usedforsecurity=False
).hexdigest()
BUILD = {
    "type": "builds",
    "id": "test-build-8",
    "attributes": {
        "version": "8",
        "processingState": "VALID",
        "expired": False,
        "usesNonExemptEncryption": False,
    },
}
CONTACT = {
    "contactFirstName": "FixtureFirstName",
    "contactLastName": "FixtureLastName",
    "contactPhone": "+1-test-contact-phone",
    "contactEmail": "test-contact@example.invalid",
}
TOKEN = "test-fixture-api-token"
Body = dict[str, Any]


def item(kind: str, item_id: str, **attributes: Any) -> Body:
    return {"type": kind, "id": item_id, "attributes": attributes}


class StoreFixture:
    def __init__(self, listing: Body) -> None:
        self.listing = listing
        paths = [ROOT / shot["file"] for shot in listing["screenshots"]]
        self.screenshot_files = {path.name: path.read_bytes() for path in paths}
        self.checksums = {
            name: hashlib.md5(data, usedforsecurity=False).hexdigest()
            for name, data in self.screenshot_files.items()
        }
        self.uploads: dict[str, bytes] = {}
        self.calls: list[tuple[str, str, Body | None]] = []
        self.versions: list[Body] = []
        self.review_error: Body | None = None
        self.delete_error: Body | None = None
        self.territories = [item("territories", code) for code in ("CAN", "CHN", "USA")]
        app_locale = item("appInfoLocalizations", "test-app-en", locale="en-US")
        self.reads: dict[str, Body | None] = {
            f"{APP}/appStoreVersions": {"data": self.versions},
            f"{APP}/appInfos": {
                "data": [item("appInfos", "test-info", state="PREPARE_FOR_SUBMISSION")]
            },
            "/v1/appInfos/test-info/appInfoLocalizations": {"data": [app_locale]},
            "/v1/appInfoLocalizations/test-app-en": {"data": app_locale},
            "/v1/appInfos/test-info/primaryCategory": {
                "data": item("appCategories", listing["primary_category"])
            },
            "/v1/appInfos/test-info/secondaryCategory": {
                "data": item("appCategories", listing["secondary_category"])
            },
            "/v1/appInfos/test-info/ageRatingDeclaration": None,
            f"{APP}/betaAppReviewDetail": {
                "data": item("betaAppReviewDetails", "test-beta", **CONTACT)
            },
            f"{APP}/appPriceSchedule": {"data": item("appPriceSchedules", "test-price")},
            "/v1/appPriceSchedules/test-price/baseTerritory": {"data": self.territories[2]},
            "/v1/appPriceSchedules/test-price/manualPrices": {
                "data": [{"relationships": {"appPricePoint": {"data": {"id": "test-free"}}}}],
                "included": [item("appPricePoints", "test-free", customerPrice="0.0")],
            },
            "/v1/territories": {"data": self.territories},
            AVAILABILITY: None,
        }

    @property
    def writes(self) -> list[tuple[str, str, Body | None]]:
        return [call for call in self.calls if call[0] != "GET"]

    def add_version(self, version: str, state: str) -> Body:
        version_id = f"test-version-{version}"
        loc_id = f"test-en-{version}"
        path = f"/v1/appStoreVersions/{version_id}"
        entry = item("appStoreVersions", version_id, versionString=version, appVersionState=state)
        locale = item("appStoreVersionLocalizations", loc_id, locale="en-US")
        self.versions.append(entry)
        self.reads[path] = {"data": entry}
        self.reads[f"{path}/appStoreVersionLocalizations"] = {"data": [locale]}
        self.reads[f"{path}/appStoreReviewDetail"] = None
        self.reads[f"{path}/build"] = None
        self.reads[f"/v1/appStoreVersionLocalizations/{loc_id}"] = {"data": locale}
        self.reads[f"/v1/appStoreVersionLocalizations/{loc_id}/appScreenshotSets"] = {
            "data": [
                item(
                    "appScreenshotSets",
                    f"test-set-{version}",
                    screenshotDisplayType="APP_IPHONE_67",
                )
            ]
        }
        self.reads[f"/v1/appScreenshotSets/test-set-{version}/appScreenshots"] = {
            "data": [
                item(
                    "appScreenshots",
                    f"test-shot-{version}-{index}",
                    fileName=name,
                    sourceFileChecksum=checksum,
                    assetDeliveryState={"state": "COMPLETE"},
                )
                for index, (name, checksum) in enumerate(self.checksums.items())
            ]
        }
        return entry

    def screenshots(self, path: str = TARGET_SHOTS) -> list[Body]:
        result = self.reads[path]
        assert result is not None
        rows: list[Body] = result["data"]
        return rows

    def open_upload(self, request: Request, *, timeout: int) -> nullcontext[SimpleNamespace]:
        prefix = "https://example.invalid/test-upload/"
        assert request.full_url.startswith(prefix), "A test tried to open a real HTTP connection"
        assert request.get_method() == "PUT"
        shot_id = request.full_url.removeprefix(prefix)
        stored = self.reads[f"{SHOT_RESOURCE}{shot_id}"]
        assert stored is not None
        name = stored["data"]["attributes"]["fileName"]
        data = request.data
        assert isinstance(data, bytes) and data == self.screenshot_files[name]
        self.uploads[shot_id] = data
        self.calls.append(("PUT", f"/test-upload/{shot_id}", None))
        return nullcontext(SimpleNamespace(status=200))

    def set_availability(self, *, new: bool = True, disabled: str = "", missing: str = "") -> None:
        self.reads[AVAILABILITY] = {
            "data": item("appAvailabilities", "test-availability", availableInNewTerritories=new)
        }
        self.reads[AVAILABILITY_ROWS] = {
            "data": [
                {
                    **item(
                        "territoryAvailabilities", f"test-av-{code}", available=code != disabled
                    ),
                    "relationships": {"territory": {"data": {"type": "territories", "id": code}}},
                }
                for code in ("CAN", "CHN", "USA")
                if code != missing
            ]
        }

    def call(self, method: str, path: str, body: Body | None = None) -> tuple[int, Body]:
        self.calls.append((method, path, deepcopy(body)))
        route, _, query = path.partition("?")
        if method == "GET":
            if route == "/v1/builds":
                assert query == (
                    "filter[app]=test-app&filter[version]=8&filter[preReleaseVersion.version]=1.1"
                )
                return 200, {"data": [deepcopy(BUILD)]}
            response = self.reads[route]
            return (404, {}) if response is None else (200, deepcopy(response))

        if method == "DELETE" and route.startswith(SHOT_RESOURCE):
            assert body is None
            if self.delete_error is not None:
                return 409, self.delete_error
            shot_id = route.removeprefix(SHOT_RESOURCE)
            for shot_path in self.reads:
                if shot_path.startswith("/v1/appScreenshotSets/") and shot_path.endswith(
                    "/appScreenshots"
                ):
                    rows = self.screenshots(shot_path)
                    for shot in rows:
                        if shot["id"] == shot_id:
                            rows.remove(shot)
                            return 204, {}
            pytest.fail(f"Unexpected fake screenshot delete: {path}")
        assert body is not None
        sent = body["data"]
        if method == "POST" and route == "/v1/appScreenshots":
            set_id = sent["relationships"]["appScreenshotSet"]["data"]["id"]
            attributes = sent["attributes"]
            shot_id = f"test-new-shot-{len(self.uploads)}"
            record = item(
                "appScreenshots",
                shot_id,
                **attributes,
                uploadOperations=[
                    {
                        "url": f"https://example.invalid/test-upload/{shot_id}",
                        "method": "PUT",
                        "offset": 0,
                        "length": attributes["fileSize"],
                    }
                ],
            )
            self.screenshots(f"/v1/appScreenshotSets/{set_id}/appScreenshots").append(record)
            self.reads[f"{SHOT_RESOURCE}{shot_id}"] = {"data": record}
            return 201, {"data": deepcopy(record)}
        if method == "PATCH" and route.startswith(SHOT_RESOURCE):
            stored_shot = self.reads[route]
            assert stored_shot is not None
            shot = stored_shot["data"]
            data = self.uploads[shot["id"]]
            assert sent["attributes"] == {
                "uploaded": True,
                "sourceFileChecksum": hashlib.md5(data, usedforsecurity=False).hexdigest(),
            }
            shot["attributes"].update(sent["attributes"], assetDeliveryState={"state": "COMPLETE"})
            return 200, deepcopy(stored_shot)
        if method == "PATCH" and route.endswith("/relationships/appScreenshots"):
            rows = self.screenshots(route.replace("/relationships/", "/"))
            by_id = {row["id"]: row for row in rows}
            assert set(by_id) == {row["id"] for row in sent}
            rows[:] = [by_id[row["id"]] for row in sent]
            return 204, {}
        if method == "POST" and route == "/v1/appStoreVersions":
            assert sent["type"] == "appStoreVersions"
            assert sent["attributes"]["platform"] == "IOS"
            assert sent["relationships"]["app"]["data"] == {"type": "apps", "id": "test-app"}
            version = self.add_version(
                sent["attributes"]["versionString"], "PREPARE_FOR_SUBMISSION"
            )
            return 201, {"data": deepcopy(version)}
        if method == "POST" and route == "/v1/appStoreReviewDetails":
            if self.review_error:
                return 422, self.review_error
            detail = item("appStoreReviewDetails", "test-review", **sent["attributes"])
            result = {"data": detail}
            version_id = sent["relationships"]["appStoreVersion"]["data"]["id"]
            self.reads[f"/v1/appStoreVersions/{version_id}/appStoreReviewDetail"] = result
            self.reads["/v1/appStoreReviewDetails/test-review"] = result
            return 201, deepcopy(result)
        if method == "POST" and route == "/v2/appAvailabilities":
            assert sent["attributes"]["availableInNewTerritories"] is True
            assert {
                row["relationships"]["territory"]["data"]["id"] for row in body["included"]
            } == {str(t["id"]) for t in self.territories}
            assert all(row["attributes"]["available"] is True for row in body["included"])
            self.set_availability()
            result_availability = self.reads[AVAILABILITY]
            assert result_availability is not None
            return 201, deepcopy(result_availability)
        if method == "PATCH" and route.endswith("/relationships/build"):
            assert sent["id"] == BUILD["id"]
            self.reads[route.replace("/relationships/build", "/build")] = {"data": BUILD}
            return 204, {}
        if method == "PATCH" and route in self.reads:
            stored = self.reads[route]
            assert stored is not None and stored["data"]["id"] == sent["id"]
            stored["data"]["attributes"].update(sent["attributes"])
            return 200, deepcopy(stored)
        pytest.fail(f"Unexpected fake API call: {method} {path}")


@pytest.fixture
def release(monkeypatch: pytest.MonkeyPatch) -> tuple[ModuleType, StoreFixture]:
    auth = ModuleType("asc_status")
    auth.__dict__.update(APP_ID="test-app", API="https://example.invalid", token=lambda: TOKEN)
    monkeypatch.setitem(sys.modules, "asc_status", auth)
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location(
        "asc_version", ROOT / "ios/scripts/asc_version.py"
    )
    assert spec and spec.loader
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    listing = json.loads(script.check_listing.LISTING.read_text(encoding="utf-8"))
    store = StoreFixture(listing)

    monkeypatch.setattr(script.urllib.request, "urlopen", store.open_upload)
    monkeypatch.setattr(script, "call", store.call)
    return script, store


@pytest.mark.parametrize("has_draft", [False, True], ids=["create-draft", "reuse-draft"])
def test_prepare_update(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str], has_draft: bool
) -> None:
    script, store = release
    previous = deepcopy(store.add_version("1.0", "WAITING_FOR_REVIEW"))
    if has_draft:
        store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
    store.set_availability()

    assert script.main(["asc_version.py", "test-key", "prepare", "8"]) == 0
    assert store.versions[0] == previous
    assert len(store.versions) == 2
    assert store.versions[1]["attributes"]["versionString"] == "1.1"
    assert store.versions[1]["attributes"]["appVersionState"] == "PREPARE_FOR_SUBMISSION"
    assert sum(path == "/v1/appStoreVersions" for _, path, _ in store.writes) == int(not has_draft)
    if not has_draft:
        assert ("GET", "/v1/appStoreVersions/test-version-1.1", None) in store.calls
    want = "\n\n".join(
        " ".join(sentence["text"] for sentence in p) for p in store.listing["whats_new"]
    )
    patch = next(body for _, path, body in store.writes if path == VERSION_LOCALE)
    assert patch is not None and patch["data"]["attributes"]["whatsNew"] == want
    assert ("GET", VERSION_LOCALE, None) in store.calls
    assert "ok availability already set" in capsys.readouterr().out
    assert all(
        "test-version-1.0" not in path and path != "/v2/appAvailabilities"
        for _, path, _ in store.writes
    )


def test_china_mainland_may_stay_off(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    """China mainland is off in App Store Connect (its Security Assessment and AIGC answers are
    missing), so that one territory may be unavailable. Any other territory off still stops it."""
    script, store = release
    store.add_version("1.0", "WAITING_FOR_REVIEW")
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
    store.set_availability(disabled="CHN")

    assert script.main(["asc_version.py", "test-key", "prepare", "8"]) == 0
    out = capsys.readouterr().out
    assert "ok availability already set" in out
    assert "CHN" in out
    assert all(path != "/v2/appAvailabilities" for _, path, _ in store.writes)


@pytest.mark.parametrize(
    ("new", "disabled", "missing", "difference"),
    [
        (False, "", "", "availableInNewTerritories"),
        (True, "CAN", "", "CAN"),
        (True, "", "CAN", "CAN"),
    ],
    ids=["new-territories-off", "territory-off", "territory-missing"],
)
def test_availability_difference_prevents_all_writes(
    release: tuple[ModuleType, StoreFixture],
    capsys: pytest.CaptureFixture[str],
    new: bool,
    disabled: str,
    missing: str,
    difference: str,
) -> None:
    script, store = release
    store.add_version("1.0", "WAITING_FOR_REVIEW")
    if not missing:
        store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
    store.set_availability(new=new, disabled=disabled, missing=missing)

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8"])
    assert stopped.value.code == 1
    assert store.writes == []
    assert difference in capsys.readouterr().out


@pytest.mark.parametrize("state", ["WAITING_FOR_REVIEW", "IN_REVIEW", "READY_FOR_SALE"])
def test_locked_target_is_untouched(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str], state: str
) -> None:
    script, store = release
    store.add_version("1.1", state)
    store.set_availability()

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8"])
    assert stopped.value.code == 1
    assert store.writes == []
    assert state in capsys.readouterr().out


@pytest.mark.parametrize("has_draft", [False, True], ids=["plan-new-draft", "plan-existing-draft"])
def test_dry_run_reads_and_plans_without_writing(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str], has_draft: bool
) -> None:
    script, store = release
    store.add_version("1.0", "WAITING_FOR_REVIEW")
    if has_draft:
        store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
        store.reads[f"{VERSION_LOCALE}/appScreenshotSets"] = {"data": []}
    store.set_availability()

    assert script.main(["asc_version.py", "test-key", "prepare", "8", "--dry-run"]) == 0
    captured = capsys.readouterr()
    out = captured.out + captured.err
    assert store.calls and store.writes == []
    assert any(path.startswith("/v1/builds?") for _, path, _ in store.calls)
    assert any(path.startswith(AVAILABILITY_ROWS) for _, path, _ in store.calls)
    assert ("POST /v1/appStoreVersions " in out) != has_draft
    assert "PATCH /v1/appStoreVersionLocalizations/" in out and "whatsNew" in out
    assert "POST /v1/appStoreReviewDetails" in out and "contactEmail" in out
    assert "POST /v1/appScreenshotSets" in out
    assert "POST /v1/appScreenshots" in out
    assert out.count("PUT <signed screenshot upload path>") == len(store.listing["screenshots"])
    assert "/relationships/appScreenshots" in out
    assert "/relationships/build" in out
    assert all(secret not in out for secret in (*CONTACT.values(), TOKEN))


@pytest.mark.parametrize(
    ("mismatch", "reason"),
    [
        ("checksum", "file contents"),
        ("missing checksum", "file contents"),
        ("name", "file names or order"),
        ("order", "file names or order"),
        ("state", "unfinished uploads"),
    ],
)
def test_mismatched_screenshots_refuse_before_writing(
    release: tuple[ModuleType, StoreFixture],
    capsys: pytest.CaptureFixture[str],
    mismatch: str,
    reason: str,
) -> None:
    script, store = release
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
    rows = store.screenshots()
    attributes = rows[0]["attributes"]
    if mismatch == "checksum":
        attributes["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM
    elif mismatch == "missing checksum":
        del attributes["sourceFileChecksum"]
    elif mismatch == "name":
        attributes["fileName"] = "test-fixture-old.png"
    elif mismatch == "order":
        rows.reverse()
    else:
        attributes["assetDeliveryState"]["state"] = "UPLOAD_COMPLETE"

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8"])
    assert stopped.value.code == 1
    assert store.writes == []
    out = capsys.readouterr().out
    failures = [line for line in out.splitlines() if line.startswith("FAIL")]
    assert len(failures) == 1
    assert reason in failures[0] and "--replace-screenshots" in failures[0]
    assert "already uploaded" not in out
    assert all(value not in out for value in (FIXTURE_OLD_CHECKSUM, *store.checksums.values()))


def test_stale_screenshots_refuse_before_creating_draft(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.0", "READY_FOR_SALE")
    previous = store.screenshots("/v1/appScreenshotSets/test-set-1.0/appScreenshots")
    previous[0]["attributes"]["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8"])
    assert stopped.value.code == 1
    assert store.writes == []
    assert "file contents" in capsys.readouterr().out


@pytest.fixture
def stale_draft(release: tuple[ModuleType, StoreFixture]) -> tuple[ModuleType, StoreFixture]:
    script, store = release
    store.add_version("1.0", "READY_FOR_SALE")
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
    store.screenshots()[0]["attributes"]["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM
    return script, store


def test_replace_screenshots_updates_only_the_target_set(
    stale_draft: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = stale_draft
    other_locale = "/v1/appStoreVersionLocalizations/test-fr-1.1"
    localizations = store.reads[
        "/v1/appStoreVersions/test-version-1.1/appStoreVersionLocalizations"
    ]
    assert localizations is not None
    localizations["data"].insert(
        0, item("appStoreVersionLocalizations", "test-fr-1.1", locale="fr")
    )
    other_paths = ["/v1/appScreenshotSets/test-set-1.0/appScreenshots"]
    for loc, set_id, display in (
        (VERSION_LOCALE, "test-ipad", "APP_IPAD_PRO_3GEN_129"),
        (other_locale, "test-fr-iphone", "APP_IPHONE_67"),
    ):
        sets = store.reads.setdefault(f"{loc}/appScreenshotSets", {"data": []})
        assert sets is not None
        sets["data"].insert(0, item("appScreenshotSets", set_id, screenshotDisplayType=display))
        path = f"/v1/appScreenshotSets/{set_id}/appScreenshots"
        store.reads[path] = {
            "data": [
                item(
                    "appScreenshots",
                    f"test-shot-{set_id}",
                    fileName="test-fixture-other.png",
                    sourceFileChecksum=FIXTURE_OLD_CHECKSUM,
                    assetDeliveryState={"state": "COMPLETE"},
                )
            ]
        }
        other_paths.append(path)
    untouched = {path: deepcopy(store.screenshots(path)) for path in other_paths}
    old_ids = [row["id"] for row in store.screenshots()]

    assert script.main(["asc_version.py", "test-key", "prepare", "8", "--replace-screenshots"]) == 0

    shot_writes = [
        (method, path)
        for method, path, _ in store.writes
        if "appScreenshots" in path or method == "PUT"
    ]
    new_ids = [row["id"] for row in store.screenshots()]
    order_path = f"{TARGET_SET}/relationships/appScreenshots"
    assert shot_writes == [
        *(("DELETE", f"{SHOT_RESOURCE}{shot_id}") for shot_id in old_ids),
        *(
            write
            for shot_id in new_ids
            for write in (
                ("POST", "/v1/appScreenshots"),
                ("PUT", f"/test-upload/{shot_id}"),
                ("PATCH", f"{SHOT_RESOURCE}{shot_id}"),
            )
        ),
        ("PATCH", order_path),
    ]
    assert [row["attributes"]["fileName"] for row in store.screenshots()] == list(store.checksums)
    assert list(store.uploads.values()) == list(store.screenshot_files.values())
    assert all(store.screenshots(path) == rows for path, rows in untouched.items())
    assert all(("GET", f"{SHOT_RESOURCE}{shot_id}", None) in store.calls for shot_id in new_ids)
    assert "read back in listing order" in capsys.readouterr().out


@pytest.mark.parametrize(
    "options", [("--replace-screenshots", "--dry-run"), ("--dry-run", "--replace-screenshots")]
)
def test_dry_run_plans_screenshot_replacement_without_writing(
    stale_draft: tuple[ModuleType, StoreFixture],
    capsys: pytest.CaptureFixture[str],
    options: tuple[str, str],
) -> None:
    script, store = stale_draft
    old_ids = [row["id"] for row in store.screenshots()]

    assert script.main(["asc_version.py", "test-key", "prepare", "8", *options]) == 0
    assert store.writes == []
    out = capsys.readouterr().out
    assert [line.split()[2] for line in out.splitlines() if line.startswith("dry-run DELETE ")] == [
        f"{SHOT_RESOURCE}{shot_id}" for shot_id in old_ids
    ]
    assert [line for line in out.splitlines() if line.startswith("dry-run upload ")] == [
        f"dry-run upload {name}" for name in store.checksums
    ]
    assert f"dry-run PATCH {TARGET_SET}/relationships/appScreenshots" in out
    assert all(value not in out for value in (FIXTURE_OLD_CHECKSUM, *store.checksums.values()))


def test_dry_run_uses_future_ids_for_copied_screenshots(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.0", "READY_FOR_SALE")
    previous = store.screenshots("/v1/appScreenshotSets/test-set-1.0/appScreenshots")
    previous[0]["attributes"]["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM

    assert (
        script.main(
            ["asc_version.py", "test-key", "prepare", "8", "--replace-screenshots", "--dry-run"]
        )
        == 0
    )
    assert store.writes == []
    out = capsys.readouterr().out
    assert [line.split()[2] for line in out.splitlines() if line.startswith("dry-run DELETE ")] == [
        f"{SHOT_RESOURCE}<copied-screenshot-{index}>" for index in range(1, len(previous) + 1)
    ]
    assert all(f"dry-run upload {name}" in out for name in store.checksums)


def test_delete_failure_stops_replacement_and_hides_checksum(
    stale_draft: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = stale_draft
    store.delete_error = {"errors": [{"code": "TEST_ERROR", "detail": FIXTURE_OLD_CHECKSUM}]}
    old_ids = [row["id"] for row in store.screenshots()]

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8", "--replace-screenshots"])
    assert stopped.value.code == 1
    assert [(method, path) for method, path, _ in store.writes if "appScreenshots" in path] == [
        ("DELETE", f"{SHOT_RESOURCE}{old_ids[0]}")
    ]
    assert [row["id"] for row in store.screenshots()] == old_ids
    out = capsys.readouterr().out
    assert "HTTP 409" in out and "TEST_ERROR" in out
    assert FIXTURE_OLD_CHECKSUM not in out


def test_current_screenshots_need_no_writes(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")

    script.screenshots("test-en-1.1", store.listing, dry_run=False)
    assert store.writes == []
    out = capsys.readouterr().out
    assert "already uploaded" in out
    assert all(value not in out for value in store.checksums.values())


def test_first_release_omits_whats_new(release: tuple[ModuleType, StoreFixture]) -> None:
    script, store = release
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")

    assert script.main(["asc_version.py", "test-key", "prepare", "8"]) == 0
    text = next(body for _, path, body in store.writes if path == VERSION_LOCALE)
    assert text is not None and "whatsNew" not in text["data"]["attributes"]
    assert any(path == "/v2/appAvailabilities" for _, path, _ in store.writes)


def test_secrets_are_masked_on_api_error(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
    script.TOKENS.add(TOKEN)
    store.review_error = {
        "errors": [{"code": "TEST_ERROR", "detail": " ".join((*CONTACT.values(), TOKEN))}],
    }

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8"])
    assert stopped.value.code == 1
    captured = capsys.readouterr()
    out = captured.out + captured.err
    assert out.count("<contact>") == len(CONTACT)
    assert "<token>" in out
    assert all(secret not in out for secret in (*CONTACT.values(), TOKEN))
