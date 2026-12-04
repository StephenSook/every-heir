"""Prepare the iPhone app's App Store version through the App Store Connect API. Submits nothing.

    uv run --with pyjwt --with cryptography python -I ios/scripts/asc_version.py <key> survey
    uv run --with pyjwt --with cryptography python -I ios/scripts/asc_version.py <key> prepare 8
    uv run --with pyjwt --with cryptography python -I ios/scripts/asc_version.py \\
        <key> prepare 8 [--replace-screenshots] [--dry-run] [--path A|B] [--plan-submit]
        [--cancel-submission <review submission id>] [--submit]

`survey` reads the store version in ios/project.yml, from draft through App Review. `prepare`
finds or creates its draft.
It reads the en-US text from the checked listing, with What's New for updates. It sets manual
release, the listing metadata, screenshots, review details, free pricing, availability and the
build. It reads the writes back.

`--path A` prepares an update once the version before it (1.0 for 1.1, 1.1 for 1.2) is
READY_FOR_DISTRIBUTION.
`--path B` renames the DEVELOPER_REJECTED version 1.0 to MARKETING_VERSION.
It keeps that version's ID and omits What's New for the first release.
Once 1.0 is renamed, `--path B` prepares that version again for a newer build. A version in
review needs `--cancel-submission <id>`: the cancel is the first write, and the run waits until
the version leaves WAITING_FOR_REVIEW, or stops. Then come the build, text, notes and screenshots.
`--submit` submits the prepared version for review after every read-back passed. It runs on its
own, never with `--cancel-submission`, so the prepare's read-back is checked between the two.

`--dry-run` reads the store and prints planned writes. Paths for future records use placeholders.
With `--path` or `--plan-submit`, a dry run uses a placeholder ID for a build with no upload.
Add `--plan-submit` to a dry run to see the review requests. Submit in App Store Connect.
Apple supplies signed screenshot upload paths and part counts after each reservation.
`--replace-screenshots` lets `prepare` replace a different or incomplete en-US 6.9-inch iPhone
screenshot set. `prepare` keeps complete uploads whose names and file contents match in order.
When the names match in order, it replaces only the files whose contents differ.

The key is read as asc_status.py reads it. Tokens are masked. Names, phone numbers and email
addresses from the TestFlight review contact are printed as <contact>.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, NoReturn

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "ios" / "app-store"))

import asc_status  # noqa: E402
import check_listing  # noqa: E402

APP_ID = asc_status.APP_ID
API = asc_status.API
LOCALE = "en-US"
CONTACT_KEYS = ("contactFirstName", "contactLastName", "contactPhone", "contactEmail")
VERSIONS = f"/v1/apps/{APP_ID}/appStoreVersions?filter[platform]=IOS"
AVAILABILITY = f"/v1/apps/{APP_ID}/appAvailabilityV2"
DRAFT = "PREPARE_FOR_SUBMISSION"
REJECTED = "DEVELOPER_REJECTED"
IN_REVIEW = "WAITING_FOR_REVIEW"
# A version in a draft review submission that was never sent.
READY = "READY_FOR_REVIEW"
# survey only reads, so it reports a version at any step from draft to App Review's answer.
SURVEY_STATES = (
    DRAFT,
    READY,
    IN_REVIEW,
    "IN_REVIEW",
    "PENDING_DEVELOPER_RELEASE",
    "REJECTED",
    "METADATA_REJECTED",
    REJECTED,
)
# No list this script reads comes near this many pages: more means a broken next link.
MAX_PAGES = 50
# The cancel and the submit wait at most CANCEL_POLLS reads, CANCEL_WAIT seconds apart.
CANCEL_POLLS = 40
CANCEL_WAIT = 15
# The 6.9-inch iPhone display (1320 x 2868) uses the APP_IPHONE_67 screenshot slot in the API.
DISPLAY = "APP_IPHONE_67"
SECRETS: list[str] = []
TOKENS: set[str] = set()

Body = dict[str, Any]


def say(text: str) -> None:
    for token in TOKENS:
        text = text.replace(token, "<token>")
    for secret in SECRETS:
        if secret:
            text = text.replace(secret, "<contact>")
    print(text)


def call(method: str, path: str, body: Body | None = None) -> tuple[int, Body]:
    url = path if path.startswith("https://") else API + path
    data = json.dumps(body).encode() if body is not None else None
    token = asc_status.token()
    TOKENS.add(token)
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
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


def without_checksums(text: str) -> str:
    return re.sub(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", "<checksum>", text, flags=re.IGNORECASE)


def need(status: int, body: Body, what: str, ok: tuple[int, ...] = (200, 201, 204)) -> Body:
    if status not in ok:
        details = "; ".join(
            f"{e.get('code', '')} {e.get('title', '')}: {e.get('detail', '')}"
            for e in body.get("errors", [])
        )
        say(f"FAIL {what}: HTTP {status} {without_checksums(details)}")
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
    seen: set[str] = set()
    while url:
        if url in seen:
            say(f"FAIL reading {what}: the next link repeats a page")
            raise SystemExit(1)
        if len(seen) == MAX_PAGES:
            say(f"FAIL reading {what}: more than {MAX_PAGES} pages")
            raise SystemExit(1)
        seen.add(url)
        status, body = call("GET", url)
        out += need(status, body, what).get("data", [])
        url = body.get("links", {}).get("next")
    return out


def marketing_version() -> str:
    project = (REPO / "ios/project.yml").read_text(encoding="utf-8")
    pattern = r'^ *MARKETING_VERSION: "([0-9]+(?:\.[0-9]+){0,2})"$'
    found = list(re.finditer(pattern, project, re.MULTILINE))
    if len(found) != 1:
        say("FAIL ios/project.yml must set one MARKETING_VERSION")
        raise SystemExit(1)
    return found[0].group(1)


def find_version(versions: list[Body], number: str) -> Body | None:
    matching = [v for v in versions if v["attributes"]["versionString"] == number]
    if not matching:
        return None
    if len(matching) != 1:
        say(f"FAIL found more than one iOS version {number}")
        raise SystemExit(1)
    return matching[0]


def version(
    versions: list[Body], number: str, *, states: tuple[str, ...] = (DRAFT,)
) -> Body | None:
    match = find_version(versions, number)
    if match is None:
        return None
    state = match["attributes"].get("appVersionState")
    if state not in states:
        say(
            f"FAIL version {number} is {state or 'in an unknown state'}. "
            f"It must be {' or '.join(states)}."
        )
        raise SystemExit(1)
    return match


def latest_before(versions: list[Body], number: str) -> Body | None:
    """The version with the highest number below `number`, as path A's update follows it."""
    target = tuple(map(int, number.split(".")))
    earlier = [
        (parts, entry)
        for entry in versions
        if (parts := tuple(map(int, entry["attributes"]["versionString"].split(".")))) < target
    ]
    return max(earlier, key=lambda entry: entry[0])[1] if earlier else None


def check_first_release(versions: list[Body], release_path: str, *, dry_run: bool) -> Body:
    # Path A follows the latest version before MARKETING_VERSION (1.0 before 1.1, 1.1 before
    # 1.2). Path B renames the developer-rejected version 1.0.
    previous = latest_before(versions, marketing_version()) if release_path == "A" else None
    name = str(previous["attributes"]["versionString"]) if previous is not None else "1.0"
    if release_path == "A":
        required = "READY_FOR_DISTRIBUTION"
        rule = f"Apple requires {required} before you create a new version."
        prerequisite = (
            f"needs first: release version {name} by hand (it is PENDING_DEVELOPER_RELEASE, "
            "a new version needs it READY_FOR_DISTRIBUTION)"
        )
    else:
        required = REJECTED
        rule = f"Path B requires {required}."
        prerequisite = "needs first: developer-reject version 1.0 by hand"

    first_release = previous if release_path == "A" else find_version(versions, "1.0")
    if first_release is None:
        say(f"FAIL version {name} was not found. {rule}")
        raise SystemExit(1)
    state = first_release["attributes"].get("appVersionState")
    if state == required:
        return first_release
    if dry_run and state == "PENDING_DEVELOPER_RELEASE":
        say(prerequisite)
        return first_release
    say(f"FAIL version {name} is {state or 'in an unknown state'}. {rule}")
    raise SystemExit(1)


def create_version(number: str, *, dry_run: bool) -> Body | None:
    result = write(
        "POST",
        "/v1/appStoreVersions",
        {
            "data": {
                "type": "appStoreVersions",
                "attributes": {"platform": "IOS", "versionString": number},
                "relationships": {"app": {"data": {"type": "apps", "id": APP_ID}}},
            }
        },
        dry_run=dry_run,
    )
    if result is None:
        return None
    status, body = result
    made = need(status, body, "create the version")["data"]
    read = first(f"/v1/appStoreVersions/{made['id']}", "read back the version")
    if read is None or read["id"] != made["id"] or version([read], number) is None:
        say(f"FAIL version {number} differs on read-back")
        raise SystemExit(1)
    say(f"ok   version {number}: HTTP {status} created, read back in {DRAFT}")
    return read


def app_info(*, locked_ok: bool = False, read_only: bool = False) -> Body:
    """The one editable app info. A dry run with --path may plan against the one locked app
    info, because releasing or developer-rejecting version 1.0 is a step a person takes first.
    A read-only caller also takes a version's locked app info while App Review has it: the one
    app info that is not the live one."""
    infos = all_of(f"/v1/apps/{APP_ID}/appInfos", "app infos")
    editable = [
        # A developer-rejected version's app info is editable again, which is what path B uses.
        i
        for i in infos
        if i["attributes"].get("state") in (None, "PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED")
    ]
    if not editable and read_only:
        pending = [i for i in infos if i["attributes"].get("state") != "READY_FOR_DISTRIBUTION"]
        if len(pending) == 1:
            return pending[0]
    if not editable and locked_ok and len(infos) == 1:
        say(
            f"plan: the app info is {infos[0]['attributes'].get('state')} now. This plan assumes "
            "App Store Connect makes it editable after the step above, and plans against the "
            "current one."
        )
        return infos[0]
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


def survey(version_string: str | None = None, *, states: tuple[str, ...] = SURVEY_STATES) -> None:
    number = version_string or marketing_version()
    v = version(all_of(VERSIONS, "versions"), number, states=states)
    if v is None:
        say(f"FAIL iOS version {number} was not found")
        raise SystemExit(1)
    beta = first(f"/v1/apps/{APP_ID}/betaAppReviewDetail", "TestFlight review contact")
    if beta:
        SECRETS.extend(str(beta["attributes"].get(k) or "") for k in CONTACT_KEYS)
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
        for key in (
            "description",
            "keywords",
            "promotionalText",
            "supportUrl",
            "marketingUrl",
            "whatsNew",
        ):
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
    info = app_info(read_only=True)
    say(f"app info {info['id']}: state {info['attributes'].get('state')}")
    iloc = localization(f"/v1/appInfos/{info['id']}/appInfoLocalizations", "app text")
    if iloc is not None:
        for key in ("name", "subtitle", "privacyPolicyUrl"):
            say(f"  app en-US {key}: {shown(iloc['attributes'].get(key))}")
    for rel in ("primaryCategory", "secondaryCategory"):
        got = first(f"/v1/appInfos/{info['id']}/{rel}", rel)
        say(f"  {rel}: {got['id'] if got else 'unset'}")
    say(
        "TestFlight review contact: "
        + ", ".join(
            f"{k} {'set' if beta and beta['attributes'].get(k) else 'unset'}" for k in CONTACT_KEYS
        )
    )
    review = first(f"/v1/appStoreVersions/{v['id']}/appStoreReviewDetail", "review detail")
    if review is None:
        say("App Store review detail: none")
    else:
        ra = review["attributes"]
        say(
            "App Store review detail: "
            + ", ".join(f"{k} {'set' if ra.get(k) else 'unset'}" for k in CONTACT_KEYS)
            + f", demoAccountRequired {ra.get('demoAccountRequired')}"
            + f", notes {shown(ra.get('notes'))}"
        )
    say(f"price: {price_now()}")
    status, avail = call("GET", AVAILABILITY)
    if status != 404:
        need(status, avail, "read availability")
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


def write(method: str, path: str, body: Body | None, *, dry_run: bool) -> tuple[int, Body] | None:
    if not dry_run:
        return call(method, path, body)
    planned = body or {}
    data = planned.get("data")
    names = set(data.get("attributes", ())) if isinstance(data, dict) else set()
    for record in planned.get("included", []):
        names.update(record.get("attributes", ()))
    say(f"dry-run {method} {path} attributes {sorted(names)}")
    return None


def set_attributes(kind: str, item_id: str, attributes: Body, what: str, *, dry_run: bool) -> None:
    result = write(
        "PATCH",
        f"/v1/{kind}/{item_id}",
        {"data": {"type": kind, "id": item_id, "attributes": attributes}},
        dry_run=dry_run,
    )
    if result is None:
        return
    status, body = result
    got = need(status, body, what)["data"]["attributes"]
    status, body = call("GET", f"/v1/{kind}/{item_id}")
    read = need(status, body, f"read back {what}")["data"]["attributes"]
    if wrong := same(got, attributes) + same(read, attributes):
        say(f"FAIL {what}: read back differs for {sorted(set(wrong))}")
        raise SystemExit(1)
    say(f"ok   {what}: HTTP 200, read back equal for {sorted(attributes)}")


def version_text(version_id: str | None, attributes: Body, *, dry_run: bool) -> str | None:
    kind = "appStoreVersionLocalizations"
    loc = None
    if version_id:
        loc = localization(f"/v1/appStoreVersions/{version_id}/{kind}", "version text")
    if loc is not None:
        set_attributes(kind, loc["id"], attributes, "version en-US text", dry_run=dry_run)
        return str(loc["id"])
    if version_id is None:
        say("If App Store Connect copies the en-US localization:")
        set_attributes(
            kind, "<new-localization>", attributes, "version en-US text", dry_run=dry_run
        )
        say("If App Store Connect needs an en-US localization:")
    attributes = {"locale": LOCALE, **attributes}
    result = write(
        "POST",
        f"/v1/{kind}",
        {
            "data": {
                "type": kind,
                "attributes": attributes,
                "relationships": {
                    "appStoreVersion": {
                        "data": {"type": "appStoreVersions", "id": version_id or "<new-version>"}
                    }
                },
            }
        },
        dry_run=dry_run,
    )
    if result is None:
        return None
    status, body = result
    made = need(status, body, "create the version localization")["data"]
    read = first(f"/v1/{kind}/{made['id']}", "read back the version localization")
    if wrong := same((read or {}).get("attributes", {}), attributes):
        say(f"FAIL version en-US text: read back differs for {wrong}")
        raise SystemExit(1)
    say(f"ok   version en-US text: HTTP {status} created, read back equal for {sorted(attributes)}")
    return str(made["id"])


def screenshot_checksum(data: bytes) -> str:
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def upload(set_id: str, path: Path, index: int, *, dry_run: bool) -> str:
    data = path.read_bytes()
    if dry_run:
        say(f"dry-run upload {path.name}")
    result = write(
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
        dry_run=dry_run,
    )
    if result is None:
        shot_id = f"<new-screenshot-{index}>"
        ops = []
        say("dry-run PUT <signed screenshot upload path> attributes []")
    else:
        status, body = result
        shot = need(status, body, f"reserve {path.name}")["data"]
        shot_id = str(shot["id"])
        ops = shot["attributes"]["uploadOperations"]
    for op in ops:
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
    checksum = screenshot_checksum(data)
    result = write(
        "PATCH",
        f"/v1/appScreenshots/{shot_id}",
        {
            "data": {
                "type": "appScreenshots",
                "id": shot_id,
                "attributes": {"uploaded": True, "sourceFileChecksum": checksum},
            }
        },
        dry_run=dry_run,
    )
    if result is None:
        return shot_id
    status, body = result
    need(status, body, f"commit {path.name}")
    state: Body = {}
    got: Body | None = None
    for _ in range(40):
        got = first(f"/v1/appScreenshots/{shot_id}", f"read {path.name}")
        state = (got or {}).get("attributes", {}).get("assetDeliveryState") or {}
        if state.get("state") in ("COMPLETE", "FAILED"):
            break
        time.sleep(3)
    if state.get("state") != "COMPLETE":
        errors = without_checksums(str(state.get("errors")))
        say(f"FAIL {path.name}: asset state {state.get('state')}, errors {errors}")
        raise SystemExit(1)
    if (got or {}).get("attributes", {}).get("sourceFileChecksum") != checksum:
        say(f"FAIL {path.name}: its sourceFileChecksum reads back different from the file's MD5")
        raise SystemExit(1)
    say(f"ok   screenshot {path.name}: {len(data)} bytes, {len(ops)} part(s), state COMPLETE")
    return shot_id


def prepare(
    number: str,
    *,
    dry_run: bool = False,
    replace_screenshots: bool = False,
    release_path: str | None = None,
    plan_submit: bool = False,
    cancel_submission: str | None = None,
    submit: bool = False,
) -> int:
    if plan_submit and not dry_run:
        say("FAIL --plan-submit requires --dry-run. Submit in App Store Connect.")
        raise SystemExit(1)
    if submit and cancel_submission:
        say(
            "FAIL --submit and --cancel-submission run separately: check the prepare's "
            "read-back between them."
        )
        raise SystemExit(1)
    if cancel_submission and release_path != "B":
        say("FAIL --cancel-submission prepares a renamed version again, so it needs --path B")
        raise SystemExit(1)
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
    whats_new = check_listing.paragraphs(listing["whats_new"])
    promotional = check_listing.promotional(listing)
    notes = check_listing.REVIEW_NOTES.read_text(encoding="utf-8").rstrip("\n")
    store_text = check_listing.STORE_TEXT.read_text(encoding="utf-8")
    pieces = [
        *description.split("\n\n"),
        *whats_new.split("\n\n"),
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

    version_string = marketing_version()
    versions = all_of(VERSIONS, "versions")
    renamed: Body | None = None
    v: Body | None
    if release_path == "B":
        existing = find_version(versions, version_string)
        if find_version(versions, "1.0") is None and existing is not None:
            renamed = existing
            v = renamed_version(existing, version_string, cancel_submission, submit=submit)
        else:
            if cancel_submission:
                say("FAIL --cancel-submission is for a renamed version, and 1.0 is still here")
                raise SystemExit(1)
            v = check_first_release(versions, release_path, dry_run=dry_run)
            if existing is not None:
                say(f"FAIL version {version_string} already exists. Path B needs that number free.")
                raise SystemExit(1)
    else:
        if release_path == "A":
            check_first_release(versions, release_path, dry_run=dry_run)
        v = version(versions, version_string)
    territories = availability()
    build_id = ready_build(
        version_string, number, allow_missing=dry_run and (release_path is not None or plan_submit)
    )
    if renamed is not None and cancel_submission:
        cancel_review(cancel_submission, str(renamed["id"]), version_string, dry_run=dry_run)
    # Before any write: a locked app info stops a real run here, not after the version text.
    # A run that creates the version reads the app info after creating it instead: App Store
    # Connect makes a new version's editable app info only once the version exists.
    info = None if v is None else app_info(locked_ok=dry_run and release_path is not None)
    editable = (REJECTED, DRAFT, READY) if submit else (REJECTED, DRAFT)
    if renamed is not None and not dry_run:
        require_state(str(renamed["id"]), version_string, editable)

    beta = first(f"/v1/apps/{APP_ID}/betaAppReviewDetail", "TestFlight review contact")
    contact = {k: (beta or {}).get("attributes", {}).get(k) for k in CONTACT_KEYS}
    SECRETS.extend(str(x or "") for x in contact.values())
    if not all(contact.values()):
        say(f"FAIL the TestFlight review contact lacks {[k for k, x in contact.items() if not x]}")
        return 1

    target = tuple(map(int, version_string.split(".")))
    earlier = [
        (parts, entry)
        for entry in versions
        if (parts := tuple(map(int, entry["attributes"]["versionString"].split(".")))) < target
    ]
    copied_count = 0
    if v is None:
        previous = max(earlier, key=lambda entry: entry[0], default=None)
        if previous is not None and (dry_run or not replace_screenshots):
            copied_count = check_version_screenshots(
                previous[1]["id"], listing, replace_screenshots=replace_screenshots
            )
        if dry_run and release_path == "A":
            say(f"plan: create iOS version {version_string}")
        v = create_version(version_string, dry_run=dry_run)
    if info is None:
        # The version exists now (or, in a dry run, is planned): read its editable app info. A
        # dry run plans against the one locked app info, as App Store Connect makes the new
        # one only after the version is created.
        info = app_info(locked_ok=dry_run)
    version_id = str(v["id"]) if v else None
    if version_id is not None:
        if not replace_screenshots:
            check_version_screenshots(version_id, listing, replace_screenshots=False)
        if release_path == "B":
            say(
                f"Path B assumes build {number} is {version_string}. "
                "It assumes a build can attach only to an App Store version with the same "
                "version string."
            )
            if not build_id.startswith("<"):
                train = first(f"/v1/builds/{build_id}/preReleaseVersion", "build train")
                say(
                    f"read: build {number}'s train is "
                    f"{(train or {}).get('attributes', {}).get('version')}, and this version is "
                    f"{v['attributes'].get('versionString') if v else None}"
                )
            if renamed is None:
                say(
                    "verify first after the manual step: no read-only request shows whether a "
                    "build attaches to a renamed version. The rename and the build PATCH come "
                    "first, before any other write, and App Store Connect's answer to the build "
                    "PATCH is the proof."
                )
                set_attributes(
                    "appStoreVersions",
                    version_id,
                    {"versionString": version_string},
                    "version string",
                    dry_run=dry_run,
                )
            select_build(version_id, version_string, number, build_id, dry_run=dry_run)
    target_id = version_id or "<new-version>"
    set_attributes(
        "appStoreVersions",
        target_id,
        {"copyright": listing["copyright"], "releaseType": "MANUAL"},
        "version copyright and MANUAL release",
        dry_run=dry_run,
    )
    text: Body = {
        "description": description,
        "keywords": listing["keywords"],
        "promotionalText": promotional,
        "supportUrl": listing["support_url"],
        "marketingUrl": None,
    }
    if earlier and release_path != "B":
        text["whatsNew"] = whats_new
    loc_id = version_text(version_id, text, dry_run=dry_run)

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
        dry_run=dry_run,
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

    set_review_detail(
        version_id, {**contact, "demoAccountRequired": False, "notes": notes}, dry_run=dry_run
    )
    free_price(dry_run=dry_run)
    if territories is not None:
        create_availability(territories, dry_run=dry_run)
    if renamed is not None and not dry_run:
        require_state(str(renamed["id"]), version_string, editable)
    if dry_run and loc_id is None and copied_count:
        say("Plan if App Store Connect copies the previous screenshot set.")
        for index in range(1, copied_count + 1):
            delete_screenshot(f"<copied-screenshot-{index}>", dry_run=True)
        upload_screenshots("<copied-screenshot-set>", screenshot_paths(listing), dry_run=True)
    else:
        screenshots(loc_id, listing, dry_run=dry_run, replace_screenshots=replace_screenshots)
    if release_path != "B":
        select_build(target_id, version_string, number, build_id, dry_run=dry_run)
    if plan_submit or (submit and dry_run):
        plan_review_submission(target_id)
    if dry_run:
        say("dry-run complete. No writes made.")
    elif submit:
        # Every write above read back equal, or the run stopped before this line.
        check_before_submit(
            target_id, version_string, build_id, loc_id, screenshot_paths(listing), editable
        )
        submit_for_review(target_id, version_string)
        say("Read back:")
        survey(version_string, states=(IN_REVIEW,))
    else:
        say("submitted nothing. Read back:")
        survey(version_string, states=(DRAFT, REJECTED) if release_path == "B" else (DRAFT,))
    return 0


def submission_versions(submission_id: str) -> list[str]:
    """The App Store version ids a review submission holds, one per item."""
    rows = all_of(
        f"/v1/reviewSubmissions/{submission_id}/items?include=appStoreVersion",
        "review submission items",
    )
    return [
        str((row.get("relationships", {}).get("appStoreVersion", {}).get("data") or {}).get("id"))
        for row in rows
    ]


def renamed_version(
    found: Body, version_string: str, cancel_submission: str | None, *, submit: bool = False
) -> Body:
    """Version 1.0 was renamed to this version earlier. Check it can be prepared again."""
    state = found["attributes"].get("appVersionState")
    if state == IN_REVIEW:
        if not cancel_submission:
            say(
                f"FAIL version {version_string} is {IN_REVIEW}. Name its review submission with "
                "--cancel-submission <id> to replace its build."
            )
            raise SystemExit(1)
        submission = first(f"/v1/reviewSubmissions/{cancel_submission}", "review submission")
        got = (submission or {}).get("attributes", {}).get("state")
        if got != IN_REVIEW:
            say(f"FAIL review submission {cancel_submission} is {got}, not {IN_REVIEW}")
            raise SystemExit(1)
        # Cancel only this app's iOS submission, and only if it holds exactly this version.
        listed = all_of(
            f"/v1/reviewSubmissions?filter[app]={APP_ID}&filter[platform]=IOS"
            f"&filter[state]={IN_REVIEW}",
            "review submissions",
        )
        if cancel_submission not in [str(row["id"]) for row in listed]:
            say(
                f"FAIL review submission {cancel_submission} is not a {IN_REVIEW} IOS submission "
                "of this app"
            )
            raise SystemExit(1)
        held = submission_versions(cancel_submission)
        if held != [str(found["id"])]:
            say(
                f"FAIL review submission {cancel_submission} holds {held}, not only version "
                f"{version_string} ({found['id']})"
            )
            raise SystemExit(1)
    elif state == READY:
        if not submit or cancel_submission:
            say(
                f"FAIL version {version_string} is {READY}: a submit was started and not sent. "
                "Run --submit to finish it."
            )
            raise SystemExit(1)
    elif state in (REJECTED, DRAFT):
        # App Store Connect can show a cancelled, re-built version as either state.
        if cancel_submission:
            say(f"FAIL version {version_string} is {state}: there is no submission to cancel")
            raise SystemExit(1)
    else:
        say(
            f"FAIL version {version_string} is {state or 'in an unknown state'}. "
            f"Preparing it again needs {IN_REVIEW}, {REJECTED}, {DRAFT} or (to finish a submit) "
            f"{READY}."
        )
        raise SystemExit(1)
    say(f"read: version {version_string} was renamed from 1.0 and is {state}")
    return found


def require_state(version_id: str, version_string: str, allowed: tuple[str, ...]) -> Body:
    """Read the version again just before a write batch, so a change by someone else stops us."""
    got = first(f"/v1/appStoreVersions/{version_id}", "read the version")
    state = (got or {}).get("attributes", {}).get("appVersionState")
    if got is None or state not in allowed:
        say(
            f"FAIL version {version_string} is now {state}, not {' or '.join(allowed)}. "
            "Nothing more was written."
        )
        raise SystemExit(1)
    return got


def check_before_submit(
    version_id: str,
    version_string: str,
    build_id: str,
    loc_id: str | None,
    paths: list[Path],
    allowed: tuple[str, ...],
) -> None:
    got = require_state(version_id, version_string, allowed)
    release = got["attributes"].get("releaseType")
    if release != "MANUAL":
        say(f"FAIL version {version_string}: release is {release}, not MANUAL. Not submitted.")
        raise SystemExit(1)
    build = first(f"/v1/appStoreVersions/{version_id}/build", "read back the build")
    if (build or {}).get("id") != build_id:
        say(f"FAIL version {version_string} reads back build {(build or {}).get('id')}")
        raise SystemExit(1)
    _, existing = read_screenshot_set(loc_id)
    differences = screenshot_differences(existing, paths) if existing else ["no screenshots"]
    if differences:
        say(f"FAIL the {DISPLAY} screenshots have {', '.join(differences)}. Not submitted.")
        raise SystemExit(1)
    say(
        f"ok   before submit: version {version_string} {got['attributes'].get('appVersionState')}, "
        f"MANUAL, build {build_id}, {len(existing)} screenshots match the files"
    )


def cancel_review(
    submission_id: str, version_id: str, version_string: str, *, dry_run: bool
) -> None:
    result = write(
        "PATCH",
        f"/v1/reviewSubmissions/{submission_id}",
        {
            "data": {
                "type": "reviewSubmissions",
                "id": submission_id,
                "attributes": {"canceled": True},
            }
        },
        dry_run=dry_run,
    )
    if result is None:
        say(f"plan: wait until version {version_string} leaves {IN_REVIEW}")
        return
    status, body = result
    need(status, body, "cancel the review submission")
    state = None
    for read in range(1, CANCEL_POLLS + 1):
        got = first(f"/v1/appStoreVersions/{version_id}", "read the version")
        state = (got or {}).get("attributes", {}).get("appVersionState")
        if state != IN_REVIEW or read == CANCEL_POLLS:
            break
        time.sleep(CANCEL_WAIT)
    if state == IN_REVIEW:
        say(
            f"FAIL version {version_string} is still {IN_REVIEW} after {CANCEL_POLLS} reads. "
            "Nothing else was changed."
        )
        raise SystemExit(1)
    if state not in (REJECTED, DRAFT):
        say(f"FAIL after the cancel, version {version_string} is {state}")
        raise SystemExit(1)
    say(f"ok   cancel {submission_id}: version {version_string} is {state}")


def submit_for_review(version_id: str, version_string: str) -> None:
    drafts = all_of(
        f"/v1/reviewSubmissions?filter[app]={APP_ID}&filter[platform]=IOS&filter[state]={READY}",
        "draft review submissions",
    )
    if len(drafts) > 1:
        say(f"FAIL found {len(drafts)} draft review submissions; finish or remove all but one")
        raise SystemExit(1)
    held: list[str] = []
    if drafts:
        # A submit that stopped part way left this draft: finish it instead of starting another.
        submission_id = str(drafts[0]["id"])
        held = submission_versions(submission_id)
        if held not in ([], [version_id]):
            say(f"FAIL draft review submission {submission_id} holds {held}")
            raise SystemExit(1)
        say(f"read: draft review submission {submission_id} holds {held}")
    else:
        result = write(
            "POST",
            "/v1/reviewSubmissions",
            {
                "data": {
                    "type": "reviewSubmissions",
                    "attributes": {"platform": "IOS"},
                    "relationships": {"app": {"data": {"type": "apps", "id": APP_ID}}},
                }
            },
            dry_run=False,
        )
        assert result is not None
        submission_id = str(need(*result, "create the review submission")["data"]["id"])
    if held != [version_id]:
        add_submission_item(submission_id, version_id)
    held = submission_versions(submission_id)
    if held != [version_id]:
        say(
            f"FAIL review submission {submission_id} holds {held}, not only version "
            f"{version_string} ({version_id}). Not submitted."
        )
        raise SystemExit(1)
    result = write(
        "PATCH",
        f"/v1/reviewSubmissions/{submission_id}",
        {
            "data": {
                "type": "reviewSubmissions",
                "id": submission_id,
                "attributes": {"submitted": True},
            }
        },
        dry_run=False,
    )
    assert result is not None
    need(*result, "submit for review")
    state = None
    for read in range(1, CANCEL_POLLS + 1):
        got = first(f"/v1/reviewSubmissions/{submission_id}", "read the review submission")
        state = (got or {}).get("attributes", {}).get("state")
        if state == IN_REVIEW or read == CANCEL_POLLS:
            break
        time.sleep(CANCEL_WAIT)
    if state != IN_REVIEW:
        say(f"FAIL review submission {submission_id} is {state}, not {IN_REVIEW}")
        raise SystemExit(1)
    say(f"ok   submitted for review: {submission_id} is {IN_REVIEW} (version {version_string})")


def add_submission_item(submission_id: str, version_id: str) -> None:
    result = write(
        "POST",
        "/v1/reviewSubmissionItems",
        {
            "data": {
                "type": "reviewSubmissionItems",
                "relationships": {
                    "reviewSubmission": {
                        "data": {"type": "reviewSubmissions", "id": submission_id}
                    },
                    "appStoreVersion": {"data": {"type": "appStoreVersions", "id": version_id}},
                },
            }
        },
        dry_run=False,
    )
    assert result is not None
    need(*result, "add the version to the review submission")


def set_review_detail(version_id: str | None, attributes: Body, *, dry_run: bool) -> None:
    review = None
    if version_id:
        review = first(f"/v1/appStoreVersions/{version_id}/appStoreReviewDetail", "review detail")
    if review is not None:
        set_attributes(
            "appStoreReviewDetails", review["id"], attributes, "review detail", dry_run=dry_run
        )
        return
    if version_id is None:
        say("If App Store Connect copies the review detail:")
        set_attributes(
            "appStoreReviewDetails",
            "<new-review-detail>",
            attributes,
            "review detail",
            dry_run=dry_run,
        )
        say("If App Store Connect needs a review detail:")
    result = write(
        "POST",
        "/v1/appStoreReviewDetails",
        {
            "data": {
                "type": "appStoreReviewDetails",
                "attributes": attributes,
                "relationships": {
                    "appStoreVersion": {
                        "data": {"type": "appStoreVersions", "id": version_id or "<new-version>"}
                    }
                },
            }
        },
        dry_run=dry_run,
    )
    if result is None:
        return
    status, body = result
    made = need(status, body, "create the review detail")["data"]
    read = first(f"/v1/appStoreReviewDetails/{made['id']}", "read back the review detail")
    if wrong := same((read or {}).get("attributes", {}), attributes):
        say(f"FAIL review detail: read back differs for {wrong}")
        raise SystemExit(1)
    say(f"ok   review detail: HTTP {status} created, read back equal for {sorted(attributes)}")


def free_price(*, dry_run: bool) -> None:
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
    result = write(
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
        dry_run=dry_run,
    )
    if result is None:
        return
    status, body = result
    need(status, body, "set a free price")
    after = price_now()
    if after != "base USA, manual prices ['0.0']":
        say(f"FAIL price after the change: {after}")
        raise SystemExit(1)
    say(f"ok   price: HTTP {status}, read back {after} (was {now})")


# Territories that may stay unavailable, with the reason. App Store Connect lists China
# mainland's Security Assessment and AIGC answers as missing (read 2026-12-03), so the app is not
# offered there. Every other territory must be available.
MAY_BE_UNAVAILABLE = {"CHN": "China mainland: its Security Assessment and AIGC answers are missing"}


def verify_availability(record: Body, territories: list[str]) -> None:
    rows = all_of(
        f"/v2/appAvailabilities/{record['id']}/territoryAvailabilities?limit=200&include=territory",
        "territory availability",
    )
    available: dict[str, bool] = {}
    for row in rows:
        territory = row.get("relationships", {}).get("territory", {}).get("data") or {}
        code = territory.get("id")
        if not isinstance(code, str) or code in available:
            say("FAIL availability has a missing or repeated territory id")
            raise SystemExit(1)
        available[code] = row["attributes"].get("available") is True

    differences = []
    if record["attributes"].get("availableInNewTerritories") is not True:
        differences.append("availableInNewTerritories must be true")
    if missing := sorted(set(territories) - available.keys()):
        differences.append(f"missing territories {missing}")
    if unexpected := sorted(available.keys() - set(territories)):
        differences.append(f"unexpected territories {unexpected}")
    off = sorted(code for code, on in available.items() if not on)
    if blocked := [code for code in off if code not in MAY_BE_UNAVAILABLE]:
        differences.append(f"unavailable territories {blocked}")
    if differences:
        say("FAIL availability differs. " + ". ".join(differences))
        raise SystemExit(1)
    for code in off:
        say(f"ok   availability: {code} is off by design ({MAY_BE_UNAVAILABLE[code]})")


def availability() -> list[str] | None:
    territories = [str(t["id"]) for t in all_of("/v1/territories?limit=200", "territories")]
    if not territories:
        say("FAIL the store returned no territories to check")
        raise SystemExit(1)
    existing = first(AVAILABILITY, "availability")
    if existing is None:
        return territories
    verify_availability(existing, territories)
    say("ok availability already set")
    return None


def create_availability(territories: list[str], *, dry_run: bool) -> None:
    result = write(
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
                            {"type": "territoryAvailabilities", "id": f"${{{code}}}"}
                            for code in territories
                        ]
                    },
                },
            },
            "included": [
                {
                    "type": "territoryAvailabilities",
                    "id": f"${{{code}}}",
                    "attributes": {
                        "available": True,
                        "releaseDate": None,
                        "preOrderEnabled": False,
                    },
                    "relationships": {"territory": {"data": {"type": "territories", "id": code}}},
                }
                for code in territories
            ],
        },
        dry_run=dry_run,
    )
    if result is None:
        return
    status, body = result
    made = need(status, body, "set availability")["data"]
    read = first(AVAILABILITY, "read back availability")
    if read is None or read["id"] != made["id"]:
        say("FAIL the app reads back another availability record")
        raise SystemExit(1)
    verify_availability(read, territories)
    say(
        f"ok   availability: HTTP {status}, read back all {len(territories)} territories "
        "available and new territories on"
    )


def screenshot_paths(listing: Body) -> list[Path]:
    return [REPO / shot["file"] for shot in listing["screenshots"]]


def read_screenshot_set(loc_id: str | None) -> tuple[str | None, list[Body]]:
    if loc_id is not None:
        sets = all_of(
            f"/v1/appStoreVersionLocalizations/{loc_id}/appScreenshotSets", "screenshot sets"
        )
        for shot_set in sets:
            if shot_set["attributes"]["screenshotDisplayType"] == DISPLAY:
                set_id = str(shot_set["id"])
                return set_id, all_of(
                    f"/v1/appScreenshotSets/{set_id}/appScreenshots", "screenshots"
                )
    return None, []


def screenshot_differences(existing: list[Body], paths: list[Path]) -> list[str]:
    attributes = [shot["attributes"] for shot in existing]
    differences = []
    if [shot.get("fileName") for shot in attributes] != [path.name for path in paths]:
        differences.append("different file names or order")
    elif any(
        shot.get("sourceFileChecksum") != screenshot_checksum(path.read_bytes())
        for shot, path in zip(attributes, paths, strict=True)
    ):
        differences.append("different file contents")
    if any(
        (shot.get("assetDeliveryState") or {}).get("state") != "COMPLETE" for shot in attributes
    ):
        differences.append("unfinished uploads")
    return differences


def refuse_screenshots(differences: list[str]) -> NoReturn:
    say(
        f"FAIL the {DISPLAY} screenshot set has {', '.join(differences)}. "
        "Use --replace-screenshots to replace this set."
    )
    raise SystemExit(1)


def check_version_screenshots(version_id: str, listing: Body, *, replace_screenshots: bool) -> int:
    loc = localization(
        f"/v1/appStoreVersions/{version_id}/appStoreVersionLocalizations", "version text"
    )
    _, existing = read_screenshot_set(str(loc["id"]) if loc else None)
    if existing and (differences := screenshot_differences(existing, screenshot_paths(listing))):
        if not replace_screenshots:
            refuse_screenshots(differences)
        return len(existing)
    return 0


def delete_screenshot(shot_id: str, *, dry_run: bool) -> None:
    result = write("DELETE", f"/v1/appScreenshots/{shot_id}", None, dry_run=dry_run)
    if result is not None:
        status, body = result
        need(status, body, "delete the screenshot", ok=(204,))


def screenshots(
    loc_id: str | None, listing: Body, *, dry_run: bool, replace_screenshots: bool = False
) -> None:
    paths = screenshot_paths(listing)
    set_id, existing = read_screenshot_set(loc_id)
    if set_id is None:
        if loc_id is None:
            say("If the new version needs screenshots:")
        result = write(
            "POST",
            "/v1/appScreenshotSets",
            {
                "data": {
                    "type": "appScreenshotSets",
                    "attributes": {"screenshotDisplayType": DISPLAY},
                    "relationships": {
                        "appStoreVersionLocalization": {
                            "data": {
                                "type": "appStoreVersionLocalizations",
                                "id": loc_id or "<new-localization>",
                            }
                        }
                    },
                }
            },
            dry_run=dry_run,
        )
        if result is not None:
            status, body = result
            set_id = str(need(status, body, f"create the {DISPLAY} set")["data"]["id"])
            say(f"ok   screenshot set {DISPLAY}: HTTP {status} created")
            existing = all_of(f"/v1/appScreenshotSets/{set_id}/appScreenshots", "screenshots")
        else:
            set_id = "<new-screenshot-set>"
    if existing:
        differences = screenshot_differences(existing, paths)
        if not differences:
            say(f"ok   screenshots: already uploaded and COMPLETE {[path.name for path in paths]}")
            return
        if not replace_screenshots:
            refuse_screenshots(differences)
        replace_keeping_current(set_id, existing, paths, dry_run=dry_run)
        return
    upload_screenshots(set_id, paths, dry_run=dry_run)


def replace_keeping_current(
    set_id: str, existing: list[Body], paths: list[Path], *, dry_run: bool
) -> None:
    """Replace a screenshot set without ever leaving it short.

    A complete upload whose name and contents match a listing file is kept, wherever it sits.
    Each missing or changed file is uploaded and confirmed first. Only then are the old ones
    deleted, and the set is put in listing order. A run that stops part way leaves every old
    screenshot until its replacement is confirmed, and a rerun keeps what is already current.
    """
    keep: dict[str, str] = {}
    for shot in existing:
        attributes = shot["attributes"]
        name = attributes.get("fileName")
        path = next((p for p in paths if p.name == name), None)
        current = path is not None and (
            attributes.get("sourceFileChecksum") == screenshot_checksum(path.read_bytes())
        )
        complete = (attributes.get("assetDeliveryState") or {}).get("state") == "COMPLETE"
        if path is not None and current and complete and path.name not in keep:
            keep[path.name] = str(shot["id"])
    ids = []
    for index, path in enumerate(paths, 1):
        if path.name in keep:
            say(f"ok   screenshot {path.name}: already uploaded and COMPLETE, kept")
            ids.append(keep[path.name])
        else:
            ids.append(upload(set_id, path, index, dry_run=dry_run))
    for shot in existing:
        if str(shot["id"]) not in ids:
            delete_screenshot(str(shot["id"]), dry_run=dry_run)
    order_screenshots(set_id, ids, dry_run=dry_run)


def upload_screenshots(set_id: str, paths: list[Path], *, dry_run: bool) -> None:
    ids = [upload(set_id, p, i, dry_run=dry_run) for i, p in enumerate(paths, 1)]
    order_screenshots(set_id, ids, dry_run=dry_run)


def order_screenshots(set_id: str, ids: list[str], *, dry_run: bool) -> None:
    result = write(
        "PATCH",
        f"/v1/appScreenshotSets/{set_id}/relationships/appScreenshots",
        {"data": [{"type": "appScreenshots", "id": i} for i in ids]},
        dry_run=dry_run,
    )
    if result is None:
        return
    status, body = result
    need(status, body, "order the screenshots")
    path = f"/v1/appScreenshotSets/{set_id}/appScreenshots"
    order = [x["id"] for x in all_of(path, "read back order")]
    if order != ids:
        say("FAIL the screenshots read back in another order")
        raise SystemExit(1)
    say(f"ok   screenshot order: HTTP {status}, read back in listing order")


def ready_build(version_string: str, number: str, *, allow_missing: bool = False) -> str:
    found = all_of(
        f"/v1/builds?filter[app]={APP_ID}&filter[version]={number}"
        f"&filter[preReleaseVersion.version]={version_string}",
        "builds",
    )
    if not found and allow_missing:
        label = f"build {version_string} ({number})"
        build_id = f"<{label}>"
        say(f"plan: {label} is not uploaded yet, so its id is shown as {build_id}")
        return build_id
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
    return str(build["id"])


def select_build(
    version_id: str, version_string: str, number: str, build_id: str, *, dry_run: bool
) -> None:
    result = write(
        "PATCH",
        f"/v1/appStoreVersions/{version_id}/relationships/build",
        {"data": {"type": "builds", "id": build_id}},
        dry_run=dry_run,
    )
    if result is None:
        return
    status, body = result
    need(status, body, "select the build")
    got = first(f"/v1/appStoreVersions/{version_id}/build", "read back the build")
    if (got or {}).get("id") != build_id:
        say("FAIL the version reads back another build")
        raise SystemExit(1)
    say(
        f"ok   build: HTTP {status}, version reads back {version_string} ({number}), VALID, "
        "usesNonExemptEncryption False"
    )


def plan_review_submission(version_id: str) -> None:
    submission_id = "<new-submission>"
    say(f"plan: submit version {version_id} for app {APP_ID} on IOS")
    write(
        "POST",
        "/v1/reviewSubmissions",
        {
            "data": {
                "type": "reviewSubmissions",
                "attributes": {"platform": "IOS"},
                "relationships": {"app": {"data": {"type": "apps", "id": APP_ID}}},
            }
        },
        dry_run=True,
    )
    write(
        "POST",
        "/v1/reviewSubmissionItems",
        {
            "data": {
                "type": "reviewSubmissionItems",
                "relationships": {
                    "reviewSubmission": {
                        "data": {"type": "reviewSubmissions", "id": submission_id}
                    },
                    "appStoreVersion": {"data": {"type": "appStoreVersions", "id": version_id}},
                },
            }
        },
        dry_run=True,
    )
    say("plan: set submitted to true")
    set_attributes(
        "reviewSubmissions", submission_id, {"submitted": True}, "submit for review", dry_run=True
    )


def main(argv: list[str]) -> int:
    if argv[2:] == ["survey"]:
        asc_status.KEY_ID = argv[1]
        survey()
        return 0
    args = argv[4:]
    release_path = None
    if "--path" in args:
        index = args.index("--path")
        if index + 1 == len(args) or args[index + 1] not in {"A", "B"}:
            print(__doc__, file=sys.stderr)
            return 2
        release_path = args.pop(index + 1)
        args.pop(index)
    cancel_submission = None
    if "--cancel-submission" in args:
        index = args.index("--cancel-submission")
        if index + 1 == len(args) or args[index + 1].startswith("--"):
            print(__doc__, file=sys.stderr)
            return 2
        cancel_submission = args.pop(index + 1)
        args.pop(index)
    flags = set(args)
    if (
        len(argv) >= 4
        and argv[2] == "prepare"
        and flags <= {"--dry-run", "--replace-screenshots", "--plan-submit", "--submit"}
        and len(flags) == len(args)
    ):
        asc_status.KEY_ID = argv[1]
        return prepare(
            argv[3],
            dry_run="--dry-run" in flags,
            replace_screenshots="--replace-screenshots" in flags,
            release_path=release_path,
            plan_submit="--plan-submit" in flags,
            cancel_submission=cancel_submission,
            submit="--submit" in flags,
        )
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
