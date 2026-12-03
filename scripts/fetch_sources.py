"""Fetch the primary sources this project quotes, check their bytes, and write the extracts.

Every rule era and every court fact in this repo is a verbatim quote from a file under
`sources/`. This script is how those files got there. It downloads each source from its
origin, refuses anything that is not the expected kind of document (content check, never the
HTTP status alone), records the SHA-256 of the downloaded bytes, and writes the extract that
the quote check greps.

Run it when a source is added, or to prove the committed extracts still match their origin:

    uv run python scripts/fetch_sources.py            # fetch, compare, write extracts
    uv run python scripts/fetch_sources.py --check    # fetch and compare only; exit 1 on any drift

CI does not run this (it needs the network). CI runs the test suite, which greps every rule
quote and every family quote against the committed extracts and checks each file's SHA-256
against the manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import subprocess
import sys
import tempfile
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
    with urllib.request.urlopen(request, timeout=300) as response:
        body: bytes = response.read()
    return body


def html_to_text(fragment: str) -> str:
    """Strip tags, decode entities, collapse whitespace. The quote check normalises the same way."""
    fragment = re.sub(r"<(script|style)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(text)).strip() + "\n"


def unique_index(document: str, needle: str, label: str) -> int:
    """Where `needle` occurs. It must occur exactly once: zero and two are both failures."""
    count = document.count(needle)
    if count != 1:
        raise ValueError(f"{label} {needle!r} occurs {count} times, expected exactly once")
    return document.index(needle)


def slice_by_ids(document: str, start_id: str, end_id: str, after_heading: bool = False) -> str:
    """The HTML from the start anchor's tag up to the end anchor's tag.

    With after_heading, start right after the heading that carries the start id, so the
    section's catchline is left out (catchlines are an editor's label, not the law).
    """
    start = unique_index(document, f'id="{start_id}"', "anchor")
    end = unique_index(document, f'id="{end_id}"', "anchor")
    if end <= start:
        raise ValueError(f"anchor {end_id} comes before {start_id}")
    if after_heading:
        closing = re.compile(r"</h[1-6]>").search(document, start, end)
        if closing is None:
            raise ValueError(f"no heading closes between {start_id} and {end_id}")
        start = closing.end()
    else:
        start = document.rfind("<", 0, start)
    end = document.rfind("<", 0, end)
    return document[start:end]


def slice_by_text(document: str, spec: dict[str, Any]) -> str:
    """Plain text from the start marker (kept) up to the end marker (left out).

    Both markers must occur exactly once. Optional `inner_from` (kept) and `inner_to` (left
    out) then cut inside that fragment, each exactly once there: they bound one act's operative
    sections, leaving its caption, enacting clause and approval line to their own extracts.
    Lines that match `drop_lines_matching` (a scan's "Page 1094" lines) are removed, then
    whitespace is collapsed the way the quote check does.
    """
    start = unique_index(document, spec["from_text"], "start marker")
    end = unique_index(document, spec["to_text"], "end marker")
    if end <= start:
        raise ValueError(f"end marker {spec['to_text']!r} comes before the start marker")
    fragment = document[start:end]
    if "inner_from" in spec:
        inner_start = unique_index(fragment, spec["inner_from"], "inner start marker")
        inner_end = len(fragment)
        if "inner_to" in spec:
            inner_end = unique_index(fragment, spec["inner_to"], "inner end marker")
        if inner_end <= inner_start:
            raise ValueError(f"inner end marker {spec['inner_to']!r} comes before the inner start")
        fragment = fragment[inner_start:inner_end]
    pattern = spec.get("drop_lines_matching")
    if pattern:
        line = re.compile(pattern)
        fragment = "\n".join(x for x in fragment.splitlines() if not line.fullmatch(x.strip()))
    return re.sub(r"\s+", " ", fragment).strip() + "\n"


def extract_text(document: str, spec: dict[str, Any]) -> str:
    """The text of one committed extract, as described by its manifest entry."""
    if "from_text" in spec:
        text = slice_by_text(document, spec)
    else:
        fragment = slice_by_ids(
            document, spec["from_id"], spec["to_id"], bool(spec.get("after_heading", False))
        )
        text = html_to_text(fragment)
    marker = spec.get("cut_before")
    if marker:
        text = text[: unique_index(text, marker, "cut marker")].rstrip() + "\n"
    return text


def check_kind(source: dict[str, Any], body: bytes) -> None:
    kind = source["content_check"]
    if kind in ("html-contains", "text-contains"):
        text = body.decode("utf-8")
        if source["must_contain"] not in text:
            raise ValueError(f"{source['id']}: expected text not in download ({len(body)} bytes)")
    elif kind == "pdf":
        if not body.startswith(b"%PDF-"):
            raise ValueError(f"{source['id']}: download is not a PDF ({len(body)} bytes)")
    elif kind == "json-casebody":
        data = json.loads(body)
        if "casebody" not in data or not data["casebody"].get("opinions"):
            raise ValueError(f"{source['id']}: JSON has no opinion text")
    else:
        raise ValueError(f"{source['id']}: unknown content check {kind}")


def check_snippets(source: dict[str, Any]) -> list[str]:
    """A snippet source is search-result text saved once, with each snippet's query, feed URL,
    fetch time and the SHA-256 of the saved feed. It can't be downloaded again as one
    document, so the committed file is the source and must keep its pinned SHA-256."""
    body = (REPO / source["path"]).read_bytes()
    if hashlib.sha256(body).hexdigest() != source["sha256"] or len(body) != source["bytes"]:
        return [
            f"{source['id']}: committed snippet file differs from the SHA-256 the manifest pins"
        ]
    return []


def pdf_tool() -> str:
    """The extractor and its version, as the manifest records it beside each text layer."""
    run = subprocess.run(["pdftotext", "-v"], capture_output=True, text=True, timeout=30)
    first = (run.stderr or run.stdout).splitlines()[0].strip()
    return f"{first.replace(' version ', ' ')} -layout"


def pdf_text(body: bytes) -> str:
    """The text layer of a PDF, as `pdftotext -layout` prints it."""
    with tempfile.TemporaryDirectory() as folder:
        pdf = Path(folder) / "source.pdf"
        pdf.write_bytes(body)
        run = subprocess.run(
            ["pdftotext", "-layout", str(pdf), "-"], capture_output=True, check=True, timeout=120
        )
    return run.stdout.decode("utf-8")


def check_pdf_text(
    source: dict[str, Any],
    body: bytes,
    write: bool,
    origin_changed: bool = False,
    first_pin: bool = False,
) -> list[str]:
    """A PDF source keeps only its text layer in the repo. The manifest pins the PDF's SHA-256 at
    origin (sha256) and the committed text's (text_sha256). The text is written when the source
    is added or its PDF changed, with the pdftotext version recorded. --check never re-extracts
    it, so a different pdftotext can't move it, and it checks the origin bytes and the committed
    text against their pins."""
    path = REPO / source["path"]
    if first_pin and not write:
        return [
            f"{source['id']}: no origin hash pinned yet: run without --check to pin and extract"
        ]
    if write and (origin_changed or not path.exists()):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(pdf_text(body), encoding="utf-8")
        source["text_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        source["extracted_with"] = pdf_tool()
    if not path.exists():
        return [f"{source['id']}: committed text {source['path']} is missing"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != source.get("text_sha256"):
        return [f"{source['id']}: committed text differs from the SHA-256 the manifest pins"]
    return []


def process(source: dict[str, Any], write: bool) -> list[str]:
    if source["store"] == "snippets":
        return check_snippets(source)
    problems: list[str] = []
    body = fetch(source["url"])
    check_kind(source, body)
    digest = hashlib.sha256(body).hexdigest()
    # A changed origin, or one never pinned before, needs its extract written fresh.
    first_pin = not source.get("sha256")
    origin_changed = source.get("sha256") != digest
    if origin_changed and source.get("sha256"):
        was, now = source["sha256"][:12], digest[:12]
        problems.append(f"{source['id']}: origin bytes changed ({was} -> {now})")
    source["sha256"] = digest
    source["bytes"] = len(body)

    if source["store"] == "pdf-text":
        problems += check_pdf_text(source, body, write, origin_changed, first_pin)
    elif source["store"] == "whole":
        path = REPO / source["path"]
        if path.exists() and path.read_bytes() != body:
            problems.append(f"{source['id']}: committed file differs from origin")
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
    else:
        document = body.decode("utf-8")
        for extract in source["extracts"]:
            text = extract_text(document, extract)
            path = REPO / extract["path"]
            extract_digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if extract.get("sha256") and extract["sha256"] != extract_digest:
                problems.append(f"{source['id']}: extract {extract['path']} changed")
            extract["sha256"] = extract_digest
            if write:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
    return problems


def chosen(manifest: dict[str, Any], only: list[str]) -> list[dict[str, Any]]:
    """The sources to fetch, in manifest order: all of them, or the ones named."""
    known = {source["id"] for source in manifest["sources"]}
    unknown = [name for name in only if name not in known]
    if unknown:
        raise SystemExit(f"no source with id {', '.join(unknown)}")
    return [s for s in manifest["sources"] if not only or s["id"] in only]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="compare with origin, write nothing")
    parser.add_argument("--only", nargs="*", default=[], help="fetch only these source ids")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    problems: list[str] = []
    for index, source in enumerate(chosen(manifest, args.only)):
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
