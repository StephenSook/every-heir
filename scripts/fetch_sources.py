"""Fetch the primary sources this project quotes, check their bytes, and write the extracts.

Every rule era and every court fact in this repo is a verbatim quote from a file under
`sources/`. This script is how those files got there. It downloads each source from its
origin, refuses anything that is not the expected kind of document (content check, never the
HTTP status alone), records the SHA-256 of the downloaded bytes, and writes the extract that
the quote check greps.

Run it when a source is added, or to prove the committed extracts still match their origin:

    uv run python scripts/fetch_sources.py            # fetch, compare, write extracts
    uv run python scripts/fetch_sources.py --check    # fetch and compare only; exit 1 on any drift

CI does not run this (it needs the network). CI runs `everyheir verify-quotes --check`, which
greps every quote against the committed extracts.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
MANIFEST = REPO / "sources" / "manifest.json"
USER_AGENT = "every-heir-source-fetch/0.1 (+https://github.com/StephenSook/every-heir)"
PACE_SECONDS = 6


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        body: bytes = response.read()
    return body


def html_to_text(fragment: str) -> str:
    """Strip tags, decode entities, collapse whitespace. The quote check normalises the same way."""
    fragment = re.sub(r"<(script|style)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(text)).strip() + "\n"


def slice_by_ids(document: str, start_id: str, end_id: str) -> str:
    start = document.find(f'id="{start_id}"')
    end = document.find(f'id="{end_id}"', start + 1)
    if start < 0 or end < 0:
        raise ValueError(f"anchor not found: {start_id} -> {end_id}")
    # Back up to the opening "<" of the tag that carries the start id.
    start = document.rfind("<", 0, start)
    end = document.rfind("<", 0, end)
    return document[start:end]


def check_kind(source: dict[str, Any], body: bytes) -> None:
    kind = source["content_check"]
    if kind == "html-contains":
        text = body.decode("utf-8")
        if source["must_contain"] not in text:
            raise ValueError(f"{source['id']}: expected text not in download ({len(body)} bytes)")
    elif kind == "json-casebody":
        data = json.loads(body)
        if "casebody" not in data or not data["casebody"].get("opinions"):
            raise ValueError(f"{source['id']}: JSON has no opinion text")
    else:
        raise ValueError(f"{source['id']}: unknown content check {kind}")


def process(source: dict[str, Any], write: bool) -> list[str]:
    problems: list[str] = []
    body = fetch(source["url"])
    check_kind(source, body)
    digest = hashlib.sha256(body).hexdigest()
    if source.get("sha256") and source["sha256"] != digest:
        was, now = source["sha256"][:12], digest[:12]
        problems.append(f"{source['id']}: origin bytes changed ({was} -> {now})")
    source["sha256"] = digest
    source["bytes"] = len(body)

    if source["store"] == "whole":
        path = REPO / source["path"]
        if path.exists() and path.read_bytes() != body:
            problems.append(f"{source['id']}: committed file differs from origin")
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
    else:
        document = body.decode("utf-8")
        for extract in source["extracts"]:
            text = html_to_text(slice_by_ids(document, extract["from_id"], extract["to_id"]))
            path = REPO / extract["path"]
            extract_digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if extract.get("sha256") and extract["sha256"] != extract_digest:
                problems.append(f"{source['id']}: extract {extract['path']} changed")
            extract["sha256"] = extract_digest
            if write:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with origin, write nothing")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    problems: list[str] = []
    for index, source in enumerate(manifest["sources"]):
        if index:
            time.sleep(PACE_SECONDS)
        found = process(source, write=not args.check)
        problems.extend(found)
        status = "DRIFT" if found else "ok"
        print(f"{status:5} {source['id']}  {source['sha256'][:16]}  {source['bytes']} bytes")
    if not args.check:
        text = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
        MANIFEST.write_text(text, encoding="utf-8")
    for line in problems:
        print(f"  {line}")
    return 1 if (problems and args.check) else 0


if __name__ == "__main__":
    sys.exit(main())
