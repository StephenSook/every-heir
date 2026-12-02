"""Read the iPhone app's builds from the App Store Connect API. Changes nothing there.

    uv run --with pyjwt --with cryptography python ios/scripts/asc_status.py <key id> builds
    uv run --with pyjwt --with cryptography python ios/scripts/asc_status.py <key id> wait 2
    uv run --with pyjwt --with cryptography python ios/scripts/asc_status.py <key id> device <udid>

`builds` lists the newest builds with their processing state. `wait N` polls build N at most
45 times, 40 seconds apart, and stops when it reads VALID, INVALID or FAILED. `device` says
whether a phone is registered on the team, which an Ad Hoc build needs. The key is read
from ~/.appstoreconnect/private_keys and the issuer from the Keychain item asc-issuer-id;
neither, nor the token made from them, is ever printed.
"""

import json
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any

import jwt

APP_ID = "6841860270"
API = "https://api.appstoreconnect.apple.com"
FINAL = ("VALID", "INVALID", "FAILED")
KEY_ID = ""


def token() -> str:
    key_id = KEY_ID
    key_file = pathlib.Path.home() / ".appstoreconnect" / "private_keys" / f"AuthKey_{key_id}.p8"
    if not key_id or not key_file.is_file():
        raise SystemExit("give the id of a key in ~/.appstoreconnect/private_keys first")
    issuer = subprocess.run(
        ["security", "find-generic-password", "-s", "asc-issuer-id", "-w"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if len(issuer) != 36:
        raise SystemExit(f"the asc-issuer-id Keychain item has length {len(issuer)}, not 36")
    now = int(time.time())
    return jwt.encode(
        {"iss": issuer, "iat": now, "exp": now + 900, "aud": "appstoreconnect-v1"},
        key_file.read_text(),
        algorithm="ES256",
        headers={"kid": key_id, "typ": "JWT"},
    )


def get(path: str) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {token()}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, {"errors": [{"title": error.reason}]}


def builds(limit: int, version: str | None = None) -> tuple[int, list[dict[str, Any]]]:
    query = f"/v1/builds?filter[app]={APP_ID}&sort=-uploadedDate&limit={limit}"
    query += "&fields[builds]=version,processingState,uploadedDate,expired"
    if version is not None:
        query += f"&filter[version]={version}"
    status, body = get(query)
    return status, [b["attributes"] for b in body.get("data", [])]


def upload_state(version: str) -> str | None:
    _, body = get(f"/v1/apps/{APP_ID}/buildUploads?limit=20")
    for upload in body.get("data", []):
        attributes = upload["attributes"]
        if attributes.get("cfBundleVersion") == version:
            state = attributes.get("state") or {}
            return state.get("state") if isinstance(state, dict) else str(state)
    return None


def main() -> None:
    global KEY_ID
    if len(sys.argv) < 2:
        raise SystemExit("usage: asc_status.py <key id> builds | wait N | device UDID")
    KEY_ID = sys.argv[1]
    command = sys.argv[2] if len(sys.argv) > 2 else "builds"
    if command == "builds":
        status, found = builds(10)
        print(f"HTTP {status}: {len(found)} builds")
        for b in found:
            print(f"  build {b['version']} {b['processingState']} uploaded {b['uploadedDate']}")
    elif command == "wait":
        version = sys.argv[3]
        for poll in range(1, 46):
            _, found = builds(1, version)
            state = found[0]["processingState"] if found else None
            upload = upload_state(version)
            print(f"poll {poll}: upload {upload}, build {state}", flush=True)
            if state in FINAL or upload == "FAILED":
                print(f"RESULT build {version}: processingState {state}, upload {upload}")
                sys.exit(0 if state == "VALID" else 1)
            time.sleep(40)
        print(f"RESULT build {version}: not final after 45 polls")
        sys.exit(1)
    elif command == "device":
        udid = sys.argv[3]
        status, body = get(
            f"/v1/devices?filter[udid]={udid}&fields[devices]=name,platform,status,model"
        )
        found = [d["attributes"] for d in body.get("data", [])]
        print(f"HTTP {status}: {len(found)} registered device(s) with that UDID")
        for d in found:
            print(f"  {d['name']} {d['platform']} {d['model']} {d['status']}")
        sys.exit(0 if status == 200 and any(d["status"] == "ENABLED" for d in found) else 1)
    else:
        raise SystemExit(f"unknown command {command}: use builds, wait N or device UDID")


if __name__ == "__main__":
    main()
