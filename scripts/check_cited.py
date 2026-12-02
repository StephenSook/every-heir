#!/usr/bin/env python3
"""Check docs/cited.json, the published figures the README cites.

    python3 scripts/check_cited.py           # each record is whole, each quote is in the README
    python3 scripts/check_cited.py --fetch   # also download each PDF and check it

The plain check runs anywhere: every field is there, each quote appears in the README word for
word inside double quotes, and the README links the record's URL. --fetch downloads pdf_url,
refuses anything that isn't a PDF, checks the SHA-256 and size recorded, and checks that the
PDF's text (from pdftotext) holds the quote. Only --fetch touches the network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FIELDS = (
    "id",
    "authors",
    "title",
    "published",
    "publisher",
    "url",
    "pdf_url",
    "pdf_sha256",
    "pdf_bytes",
    "quote",
    "where",
    "checked",
)


def flat(value: str) -> str:
    return " ".join(value.split())


def problems(doc: dict[str, Any], readme: str) -> list[str]:
    found: list[str] = []
    entries = doc.get("cited") or []
    if not entries:
        found.append("docs/cited.json lists nothing")
    text = flat(readme)
    for entry in entries:
        name = entry.get("id", "?")
        missing = [f for f in FIELDS if not entry.get(f)]
        if missing:
            found.append(f"{name}: missing {', '.join(missing)}")
            continue
        if not re.fullmatch(r"[0-9a-f]{64}", str(entry["pdf_sha256"])):
            found.append(f"{name}: pdf_sha256 is not a SHA-256")
        if not str(entry["url"]).startswith("https://"):
            found.append(f"{name}: url is not https")
        if f'"{flat(entry["quote"])}"' not in text:
            found.append(f"{name}: the quote is not in the README word for word, in quotes")
        if f"]({entry['url']})" not in readme:
            found.append(f"{name}: the README has no link to {entry['url']}")
    return found


def check_pdf(entry: dict[str, Any], body: bytes, text: str) -> list[str]:
    name = entry["id"]
    if not body.startswith(b"%PDF-"):
        return [f"{name}: the download is not a PDF ({len(body)} bytes)"]
    found = []
    if hashlib.sha256(body).hexdigest() != entry["pdf_sha256"]:
        found.append(f"{name}: the PDF's SHA-256 is not the one recorded")
    if len(body) != entry["pdf_bytes"]:
        found.append(f"{name}: the PDF is {len(body)} bytes, not {entry['pdf_bytes']}")
    if flat(entry["quote"]) not in flat(text):
        found.append(f"{name}: the quote is not in the PDF's text")
    return found


def fetch(entry: dict[str, Any]) -> list[str]:
    pdftotext = shutil.which("pdftotext")
    if pdftotext is None:
        return [f"{entry['id']}: --fetch needs pdftotext (poppler)"]
    request = urllib.request.Request(
        entry["pdf_url"], headers={"User-Agent": "every-heir-source-check"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
    if not body.startswith(b"%PDF-"):
        return check_pdf(entry, body, "")
    with TemporaryDirectory() as tmp:
        pdf = Path(tmp) / "source.pdf"
        pdf.write_bytes(body)
        text = subprocess.run(
            [pdftotext, str(pdf), "-"], capture_output=True, text=True, check=True
        ).stdout
    return check_pdf(entry, body, text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check_cited.py")
    parser.add_argument("--fetch", action="store_true", help="download each PDF and check it")
    parser.add_argument("--cited", type=Path, default=ROOT / "docs" / "cited.json")
    parser.add_argument("--readme", type=Path, default=ROOT / "README.md")
    args = parser.parse_args(argv)
    doc = json.loads(args.cited.read_text(encoding="utf-8"))
    found = problems(doc, args.readme.read_text(encoding="utf-8"))
    if args.fetch and not found:
        for entry in doc["cited"]:
            found += fetch(entry)
    for line in found:
        print(line, file=sys.stderr)
    if not found:
        print(
            f"{len(doc['cited'])} cited source(s) check out"
            + (" with the PDFs" if args.fetch else "")
        )
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
