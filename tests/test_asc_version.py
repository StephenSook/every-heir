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
        # An app info App Store Connect adds when a version is created, when a test models that.
        self.app_info_on_new_version: Body | None = None
        # The builds query the script must send: build 8 of version 1.1 unless a test says other.
        self.builds_query = (
            "filter[app]=test-app&filter[version]=8&filter[preReleaseVersion.version]=1.1"
        )
        paths = [ROOT / shot["file"] for shot in listing["screenshots"]]
        self.screenshot_files = {path.name: path.read_bytes() for path in paths}
        self.checksums = {
            name: hashlib.md5(data, usedforsecurity=False).hexdigest()
            for name, data in self.screenshot_files.items()
        }
        self.uploads: dict[str, bytes] = {}
        self.calls: list[tuple[str, str, Body | None]] = []
        self.versions: list[Body] = []
        self.builds = [deepcopy(BUILD)]
        self.review_error: Body | None = None
        self.delete_error: Body | None = None
        # A cancelled submission returns its version to DEVELOPER_REJECTED unless this is set.
        self.stuck_in_review = False
        self.submission_items: list[Body] = []
        self.submission_apps: dict[str, str] = {}
        self.items_by_submission: dict[str, list[str]] = {}
        # Failure injection for the release-tool tests.
        self.reserve_error: Body | None = None
        self.order_error: Body | None = None
        self.wrong_checksum = False
        self.item_version_override: str | None = None
        self.get_errors: dict[str, int] = {}
        self.after_write: Any = None
        self.after_get: Any = None
        self.territories = [item("territories", code) for code in ("CAN", "CHN", "USA")]
        app_locale = item("appInfoLocalizations", "test-app-en", locale="en-US")
        self.reads: dict[str, Body | None] = {
            f"{APP}/appStoreVersions": {"data": self.versions},
            "/v1/builds/test-build-8/preReleaseVersion": {
                "data": item("preReleaseVersions", "test-train-1.1", version="1.1", platform="IOS")
            },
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

    def add_submission(
        self,
        submission_id: str,
        state: str,
        *,
        app: str = "test-app",
        platform: str = "IOS",
        versions: tuple[str, ...] = ("test-version-1.1",),
    ) -> None:
        self.reads[f"/v1/reviewSubmissions/{submission_id}"] = {
            "data": item("reviewSubmissions", submission_id, state=state, platform=platform)
        }
        self.submission_apps[submission_id] = app
        self.items_by_submission[submission_id] = list(versions)

    def set_app_info_state(self, state: str) -> None:
        infos = self.reads[f"{APP}/appInfos"]
        assert infos is not None
        infos["data"][0]["attributes"]["state"] = state

    def set_version_states(self, before: str, after: str) -> None:
        for version in self.versions:
            if version["attributes"]["appVersionState"] == before:
                version["attributes"]["appVersionState"] = after

    def submission_list(self, query: str) -> Body:
        wanted = dict(part.split("=", 1) for part in query.split("&") if part)
        rows = []
        for submission_id, app in self.submission_apps.items():
            stored = self.reads[f"/v1/reviewSubmissions/{submission_id}"]
            assert stored is not None
            row = stored["data"]
            attributes = row["attributes"]
            if wanted.get("filter[app]", app) != app:
                continue
            if wanted.get("filter[platform]", attributes["platform"]) != attributes["platform"]:
                continue
            if wanted.get("filter[state]", attributes["state"]) != attributes["state"]:
                continue
            rows.append(deepcopy(row))
        return {"data": rows}

    def submission_item_rows(self, submission_id: str) -> Body:
        return {
            "data": [
                {
                    "type": "reviewSubmissionItems",
                    "id": f"test-item-{index}",
                    "relationships": {
                        "appStoreVersion": {"data": {"type": "appStoreVersions", "id": version}}
                    },
                }
                for index, version in enumerate(self.items_by_submission[submission_id])
            ]
        }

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
        status, result = self.answer(method, path, body)
        hook = self.after_get if method == "GET" else self.after_write
        if hook is not None:
            hook(method, path.partition("?")[0])
        return status, result

    def answer(self, method: str, path: str, body: Body | None) -> tuple[int, Body]:
        self.calls.append((method, path, deepcopy(body)))
        route, _, query = path.partition("?")
        if method == "GET":
            if route in self.get_errors:
                return self.get_errors[route], {"errors": [{"detail": "test fixture outage"}]}
            if route == "/v1/reviewSubmissions":
                return 200, self.submission_list(query)
            if route.startswith("/v1/reviewSubmissions/") and route.endswith("/items"):
                return 200, self.submission_item_rows(route.split("/")[3])
            if route == "/v1/builds":
                assert query == self.builds_query
                return 200, {"data": deepcopy(self.builds)}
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
            if self.reserve_error is not None:
                return 409, self.reserve_error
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
            if self.wrong_checksum:
                shot["attributes"]["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM
            return 200, deepcopy(stored_shot)
        if method == "PATCH" and route.endswith("/relationships/appScreenshots"):
            if self.order_error is not None:
                return 409, self.order_error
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
            if self.app_info_on_new_version is not None:
                infos = self.reads[f"{APP}/appInfos"]
                assert infos is not None
                infos["data"].append(deepcopy(self.app_info_on_new_version))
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
        if method == "PATCH" and route.startswith("/v1/reviewSubmissions/"):
            stored_submission = self.reads[route]
            assert stored_submission is not None
            submission = stored_submission["data"]
            assert sent["id"] == submission["id"]
            if sent["attributes"] == {"canceled": True}:
                submission["attributes"]["state"] = "CANCELING"
                if not self.stuck_in_review:
                    self.set_version_states("WAITING_FOR_REVIEW", "DEVELOPER_REJECTED")
                    self.set_app_info_state("DEVELOPER_REJECTED")
            elif sent["attributes"] == {"submitted": True}:
                assert self.items_by_submission[submission["id"]], "submitted with no item"
                submission["attributes"]["state"] = "WAITING_FOR_REVIEW"
                self.set_version_states("DEVELOPER_REJECTED", "WAITING_FOR_REVIEW")
                self.set_version_states("READY_FOR_REVIEW", "WAITING_FOR_REVIEW")
                self.set_version_states("PREPARE_FOR_SUBMISSION", "WAITING_FOR_REVIEW")
                # App Store Connect locks the submitted version's app info with it.
                infos = self.reads[f"{APP}/appInfos"]
                assert infos is not None
                for info in infos["data"]:
                    if info["attributes"].get("state") in (
                        None,
                        "PREPARE_FOR_SUBMISSION",
                        "DEVELOPER_REJECTED",
                    ):
                        info["attributes"]["state"] = "WAITING_FOR_REVIEW"
            else:
                pytest.fail(f"Unexpected review submission change: {sent['attributes']}")
            return 200, deepcopy(stored_submission)
        if method == "POST" and route == "/v1/reviewSubmissions":
            assert sent["attributes"] == {"platform": "IOS"}
            assert sent["relationships"]["app"]["data"] == {"type": "apps", "id": "test-app"}
            self.add_submission("test-submission-new", "READY_FOR_REVIEW", versions=())
            return 201, deepcopy(self.reads["/v1/reviewSubmissions/test-submission-new"] or {})
        if method == "POST" and route == "/v1/reviewSubmissionItems":
            relationships = sent["relationships"]
            submission_id = relationships["reviewSubmission"]["data"]["id"]
            version = relationships["appStoreVersion"]["data"]
            self.submission_items.append(version)
            added = self.item_version_override or version["id"]
            self.items_by_submission[submission_id].append(added)
            return 201, {"data": item("reviewSubmissionItems", "test-item")}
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
    # The fixture's App Store world is built around version 1.1 (1.0 before it), so the script
    # reads 1.1 here whatever version ios/project.yml ships next.
    monkeypatch.setattr(script, "marketing_version", lambda: "1.1")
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


def test_dry_run_without_a_path_still_requires_an_uploaded_build(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
    store.builds.clear()

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8", "--dry-run"])
    assert stopped.value.code == 1
    assert store.writes == []
    assert "FAIL want one build 1.1 (8), found 0" in capsys.readouterr().out


@pytest.fixture
def planned_writes(
    release: tuple[ModuleType, StoreFixture], monkeypatch: pytest.MonkeyPatch
) -> list[tuple[str, str, Body | None]]:
    script, _ = release
    write = script.write
    planned: list[tuple[str, str, Body | None]] = []

    def record(method: str, path: str, body: Body | None, *, dry_run: bool) -> None:
        assert dry_run
        planned.append((method, path, deepcopy(body)))
        write(method, path, body, dry_run=dry_run)

    monkeypatch.setattr(script, "write", record)
    return planned


def test_path_a_dry_run_plans_new_version_with_missing_build(
    release: tuple[ModuleType, StoreFixture],
    planned_writes: list[tuple[str, str, Body | None]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    script, store = release
    store.add_version("1.0", "PENDING_DEVELOPER_RELEASE")
    store.builds.clear()

    assert (
        script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "A", "--dry-run"]) == 0
    )
    assert store.writes == []
    out = capsys.readouterr().out
    assert (
        "needs first: release version 1.0 by hand (it is PENDING_DEVELOPER_RELEASE, "
        "a new version needs it READY_FOR_DISTRIBUTION)"
    ) in out.splitlines()
    assert (
        "plan: build 1.1 (8) is not uploaded yet, so its id is shown as <build 1.1 (8)>"
    ) in out.splitlines()
    assert "dry-run POST /v1/appStoreVersions " in out
    created = next(
        body
        for method, path, body in planned_writes
        if (method, path) == ("POST", "/v1/appStoreVersions")
    )
    assert created is not None and created["data"]["attributes"]["versionString"] == "1.1"
    assert planned_writes[-1] == (
        "PATCH",
        "/v1/appStoreVersions/<new-version>/relationships/build",
        {"data": {"type": "builds", "id": "<build 1.1 (8)>"}},
    )
    assert "whatsNew" in out


@pytest.mark.parametrize("release_path", ["A", "B"])
def test_a_path_dry_run_plans_past_a_locked_app_info(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str], release_path: str
) -> None:
    script, store = release
    store.add_version("1.0", "PENDING_DEVELOPER_RELEASE")
    store.builds.clear()
    store.reads[f"{APP}/appInfos"] = {
        "data": [item("appInfos", "test-info", state="PENDING_RELEASE")]
    }

    argv = ["asc_version.py", "test-key", "prepare", "8", "--path", release_path, "--dry-run"]
    if release_path == "B":
        argv.append("--replace-screenshots")
    assert script.main(argv) == 0
    assert store.writes == []
    out = capsys.readouterr().out
    assert (
        "plan: the app info is PENDING_RELEASE now. This plan assumes App Store Connect makes it "
        "editable after the step above, and plans against the current one."
    ) in out.splitlines()
    assert "dry-run complete. No writes made." in out


def test_path_b_edits_the_developer_rejected_app_info(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    """After a developer reject, App Store Connect reads the app info as DEVELOPER_REJECTED. Path B
    edits that app info, so a real run must not stop on it."""
    script, store = release
    store.add_version("1.0", "DEVELOPER_REJECTED")
    store.reads[f"{APP}/appInfos"] = {
        "data": [item("appInfos", "test-info", state="DEVELOPER_REJECTED")]
    }

    assert script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "B"]) == 0
    assert "want one editable app info" not in capsys.readouterr().out
    assert any(path == "/v1/appInfoLocalizations/test-app-en" for _, path, _ in store.writes)


def test_a_real_run_still_needs_an_editable_app_info(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.0", "WAITING_FOR_REVIEW")
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
    store.set_availability()
    store.reads[f"{APP}/appInfos"] = {
        "data": [item("appInfos", "test-info", state="PENDING_RELEASE")]
    }

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8"])
    assert stopped.value.code == 1
    assert store.writes == []
    assert "FAIL want one editable app info, found ['PENDING_RELEASE']" in capsys.readouterr().out


def test_path_a_prepares_the_update_after_the_latest_released_version(
    release: tuple[ModuleType, StoreFixture],
    planned_writes: list[tuple[str, str, Body | None]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Path A reads the version just before MARKETING_VERSION, not always 1.0: 1.2 follows a
    released 1.1."""
    script, store = release
    store.add_version("1.0", "READY_FOR_SALE")
    store.add_version("1.1", "READY_FOR_DISTRIBUTION")
    monkeypatch.setattr(script, "marketing_version", lambda: "1.2")
    store.builds_query = (
        "filter[app]=test-app&filter[version]=11&filter[preReleaseVersion.version]=1.2"
    )
    store.builds.clear()

    assert (
        script.main(["asc_version.py", "test-key", "prepare", "11", "--path", "A", "--dry-run"])
        == 0
    )
    assert store.writes == []
    created = next(
        body
        for method, path, body in planned_writes
        if (method, path) == ("POST", "/v1/appStoreVersions")
    )
    assert created is not None and created["data"]["attributes"]["versionString"] == "1.2"
    assert "plan: create iOS version 1.2" in capsys.readouterr().out.splitlines()


def test_path_a_reads_the_app_info_after_creating_the_version(
    release: tuple[ModuleType, StoreFixture],
) -> None:
    """App Store Connect makes a new version's editable app info only once the version exists,
    so path A creates the version first and then reads the app info."""
    script, store = release
    store.add_version("1.0", "READY_FOR_DISTRIBUTION")
    store.reads[f"{APP}/appInfos"] = {
        "data": [item("appInfos", "released-info", state="READY_FOR_DISTRIBUTION")]
    }
    store.app_info_on_new_version = item("appInfos", "test-info", state="PREPARE_FOR_SUBMISSION")

    assert script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "A"]) == 0
    assert store.writes[0][:2] == ("POST", "/v1/appStoreVersions")
    assert not any("released-info" in path for _, path, _ in store.calls)


def test_path_a_submit_reads_back_the_locked_app_info(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    """After the submit, the new version's app info is WAITING_FOR_REVIEW beside the live one,
    and the read-back reads that one instead of failing."""
    script, store = release
    store.add_version("1.0", "READY_FOR_DISTRIBUTION")
    store.reads[f"{APP}/appInfos"] = {
        "data": [item("appInfos", "released-info", state="READY_FOR_DISTRIBUTION")]
    }
    store.app_info_on_new_version = item("appInfos", "test-info", state="PREPARE_FOR_SUBMISSION")

    args = ["asc_version.py", "test-key", "prepare", "8", "--path", "A", "--submit"]
    assert script.main(args) == 0
    out = capsys.readouterr().out
    assert "submitted for review: test-submission-new is WAITING_FOR_REVIEW" in out
    assert "app info test-info: state WAITING_FOR_REVIEW" in out


@pytest.mark.parametrize(
    ("state", "info_state"),
    [
        ("WAITING_FOR_REVIEW", "WAITING_FOR_REVIEW"),
        ("IN_REVIEW", "IN_REVIEW"),
        ("PENDING_DEVELOPER_RELEASE", "PENDING_RELEASE"),
        ("REJECTED", "REJECTED"),
    ],
)
def test_survey_reads_a_version_in_review(
    release: tuple[ModuleType, StoreFixture],
    capsys: pytest.CaptureFixture[str],
    state: str,
    info_state: str,
) -> None:
    """survey only reads, so it reports a version while App Review has it, with the app info
    that goes with it rather than the live one."""
    script, store = release
    store.add_version("1.0", "READY_FOR_DISTRIBUTION")
    store.add_version("1.1", state)
    store.reads[f"{APP}/appInfos"] = {
        "data": [
            item("appInfos", "released-info", state="READY_FOR_DISTRIBUTION"),
            item("appInfos", "test-info", state=info_state),
        ]
    }

    assert script.main(["asc_version.py", "test-key", "survey"]) == 0
    assert store.writes == []
    out = capsys.readouterr().out
    assert f"version 1.1 (test-version-1.1): state {state}" in out
    assert f"app info test-info: state {info_state}" in out


def test_path_a_refuses_until_current_version_is_released(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.0", "PENDING_DEVELOPER_RELEASE")

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "A"])
    assert stopped.value.code == 1
    assert store.writes == []
    out = capsys.readouterr().out
    assert "PENDING_DEVELOPER_RELEASE" in out
    assert "Apple requires" in out and "READY_FOR_DISTRIBUTION" in out


def test_path_a_creates_update_after_release(release: tuple[ModuleType, StoreFixture]) -> None:
    script, store = release
    previous = deepcopy(store.add_version("1.0", "READY_FOR_DISTRIBUTION"))

    assert script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "A"]) == 0
    assert store.versions[0] == previous
    assert len(store.versions) == 2
    assert store.versions[1]["attributes"]["versionString"] == "1.1"
    assert store.writes[0][:2] == ("POST", "/v1/appStoreVersions")
    assert store.writes[-1] == (
        "PATCH",
        "/v1/appStoreVersions/test-version-1.1/relationships/build",
        {"data": {"type": "builds", "id": "test-build-8"}},
    )


def test_path_b_dry_run_plans_rename_without_whats_new(
    release: tuple[ModuleType, StoreFixture],
    planned_writes: list[tuple[str, str, Body | None]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    script, store = release
    store.add_version("1.0", "PENDING_DEVELOPER_RELEASE")
    store.builds.clear()

    assert (
        script.main(["asc_version.py", "test-key", "prepare", "8", "--dry-run", "--path", "B"]) == 0
    )
    assert store.writes == []
    out = capsys.readouterr().out
    assert "needs first: developer-reject version 1.0 by hand" in out.splitlines()
    assert "assumes" in out and "build 8 is 1.1" in out
    assert "dry-run PATCH /v1/appStoreVersions/test-version-1.0 attributes ['versionString']" in out
    assert "whatsNew" not in out
    assert planned_writes[0] == (
        "PATCH",
        "/v1/appStoreVersions/test-version-1.0",
        {"data": item("appStoreVersions", "test-version-1.0", versionString="1.1")},
    )
    # The rename and the build attach are the first two writes, so a refusal stops it early.
    assert planned_writes[1] == (
        "PATCH",
        "/v1/appStoreVersions/test-version-1.0/relationships/build",
        {"data": {"type": "builds", "id": "<build 1.1 (8)>"}},
    )
    assert "verify first after the manual step" in out


@pytest.mark.parametrize("state", ["PENDING_DEVELOPER_RELEASE", "PREPARE_FOR_SUBMISSION"])
def test_path_b_refuses_until_current_version_is_developer_rejected(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str], state: str
) -> None:
    script, store = release
    store.add_version("1.0", state)

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "B"])
    assert stopped.value.code == 1
    assert store.writes == []
    assert state in capsys.readouterr().out


def test_path_b_renames_rejected_version_before_attaching_build(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.0", "DEVELOPER_REJECTED")

    assert script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "B"]) == 0
    assert [(v["id"], v["attributes"]["versionString"]) for v in store.versions] == [
        ("test-version-1.0", "1.1")
    ]
    assert store.writes[0] == (
        "PATCH",
        "/v1/appStoreVersions/test-version-1.0",
        {"data": item("appStoreVersions", "test-version-1.0", versionString="1.1")},
    )
    assert store.writes[1] == (
        "PATCH",
        "/v1/appStoreVersions/test-version-1.0/relationships/build",
        {"data": {"type": "builds", "id": "test-build-8"}},
    )
    text = next(body for _, path, body in store.writes if path.endswith("/test-en-1.0"))
    assert text is not None and "whatsNew" not in text["data"]["attributes"]
    assert "read: build 8's train is 1.1, and this version is 1.0" in capsys.readouterr().out


def test_path_b_refuses_missing_build_before_rename(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.0", "DEVELOPER_REJECTED")
    store.builds.clear()

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "B"])
    assert stopped.value.code == 1
    assert store.writes == []
    assert "FAIL want one build 1.1 (8), found 0" in capsys.readouterr().out


def test_path_b_refuses_rename_when_target_version_exists(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.0", "DEVELOPER_REJECTED")
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "B"])
    assert stopped.value.code == 1
    assert store.writes == []
    assert "version 1.1 already exists" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("options", "version_id"),
    [
        ([], "test-version-1.1"),
        (["--path", "A"], "<new-version>"),
        (["--path", "B"], "test-version-1.0"),
    ],
)
def test_plan_submit_prints_requests_in_order(
    release: tuple[ModuleType, StoreFixture],
    planned_writes: list[tuple[str, str, Body | None]],
    capsys: pytest.CaptureFixture[str],
    options: list[str],
    version_id: str,
) -> None:
    script, store = release
    if options:
        store.add_version("1.0", "PENDING_DEVELOPER_RELEASE")
        store.builds.clear()
    else:
        store.add_version("1.1", "PREPARE_FOR_SUBMISSION")

    assert (
        script.main(
            ["asc_version.py", "test-key", "prepare", "8", *options, "--plan-submit", "--dry-run"]
        )
        == 0
    )
    assert store.writes == []
    out = capsys.readouterr().out
    assert [
        line
        for line in out.splitlines()
        if line.startswith(
            ("dry-run POST /v1/reviewSubmission", "dry-run PATCH /v1/reviewSubmissions")
        )
    ] == [
        "dry-run POST /v1/reviewSubmissions attributes ['platform']",
        "dry-run POST /v1/reviewSubmissionItems attributes []",
        "dry-run PATCH /v1/reviewSubmissions/<new-submission> attributes ['submitted']",
    ]
    assert out.index("/relationships/build") < out.index("POST /v1/reviewSubmissions")
    assert all(value not in out for value in (*CONTACT.values(), TOKEN, "test-key"))
    submit, add_version, send = [body for _, _, body in planned_writes[-3:]]
    assert submit == {
        "data": {
            "type": "reviewSubmissions",
            "attributes": {"platform": "IOS"},
            "relationships": {"app": {"data": {"type": "apps", "id": "test-app"}}},
        }
    }
    assert add_version == {
        "data": {
            "type": "reviewSubmissionItems",
            "relationships": {
                "reviewSubmission": {
                    "data": {"type": "reviewSubmissions", "id": "<new-submission>"}
                },
                "appStoreVersion": {"data": {"type": "appStoreVersions", "id": version_id}},
            },
        }
    }
    assert send == {"data": item("reviewSubmissions", "<new-submission>", submitted=True)}


def test_plan_submit_requires_dry_run_before_reading(
    release: tuple[ModuleType, StoreFixture],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    script, store = release
    monkeypatch.setattr(script.check_listing, "LISTING", tmp_path / "absent.json")

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8", "--plan-submit"])
    assert stopped.value.code == 1
    assert store.calls == []
    assert "--plan-submit requires --dry-run" in capsys.readouterr().out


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
    # The names match in order, so only the changed first file is replaced; the rest stay.
    assert new_ids[1:] == old_ids[1:]
    # The replacement is uploaded and confirmed before the old file is deleted.
    assert shot_writes == [
        ("POST", "/v1/appScreenshots"),
        ("PUT", f"/test-upload/{new_ids[0]}"),
        ("PATCH", f"{SHOT_RESOURCE}{new_ids[0]}"),
        ("DELETE", f"{SHOT_RESOURCE}{old_ids[0]}"),
        ("PATCH", order_path),
    ]
    assert [row["attributes"]["fileName"] for row in store.screenshots()] == list(store.checksums)
    first_name = next(iter(store.checksums))
    assert list(store.uploads.values()) == [store.screenshot_files[first_name]]
    assert all(store.screenshots(path) == rows for path, rows in untouched.items())
    assert ("GET", f"{SHOT_RESOURCE}{new_ids[0]}", None) in store.calls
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
        f"{SHOT_RESOURCE}{old_ids[0]}"
    ]
    assert [line for line in out.splitlines() if line.startswith("dry-run upload ")] == [
        f"dry-run upload {next(iter(store.checksums))}"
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
    shot_writes = [(method, path) for method, path, _ in store.writes if "appScreenshots" in path]
    # The replacement was confirmed first; the failed delete then stops the run.
    assert shot_writes[0] == ("POST", "/v1/appScreenshots")
    assert shot_writes[-1] == ("DELETE", f"{SHOT_RESOURCE}{old_ids[0]}")
    # No old screenshot was removed, so the set is never short.
    assert [row["id"] for row in store.screenshots()][:4] == old_ids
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


# Path B again: version 1.1 was renamed from 1.0 and is in review with an older build. The next
# build replaces it: cancel the submission first (its app info stays locked until then), then
# the build swap, then the text, notes and screenshots, each read back. Submitting is a separate
# run with --submit.
CANCEL = "--cancel-submission"
OLD_SUBMISSION = "test-submission-old"


@pytest.fixture
def in_review(release: tuple[ModuleType, StoreFixture]) -> tuple[ModuleType, StoreFixture]:
    script, store = release
    store.add_version("1.1", "WAITING_FOR_REVIEW")
    store.set_app_info_state("WAITING_FOR_REVIEW")
    store.add_submission(OLD_SUBMISSION, "WAITING_FOR_REVIEW")
    return script, store


def test_a_renamed_version_in_review_needs_its_submission_named(
    in_review: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = in_review

    with pytest.raises(SystemExit) as stopped:
        script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "B"])
    assert stopped.value.code == 1
    assert store.writes == []
    out = capsys.readouterr().out
    assert "version 1.1 is WAITING_FOR_REVIEW" in out and CANCEL in out


def test_cancel_is_the_first_write_and_the_build_swap_the_second(
    in_review: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = in_review
    args = ["asc_version.py", "test-key", "prepare", "8", "--path", "B", "--replace-screenshots"]

    assert script.main([*args, CANCEL, OLD_SUBMISSION]) == 0
    assert store.writes[0] == (
        "PATCH",
        f"/v1/reviewSubmissions/{OLD_SUBMISSION}",
        {"data": item("reviewSubmissions", OLD_SUBMISSION, canceled=True)},
    )
    assert store.writes[1] == (
        "PATCH",
        "/v1/appStoreVersions/test-version-1.1/relationships/build",
        {"data": {"type": "builds", "id": "test-build-8"}},
    )
    # A renamed version keeps its number: no rename, and no new review submission.
    assert not any(body and "versionString" in str(body) for _, _, body in store.writes)
    assert not any(path == "/v1/reviewSubmissions" for _, path, _ in store.writes)
    assert store.versions[0]["attributes"]["appVersionState"] == "DEVELOPER_REJECTED"
    out = capsys.readouterr().out
    assert f"ok   cancel {OLD_SUBMISSION}: version 1.1 is DEVELOPER_REJECTED" in out
    assert "submitted nothing" in out


def test_a_cancel_that_never_lands_stops_before_any_other_write(
    in_review: tuple[ModuleType, StoreFixture],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    script, store = in_review
    store.stuck_in_review = True
    monkeypatch.setattr(script, "CANCEL_POLLS", 3)
    monkeypatch.setattr(script.time, "sleep", lambda _seconds: None)

    with pytest.raises(SystemExit) as stopped:
        script.main(
            ["asc_version.py", "test-key", "prepare", "8", "--path", "B", CANCEL, OLD_SUBMISSION]
        )
    assert stopped.value.code == 1
    assert [path for _, path, _ in store.writes] == [f"/v1/reviewSubmissions/{OLD_SUBMISSION}"]
    assert "still WAITING_FOR_REVIEW after 3 reads" in capsys.readouterr().out


@pytest.mark.parametrize("state", ["COMPLETE", "UNRESOLVED_ISSUES"])
def test_only_a_waiting_submission_is_cancelled(
    in_review: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str], state: str
) -> None:
    script, store = in_review
    store.add_submission(OLD_SUBMISSION, state)

    with pytest.raises(SystemExit) as stopped:
        script.main(
            ["asc_version.py", "test-key", "prepare", "8", "--path", "B", CANCEL, OLD_SUBMISSION]
        )
    assert stopped.value.code == 1
    assert store.writes == []
    assert f"submission {OLD_SUBMISSION} is {state}" in capsys.readouterr().out


def test_a_dry_run_plans_the_cancel_then_the_build_swap(
    in_review: tuple[ModuleType, StoreFixture],
    planned_writes: list[tuple[str, str, Body | None]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    script, store = in_review
    args = ["asc_version.py", "test-key", "prepare", "8", "--path", "B", "--dry-run"]

    assert script.main([*args, CANCEL, OLD_SUBMISSION]) == 0
    assert store.writes == []
    assert planned_writes[0][1] == f"/v1/reviewSubmissions/{OLD_SUBMISSION}"
    assert planned_writes[1][1] == "/v1/appStoreVersions/test-version-1.1/relationships/build"
    out = capsys.readouterr().out
    assert "plan: wait until version 1.1 leaves WAITING_FOR_REVIEW" in out
    assert "dry-run complete. No writes made." in out


def test_submit_runs_after_every_read_back_and_leaves_release_manual(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.1", "DEVELOPER_REJECTED")
    store.set_app_info_state("DEVELOPER_REJECTED")

    assert (
        script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "B", "--submit"]) == 0
    )
    tail = [(method, path) for method, path, _ in store.writes[-3:]]
    assert tail == [
        ("POST", "/v1/reviewSubmissions"),
        ("POST", "/v1/reviewSubmissionItems"),
        ("PATCH", "/v1/reviewSubmissions/test-submission-new"),
    ]
    assert store.submission_items == [{"type": "appStoreVersions", "id": "test-version-1.1"}]
    version = store.versions[0]["attributes"]
    assert version["appVersionState"] == "WAITING_FOR_REVIEW"
    assert version["releaseType"] == "MANUAL"
    assert (
        "ok   submitted for review: test-submission-new is WAITING_FOR_REVIEW"
        in capsys.readouterr().out
    )


def test_submit_does_not_run_when_a_read_back_fails(
    release: tuple[ModuleType, StoreFixture],
) -> None:
    script, store = release
    store.add_version("1.1", "DEVELOPER_REJECTED")
    store.set_app_info_state("DEVELOPER_REJECTED")
    store.review_error = {"errors": [{"detail": "test fixture refusal"}]}

    with pytest.raises(SystemExit):
        script.main(["asc_version.py", "test-key", "prepare", "8", "--path", "B", "--submit"])
    assert not any(path == "/v1/reviewSubmissions" for _, path, _ in store.writes)


def test_submit_and_cancel_are_separate_runs(
    in_review: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = in_review
    args = ["asc_version.py", "test-key", "prepare", "8", "--path", "B", "--submit"]

    with pytest.raises(SystemExit) as stopped:
        script.main([*args, CANCEL, OLD_SUBMISSION])
    assert stopped.value.code == 1
    assert store.writes == []
    assert "--submit and --cancel-submission run separately" in capsys.readouterr().out


def test_replace_screenshots_keeps_matching_files_and_replaces_changed_ones(
    in_review: tuple[ModuleType, StoreFixture],
) -> None:
    script, store = in_review
    rows = store.screenshots()
    rows[0]["attributes"]["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM
    rows[3]["attributes"]["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM
    kept = [rows[1]["id"], rows[2]["id"]]
    replaced = [rows[0]["id"], rows[3]["id"]]
    args = ["asc_version.py", "test-key", "prepare", "8", "--path", "B", "--replace-screenshots"]

    assert script.main([*args, CANCEL, OLD_SUBMISSION]) == 0
    deleted = [
        path.removeprefix(SHOT_RESOURCE) for method, path, _ in store.writes if method == "DELETE"
    ]
    assert deleted == replaced
    names = list(store.checksums)
    assert list(store.uploads.values()) == [
        store.screenshot_files[names[0]],
        store.screenshot_files[names[3]],
    ]
    final = store.screenshots()
    assert [row["attributes"]["fileName"] for row in final] == names
    assert [row["id"] for row in final][1:3] == kept
    assert all(
        row["attributes"]["sourceFileChecksum"] == store.checksums[row["attributes"]["fileName"]]
        for row in final
    )


# Review of the path B release tool (one fix round): each test below failed before the fix.
CANCEL_RUN = ["asc_version.py", "test-key", "prepare", "8", "--path", "B", CANCEL, OLD_SUBMISSION]
SUBMIT_RUN = ["asc_version.py", "test-key", "prepare", "8", "--path", "B", "--submit"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"app": "test-other-app"}, "is not a WAITING_FOR_REVIEW IOS submission of this app"),
        ({"platform": "MAC_OS"}, "is not a WAITING_FOR_REVIEW IOS submission of this app"),
        ({"versions": ("test-version-other",)}, "holds ['test-version-other']"),
        ({"versions": ()}, "holds []"),
    ],
)
def test_cancel_refuses_a_submission_that_is_not_this_versions(
    in_review: tuple[ModuleType, StoreFixture],
    capsys: pytest.CaptureFixture[str],
    change: dict[str, Any],
    message: str,
) -> None:
    script, store = in_review
    store.add_submission(OLD_SUBMISSION, "WAITING_FOR_REVIEW", **change)

    with pytest.raises(SystemExit) as stopped:
        script.main(CANCEL_RUN)
    assert stopped.value.code == 1
    assert store.writes == []
    assert message in capsys.readouterr().out


def test_a_failed_reservation_leaves_the_old_screenshots_in_place(
    in_review: tuple[ModuleType, StoreFixture],
) -> None:
    script, store = in_review
    store.screenshots()[0]["attributes"]["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM
    before = [row["id"] for row in store.screenshots()]
    store.reserve_error = {"errors": [{"detail": "test fixture refusal"}]}

    with pytest.raises(SystemExit):
        script.main([*CANCEL_RUN, "--replace-screenshots"])
    assert not any(method == "DELETE" for method, _, _ in store.writes)
    assert [row["id"] for row in store.screenshots()] == before


def test_a_rerun_after_a_failed_reorder_keeps_every_current_screenshot(
    in_review: tuple[ModuleType, StoreFixture],
) -> None:
    script, store = in_review
    store.screenshots()[0]["attributes"]["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM
    store.order_error = {"errors": [{"detail": "test fixture refusal"}]}
    with pytest.raises(SystemExit):
        script.main([*CANCEL_RUN, "--replace-screenshots"])
    # The new first file is uploaded and complete; only the order is wrong.
    assert sorted(row["attributes"]["fileName"] for row in store.screenshots()) == sorted(
        store.checksums
    )

    store.order_error = None
    store.calls.clear()
    run = ["asc_version.py", "test-key", "prepare", "8", "--path", "B", "--replace-screenshots"]
    assert script.main(run) == 0
    shot_writes = [(m, p) for m, p, _ in store.writes if "appScreenshot" in p or m == "PUT"]
    assert shot_writes == [("PATCH", f"{TARGET_SET}/relationships/appScreenshots")]
    assert [row["attributes"]["fileName"] for row in store.screenshots()] == list(store.checksums)


def test_an_upload_whose_checksum_reads_back_wrong_stops_the_run(
    in_review: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = in_review
    store.screenshots()[0]["attributes"]["sourceFileChecksum"] = FIXTURE_OLD_CHECKSUM
    store.wrong_checksum = True

    with pytest.raises(SystemExit):
        script.main([*CANCEL_RUN, "--replace-screenshots"])
    assert "sourceFileChecksum reads back" in capsys.readouterr().out
    assert not any(method == "DELETE" for method, _, _ in store.writes)


def rejected(store: StoreFixture) -> None:
    store.add_version("1.1", "DEVELOPER_REJECTED")
    store.set_app_info_state("DEVELOPER_REJECTED")
    # The build swap already happened in the cancel run.
    store.reads["/v1/appStoreVersions/test-version-1.1/build"] = {"data": deepcopy(BUILD)}


def test_submit_reads_the_submissions_items_back_before_submitting(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    rejected(store)
    store.item_version_override = "test-version-other"

    with pytest.raises(SystemExit):
        script.main(SUBMIT_RUN)
    assert not any(body and "submitted" in str(body) for _, _, body in store.writes)
    assert "holds ['test-version-other']" in capsys.readouterr().out


def test_submit_refuses_when_release_is_no_longer_manual(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    rejected(store)

    def drift(method: str, route: str) -> None:
        if route.startswith("/v1/appStoreReviewDetails") and method in ("PATCH", "POST"):
            store.versions[0]["attributes"]["releaseType"] = "AFTER_APPROVAL"

    store.after_write = drift
    with pytest.raises(SystemExit):
        script.main(SUBMIT_RUN)
    assert not any(path == "/v1/reviewSubmissions" for _, path, _ in store.writes)
    assert "release is AFTER_APPROVAL, not MANUAL" in capsys.readouterr().out


def test_a_version_resubmitted_by_someone_else_stops_before_the_build_swap(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    rejected(store)

    def resubmitted(method: str, route: str) -> None:
        if route == f"{APP}/appInfos":
            store.versions[0]["attributes"]["appVersionState"] = "WAITING_FOR_REVIEW"

    store.after_get = resubmitted
    with pytest.raises(SystemExit):
        script.main(SUBMIT_RUN)
    assert store.writes == []
    assert "version 1.1 is now WAITING_FOR_REVIEW" in capsys.readouterr().out


def test_a_partial_submit_resumes_with_its_draft_submission(
    release: tuple[ModuleType, StoreFixture],
) -> None:
    script, store = release
    rejected(store)
    store.versions[0]["attributes"]["appVersionState"] = "READY_FOR_REVIEW"
    store.add_submission("test-submission-draft", "READY_FOR_REVIEW")

    assert script.main(SUBMIT_RUN) == 0
    assert not any(
        path in ("/v1/reviewSubmissions", "/v1/reviewSubmissionItems")
        for _, path, _ in store.writes
    )
    assert store.writes[-1][1] == "/v1/reviewSubmissions/test-submission-draft"
    assert store.versions[0]["attributes"]["appVersionState"] == "WAITING_FOR_REVIEW"


def test_an_empty_draft_submission_gets_the_version_added(
    release: tuple[ModuleType, StoreFixture],
) -> None:
    script, store = release
    rejected(store)
    store.add_submission("test-submission-draft", "READY_FOR_REVIEW", versions=())

    assert script.main(SUBMIT_RUN) == 0
    paths = [path for _, path, _ in store.writes]
    assert "/v1/reviewSubmissions" not in paths
    assert paths[-2:] == [
        "/v1/reviewSubmissionItems",
        "/v1/reviewSubmissions/test-submission-draft",
    ]


def test_a_repeated_next_link_stops_the_read(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    store.add_version("1.1", "PREPARE_FOR_SUBMISSION")
    versions = store.reads[f"{APP}/appStoreVersions"]
    assert versions is not None
    versions["links"] = {"next": f"{APP}/appStoreVersions?cursor=again"}
    reads = 0

    def capped(method: str, route: str) -> None:
        nonlocal reads
        reads += 1
        # Without the fix the page loop never ends: stop it here so the test fails, not hangs.
        assert reads < 500, "the version list was read 500 times"

    store.after_get = capped
    with pytest.raises(SystemExit):
        script.main(["asc_version.py", "test-key", "prepare", "8", "--dry-run"])
    assert "repeats a page" in capsys.readouterr().out


def test_a_read_stops_after_the_page_limit(
    release: tuple[ModuleType, StoreFixture],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    script, _ = release
    pages = iter(range(500))

    def endless(method: str, path: str, body: Body | None = None) -> tuple[int, Body]:
        # next() raises StopIteration after 500 pages, so an unbounded loop fails, not hangs.
        return 200, {"data": [], "links": {"next": f"/v1/test?page={next(pages)}"}}

    monkeypatch.setattr(script, "call", endless)
    with pytest.raises(SystemExit):
        script.all_of("/v1/test", "test pages")
    assert f"more than {script.MAX_PAGES} pages" in capsys.readouterr().out


def test_a_failed_read_in_the_final_survey_fails_the_run(
    release: tuple[ModuleType, StoreFixture],
) -> None:
    script, store = release
    rejected(store)

    def outage(method: str, route: str) -> None:
        if route.startswith("/v1/reviewSubmissions/") and method == "PATCH":
            store.get_errors[AVAILABILITY] = 503

    store.after_write = outage
    with pytest.raises(SystemExit) as stopped:
        script.main(SUBMIT_RUN)
    assert stopped.value.code == 1


def test_submit_finishes_a_renamed_version_apple_moved_to_prepare_for_submission(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    # After the build 10 swap, App Store Connect showed version 1.1 as PREPARE_FOR_SUBMISSION,
    # not DEVELOPER_REJECTED, and --submit refused it.
    script, store = release
    rejected(store)
    store.versions[0]["attributes"]["appVersionState"] = "PREPARE_FOR_SUBMISSION"
    store.set_app_info_state("PREPARE_FOR_SUBMISSION")

    assert script.main(SUBMIT_RUN) == 0
    paths = [path for _, path, _ in store.writes]
    assert paths[-3:] == [
        "/v1/reviewSubmissions",
        "/v1/reviewSubmissionItems",
        "/v1/reviewSubmissions/test-submission-new",
    ]
    assert store.versions[0]["attributes"]["appVersionState"] == "WAITING_FOR_REVIEW"
    assert "renamed from 1.0 and is PREPARE_FOR_SUBMISSION" in capsys.readouterr().out


def test_a_renamed_draft_version_still_has_no_submission_to_cancel(
    release: tuple[ModuleType, StoreFixture], capsys: pytest.CaptureFixture[str]
) -> None:
    script, store = release
    rejected(store)
    store.versions[0]["attributes"]["appVersionState"] = "PREPARE_FOR_SUBMISSION"

    with pytest.raises(SystemExit):
        script.main(CANCEL_RUN)
    assert store.writes == []
    assert "there is no submission to cancel" in capsys.readouterr().out
