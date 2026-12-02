"""Prepare the iPhone app's App Store version through the App Store Connect API. Submits nothing.

    uv run --with pyjwt --with cryptography python -I ios/scripts/asc_version.py <key> survey
    uv run --with pyjwt --with cryptography python -I ios/scripts/asc_version.py <key> prepare 6

`survey` reads what is set and changes nothing. `prepare` sets, from ios/app-store/listing.json
and the copies check_listing.py writes: the version's en-US text (description, keywords,
promotional text, support URL, no marketing URL), copyright and MANUAL release; the app's en-US
name, subtitle and privacy policy URL and its categories; the screenshots in the 6.9-inch iPhone
set, each read back as COMPLETE; the App Store review contact (copied from the app's TestFlight
review contact), no demo account, and review-notes.txt as the notes; a free price; every
territory, and new ones; and the build. Each step is read back. It never creates a review
submission.

Maintainer-only release tooling. The key is read as asc_status.py reads it. No token, and no
contact name, phone or email, is ever printed: a value from the TestFlight review contact is
replaced by <contact> in anything this script prints.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "ios" / "app-store"))

import asc_status  # noqa: E402
import check_listing  # noqa: E402

APP_ID = asc_status.APP_ID
API = asc_status.API
LOCALE = "en-US"
# The 6.9-inch iPhone display (1320 x 2868) uses the APP_IPHONE_67 screenshot slot in the API.
DISPLAY = "APP_IPHONE_67"
SECRETS: list[str] = []

Body = dict[str, Any]


def say(text: str) -> None:
    for secret in SECRETS:
        if secret:
            text = text.replace(secret, "<contact>")
    print(text)


def call(method: str, path: str, body: Body | None = None) -> tuple[int, Body]:
    url = path if path.startswith("https://") else API + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {asc_status.token()}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        raw = error.read()
        try:
            return error.code, json.loads(raw)
        except ValueError:
            return error.code, {"errors": [{"title": error.reason}]}


def need(status: int, body: Body, what: str, ok: tuple[int, ...] = (200, 201, 204)) -> Body:
    if status not in ok:
        details = "; ".join(
            f"{e.get('code', '')} {e.get('title', '')}: {e.get('detail', '')}"
            for e in body.get("errors", [])
        )
        say(f"FAIL {what}: HTTP {status} {details}")
        raise SystemExit(1)
    return body


def first(path: str, what: str) -> Body | None:
    status, body = call("GET", path)
    if status == 404:
        return None
    data = need(status, body, what).get("data")
    if isinstance(data, list):
        return data[0] if data else None
    return data


def all_of(path: str, what: str) -> list[Body]:
    out: list[Body] = []
    url: str | None = path
    while url:
        status, body = call("GET", url)
        out += need(status, body, what).get("data", [])
        url = body.get("links", {}).get("next")
    return out


def version() -> Body:
    versions = all_of(f"/v1/apps/{APP_ID}/appStoreVersions?filter[platform]=IOS", "versions")
    editable = [
        v
        for v in versions
        if v["attributes"].get("appVersionState") in (None, "PREPARE_FOR_SUBMISSION")
    ]
    if len(editable) != 1:
        states = [
            (v["attributes"]["versionString"], v["attributes"].get("appVersionState"))
            for v in versions
        ]
        say(f"FAIL want one version in PREPARE_FOR_SUBMISSION, found {states}")
        raise SystemExit(1)
    return editable[0]


def app_info() -> Body:
    infos = all_of(f"/v1/apps/{APP_ID}/appInfos", "app infos")
    editable = [
        i for i in infos if i["attributes"].get("state") in (None, "PREPARE_FOR_SUBMISSION")
    ]
    if len(editable) != 1:
        say(
            "FAIL want one editable app info, found "
            f"{[i['attributes'].get('state') for i in infos]}"
        )
        raise SystemExit(1)
    return editable[0]


def localization(path: str, what: str) -> Body | None:
    for item in all_of(path, what):
        if item["attributes"]["locale"] == LOCALE:
            return item
    return None


def shown(value: object) -> str:
    if value is None or value == "":
        return "unset"
    if isinstance(value, str):
        return f"{len(value)} chars" if len(value) > 60 else repr(value)
    return repr(value)


def survey() -> None:
    v = version()
    va = v["attributes"]
    say(
        f"version {va['versionString']} ({v['id']}): state {va.get('appVersionState')}, "
        f"release {va.get('releaseType')}, copyright {shown(va.get('copyright'))}"
    )
    loc = localization(
        f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations", "version text"
    )
    if loc is None:
        say("version en-US text: none")
    else:
        la = loc["attributes"]
        for key in ("description", "keywords", "promotionalText", "supportUrl", "marketingUrl"):
            say(f"  version en-US {key}: {shown(la.get(key))}")
        for shot_set in all_of(
            f"/v1/appStoreVersionLocalizations/{loc['id']}/appScreenshotSets", "sets"
        ):
            shots = all_of(f"/v1/appScreenshotSets/{shot_set['id']}/appScreenshots", "shots")
            states = [
                (
                    s["attributes"].get("fileName"),
                    (s["attributes"].get("assetDeliveryState") or {}).get("state"),
                )
                for s in shots
            ]
            say(f"  screenshot set {shot_set['attributes']['screenshotDisplayType']}: {states}")
    info = app_info()
    say(f"app info {info['id']}: state {info['attributes'].get('state')}")
    iloc = localization(f"/v1/appInfos/{info['id']}/appInfoLocalizations", "app text")
    if iloc is not None:
        for key in ("name", "subtitle", "privacyPolicyUrl"):
            say(f"  app en-US {key}: {shown(iloc['attributes'].get(key))}")
    for rel in ("primaryCategory", "secondaryCategory"):
        got = first(f"/v1/appInfos/{info['id']}/{rel}", rel)
        say(f"  {rel}: {got['id'] if got else 'unset'}")
    beta = first(f"/v1/apps/{APP_ID}/betaAppReviewDetail", "TestFlight review contact")
    keys = ("contactFirstName", "contactLastName", "contactPhone", "contactEmail")
    if beta:
        SECRETS.extend(str(beta["attributes"].get(k) or "") for k in keys)
    say(
        "TestFlight review contact: "
        + ", ".join(f"{k} {'set' if beta and beta['attributes'].get(k) else 'unset'}" for k in keys)
    )
    review = first(f"/v1/appStoreVersions/{v['id']}/appStoreReviewDetail", "review detail")
    if review is None:
        say("App Store review detail: none")
    else:
        ra = review["attributes"]
        say(
            "App Store review detail: "
            + ", ".join(f"{k} {'set' if ra.get(k) else 'unset'}" for k in keys)
            + f", demoAccountRequired {ra.get('demoAccountRequired')}"
            + f", notes {shown(ra.get('notes'))}"
        )
    say(f"price: {price_now()}")
    status, avail = call("GET", f"/v1/apps/{APP_ID}/appAvailabilityV2")
    if status == 200 and avail.get("data"):
        territories = all_of(
            f"/v2/appAvailabilities/{avail['data']['id']}/territoryAvailabilities?limit=200",
            "territories",
        )
        on = sum(1 for x in territories if x["attributes"].get("available"))
        say(
            "availability: availableInNewTerritories "
            f"{avail['data']['attributes'].get('availableInNewTerritories')}, "
            f"{on} of {len(territories)} territories available"
        )
    else:
        say(f"availability: none (HTTP {status})")
    rating = first(f"/v1/appInfos/{info['id']}/ageRatingDeclaration", "age rating")
    if rating is None:
        say("age rating: none")
    else:
        unset = [k for k, val in rating["attributes"].items() if val is None]
        say(f"age rating: {len(rating['attributes']) - len(unset)} answers set, {len(unset)} unset")
    build = first(f"/v1/appStoreVersions/{v['id']}/build", "selected build")
    if build is None:
        say("selected build: none")
    else:
        ba = build["attributes"]
        say(
            f"selected build: {ba['version']}, {ba.get('processingState')}, "
            f"usesNonExemptEncryption {ba.get('usesNonExemptEncryption')}"
        )


def price_now() -> str:
    schedule = first(f"/v1/apps/{APP_ID}/appPriceSchedule", "price schedule")
    if schedule is None:
        return "no schedule"
    base = first(f"/v1/appPriceSchedules/{schedule['id']}/baseTerritory", "base territory")
    status, body = call(
        "GET",
        f"/v1/appPriceSchedules/{schedule['id']}/manualPrices?include=appPricePoint&limit=50",
    )
    if status == 404:
        return f"base {base['id'] if base else None}, no manual prices"
    need(status, body, "manual prices")
    points = {
        x["id"]: x["attributes"].get("customerPrice")
        for x in body.get("included", [])
        if x["type"] == "appPricePoints"
    }
    prices = [
        points.get(m["relationships"]["appPricePoint"]["data"]["id"]) for m in body.get("data", [])
    ]
    return f"base {base['id'] if base else None}, manual prices {prices}"


def same(got: Body, sent: Body) -> list[str]:
    """The keys whose read-back value differs from what was sent (values never printed)."""
    return [k for k, val in sent.items() if got.get(k) != val]


def set_attributes(kind: str, item_id: str, attributes: Body, what: str) -> None:
    status, body = call(
        "PATCH",
        f"/v1/{kind}/{item_id}",
        {"data": {"type": kind, "id": item_id, "attributes": attributes}},
    )
    got = need(status, body, what)["data"]["attributes"]
    status, body = call("GET", f"/v1/{kind}/{item_id}")
    read = need(status, body, f"read back {what}")["data"]["attributes"]
    if wrong := same(got, attributes) + same(read, attributes):
        say(f"FAIL {what}: read back differs for {sorted(set(wrong))}")
        raise SystemExit(1)
    say(f"ok   {what}: HTTP 200, read back equal for {sorted(attributes)}")


def upload(set_id: str, path: Path) -> str:
    data = path.read_bytes()
    status, body = call(
        "POST",
        "/v1/appScreenshots",
        {
            "data": {
                "type": "appScreenshots",
                "attributes": {"fileName": path.name, "fileSize": len(data)},
                "relationships": {
                    "appScreenshotSet": {"data": {"type": "appScreenshotSets", "id": set_id}}
                },
            }
        },
    )
    shot = need(status, body, f"reserve {path.name}")["data"]
    for op in shot["attributes"]["uploadOperations"]:
        part = data[op["offset"] : op["offset"] + op["length"]]
        headers = {h["name"]: h["value"] for h in op.get("requestHeaders") or []}
        req = urllib.request.Request(op["url"], data=part, method=op["method"], headers=headers)
        with urllib.request.urlopen(req, timeout=120) as response:
            if response.status not in (200, 201, 204):
                say(
                    f"FAIL upload {path.name}: part at {op['offset']} answered "
                    f"HTTP {response.status}"
                )
                raise SystemExit(1)
    checksum = hashlib.md5(data, usedforsecurity=False).hexdigest()
    status, body = call(
        "PATCH",
        f"/v1/appScreenshots/{shot['id']}",
        {
            "data": {
                "type": "appScreenshots",
                "id": shot["id"],
                "attributes": {"uploaded": True, "sourceFileChecksum": checksum},
            }
        },
    )
    need(status, body, f"commit {path.name}")
    state: Body = {}
    for _ in range(40):
        got = first(f"/v1/appScreenshots/{shot['id']}", f"read {path.name}")
        state = (got or {}).get("attributes", {}).get("assetDeliveryState") or {}
        if state.get("state") in ("COMPLETE", "FAILED"):
            break
        time.sleep(3)
    if state.get("state") != "COMPLETE":
        say(f"FAIL {path.name}: asset state {state.get('state')}, errors {state.get('errors')}")
        raise SystemExit(1)
    say(
        f"ok   screenshot {path.name}: {len(data)} bytes, "
        f"{len(shot['attributes']['uploadOperations'])} part(s), state COMPLETE"
    )
    return str(shot["id"])


def prepare(number: str) -> int:
    if not number.isdigit():
        print(__doc__, file=sys.stderr)
        return 2
    listing = json.loads(check_listing.LISTING.read_text(encoding="utf-8"))
    problems = check_listing.gate(listing, final=True)
    stale = [
        p
        for p, text in check_listing.copies(listing).items()
        if not p.is_file() or p.read_text(encoding="utf-8") != text
    ]
    if problems or stale:
        say(f"FAIL the listing is not ready: {len(problems)} problem(s), stale copies {stale}")
        return 1
    description = check_listing.paragraphs(listing["description"])
    promotional = check_listing.promotional(listing)
    notes = check_listing.REVIEW_NOTES.read_text(encoding="utf-8").rstrip("\n")
    store_text = check_listing.STORE_TEXT.read_text(encoding="utf-8")
    pieces = [
        *description.split("\n\n"),
        promotional,
        listing["keywords"],
        listing["name"],
        listing["subtitle"]["text"],
        listing["support_url"],
        listing["privacy_policy_url"],
    ]
    if notes != check_listing.paragraphs(listing["review_notes"]) or not all(
        x in store_text for x in pieces
    ):
        say("FAIL a value differs from STORE-TEXT.md or review-notes.txt")
        return 1
    say(
        "ok   listing: check_listing --final clean, copies current, "
        f"{len(pieces)} values found in STORE-TEXT.md"
    )

    v = version()
    set_attributes(
        "appStoreVersions",
        v["id"],
        {"copyright": listing["copyright"], "releaseType": "MANUAL"},
        "version copyright and MANUAL release",
    )
    loc = localization(
        f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations", "version text"
    )
    if loc is None:
        say("FAIL the version has no en-US localization to fill")
        return 1
    set_attributes(
        "appStoreVersionLocalizations",
        loc["id"],
        {
            "description": description,
            "keywords": listing["keywords"],
            "promotionalText": promotional,
            "supportUrl": listing["support_url"],
            "marketingUrl": None,
        },
        "version en-US text",
    )

    info = app_info()
    iloc = localization(f"/v1/appInfos/{info['id']}/appInfoLocalizations", "app text")
    if iloc is None:
        say("FAIL the app has no en-US app info localization")
        return 1
    set_attributes(
        "appInfoLocalizations",
        iloc["id"],
        {
            "name": listing["name"],
            "subtitle": listing["subtitle"]["text"],
            "privacyPolicyUrl": listing["privacy_policy_url"],
        },
        "app en-US name, subtitle and privacy policy URL",
    )
    for rel, want in (
        ("primaryCategory", listing["primary_category"]),
        ("secondaryCategory", listing["secondary_category"]),
    ):
        got = first(f"/v1/appInfos/{info['id']}/{rel}", rel)
        if (got or {}).get("id") != want:
            say(f"FAIL {rel} is {(got or {}).get('id')}, the listing says {want}; not changed here")
            return 1
    say("ok   categories: REFERENCE and UTILITIES already set, as the listing says")

    beta = first(f"/v1/apps/{APP_ID}/betaAppReviewDetail", "TestFlight review contact")
    keys = ("contactFirstName", "contactLastName", "contactPhone", "contactEmail")
    contact = {k: (beta or {}).get("attributes", {}).get(k) for k in keys}
    SECRETS.extend(str(x or "") for x in contact.values())
    if not all(contact.values()):
        say(f"FAIL the TestFlight review contact lacks {[k for k, x in contact.items() if not x]}")
        return 1
    review_attributes: Body = {**contact, "demoAccountRequired": False, "notes": notes}
    review = first(f"/v1/appStoreVersions/{v['id']}/appStoreReviewDetail", "review detail")
    if review is None:
        status, body = call(
            "POST",
            "/v1/appStoreReviewDetails",
            {
                "data": {
                    "type": "appStoreReviewDetails",
                    "attributes": review_attributes,
                    "relationships": {
                        "appStoreVersion": {"data": {"type": "appStoreVersions", "id": v["id"]}}
                    },
                }
            },
        )
        made = need(status, body, "create the review detail")["data"]
        read = first(f"/v1/appStoreReviewDetails/{made['id']}", "read back the review detail")
        if wrong := same((read or {}).get("attributes", {}), review_attributes):
            say(f"FAIL review detail: read back differs for {wrong}")
            return 1
        say(
            f"ok   review detail: HTTP {status} created, read back equal for "
            f"{sorted(review_attributes)} (values not shown)"
        )
    else:
        set_attributes(
            "appStoreReviewDetails",
            review["id"],
            review_attributes,
            "review detail (values not shown)",
        )

    free_price()
    availability()
    screenshots(loc["id"], listing)
    select_build(v, number)
    say("submitted nothing; read back:")
    survey()
    return 0


def free_price() -> None:
    now = price_now()
    if now == "base USA, manual prices ['0.0']":
        say(f"ok   price: already free ({now})")
        return
    point = None
    url: str | None = f"/v1/apps/{APP_ID}/appPricePoints?filter[territory]=USA&limit=200"
    while url and point is None:
        status, body = call("GET", url)
        for x in need(status, body, "price points").get("data", []):
            if float(x["attributes"].get("customerPrice") or "nan") == 0.0:
                point = x["id"]
                break
        url = body.get("links", {}).get("next")
    if point is None:
        say("FAIL no USA price point of 0.0")
        raise SystemExit(1)
    status, body = call(
        "POST",
        "/v1/appPriceSchedules",
        {
            "data": {
                "type": "appPriceSchedules",
                "relationships": {
                    "app": {"data": {"type": "apps", "id": APP_ID}},
                    "baseTerritory": {"data": {"type": "territories", "id": "USA"}},
                    "manualPrices": {"data": [{"type": "appPrices", "id": "${free}"}]},
                },
            },
            "included": [
                {
                    "type": "appPrices",
                    "id": "${free}",
                    "attributes": {"startDate": None},
                    "relationships": {
                        "appPricePoint": {"data": {"type": "appPricePoints", "id": point}}
                    },
                }
            ],
        },
    )
    need(status, body, "set a free price")
    after = price_now()
    if after != "base USA, manual prices ['0.0']":
        say(f"FAIL price after the change: {after}")
        raise SystemExit(1)
    say(f"ok   price: HTTP {status}, read back {after} (was {now})")


def availability() -> None:
    territories = all_of("/v1/territories?limit=200", "territories")
    status, avail = call("GET", f"/v1/apps/{APP_ID}/appAvailabilityV2")
    if status == 200 and avail.get("data"):
        say("FAIL availability already exists; this script only creates it, so check it by hand")
        raise SystemExit(1)
    status, body = call(
        "POST",
        "/v2/appAvailabilities",
        {
            "data": {
                "type": "appAvailabilities",
                "attributes": {"availableInNewTerritories": True},
                "relationships": {
                    "app": {"data": {"type": "apps", "id": APP_ID}},
                    "territoryAvailabilities": {
                        "data": [
                            {"type": "territoryAvailabilities", "id": f"${{{t['id']}}}"}
                            for t in territories
                        ]
                    },
                },
            },
            "included": [
                {
                    "type": "territoryAvailabilities",
                    "id": f"${{{t['id']}}}",
                    "attributes": {
                        "available": True,
                        "releaseDate": None,
                        "preOrderEnabled": False,
                    },
                    "relationships": {
                        "territory": {"data": {"type": "territories", "id": t["id"]}}
                    },
                }
                for t in territories
            ],
        },
    )
    made = need(status, body, "set availability")["data"]
    read = all_of(
        f"/v2/appAvailabilities/{made['id']}/territoryAvailabilities?limit=200",
        "read back territories",
    )
    on = sum(1 for x in read if x["attributes"].get("available"))
    status, again = call("GET", f"/v1/apps/{APP_ID}/appAvailabilityV2")
    new = need(status, again, "read back availability")["data"]["attributes"].get(
        "availableInNewTerritories"
    )
    if on != len(territories) or new is not True:
        say(
            f"FAIL availability read back: {on} of {len(territories)} available, "
            f"new territories {new}"
        )
        raise SystemExit(1)
    say(
        f"ok   availability: HTTP 201, read back {on} of {len(territories)} territories "
        "available, new territories on"
    )


def screenshots(loc_id: str, listing: Body) -> None:
    paths = [REPO / s["file"] for s in listing["screenshots"]]
    sets = all_of(f"/v1/appStoreVersionLocalizations/{loc_id}/appScreenshotSets", "screenshot sets")
    shot_set = next((s for s in sets if s["attributes"]["screenshotDisplayType"] == DISPLAY), None)
    if shot_set is None:
        status, body = call(
            "POST",
            "/v1/appScreenshotSets",
            {
                "data": {
                    "type": "appScreenshotSets",
                    "attributes": {"screenshotDisplayType": DISPLAY},
                    "relationships": {
                        "appStoreVersionLocalization": {
                            "data": {"type": "appStoreVersionLocalizations", "id": loc_id}
                        }
                    },
                }
            },
        )
        shot_set = need(status, body, f"create the {DISPLAY} set")["data"]
        say(f"ok   screenshot set {DISPLAY}: HTTP {status} created")
    existing = all_of(f"/v1/appScreenshotSets/{shot_set['id']}/appScreenshots", "screenshots")
    if existing:
        names = [x["attributes"].get("fileName") for x in existing]
        complete = all(
            (x["attributes"].get("assetDeliveryState") or {}).get("state") == "COMPLETE"
            for x in existing
        )
        if names == [p.name for p in paths] and complete:
            say(f"ok   screenshots: already uploaded and COMPLETE {names}")
            return
        say(f"FAIL the {DISPLAY} set already holds {names}; not deleting them here")
        raise SystemExit(1)
    ids = [upload(shot_set["id"], p) for p in paths]
    status, body = call(
        "PATCH",
        f"/v1/appScreenshotSets/{shot_set['id']}/relationships/appScreenshots",
        {"data": [{"type": "appScreenshots", "id": i} for i in ids]},
    )
    need(status, body, "order the screenshots")
    order = [
        x["id"]
        for x in all_of(f"/v1/appScreenshotSets/{shot_set['id']}/appScreenshots", "read back order")
    ]
    if order != ids:
        say("FAIL the screenshots read back in another order")
        raise SystemExit(1)
    say(f"ok   screenshot order: HTTP {status}, read back in listing order")


def select_build(v: Body, number: str) -> None:
    version_string = v["attributes"]["versionString"]
    found = all_of(
        f"/v1/builds?filter[app]={APP_ID}&filter[version]={number}"
        f"&filter[preReleaseVersion.version]={version_string}",
        "builds",
    )
    if len(found) != 1:
        say(f"FAIL want one build {version_string} ({number}), found {len(found)}")
        raise SystemExit(1)
    build = found[0]
    ba = build["attributes"]
    if (
        ba.get("processingState") != "VALID"
        or ba.get("expired")
        or ba.get("usesNonExemptEncryption") is not False
    ):
        say(
            f"FAIL build {number}: {ba.get('processingState')}, expired {ba.get('expired')}, "
            f"usesNonExemptEncryption {ba.get('usesNonExemptEncryption')}"
        )
        raise SystemExit(1)
    status, body = call(
        "PATCH",
        f"/v1/appStoreVersions/{v['id']}/relationships/build",
        {"data": {"type": "builds", "id": build["id"]}},
    )
    need(status, body, "select the build")
    got = first(f"/v1/appStoreVersions/{v['id']}/build", "read back the build")
    if (got or {}).get("id") != build["id"]:
        say("FAIL the version reads back another build")
        raise SystemExit(1)
    say(
        f"ok   build: HTTP {status}, version reads back {version_string} ({number}), VALID, "
        "usesNonExemptEncryption False"
    )


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[2] not in ("survey", "prepare"):
        print(__doc__, file=sys.stderr)
        return 2
    asc_status.KEY_ID = argv[1]
    if argv[2] == "survey":
        survey()
        return 0
    return prepare(argv[3] if len(argv) > 3 else "")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
