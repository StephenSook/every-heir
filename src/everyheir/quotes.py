"""Find a quote, verbatim, in the committed primary source it names.

The shape follows Stephen's earlier quote checker in the Curtail project
(scripts/verify_backtest_quotes.py): whitespace is collapsed on both sides so a quote that
spans a line break still matches, and nothing else is forgiven. A quote that is not in its
source is a failure, never a near match.

Unlike that project, the sources here are small and public domain, so they are committed and
CI greps every quote itself instead of trusting a record written elsewhere.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# A scanned page splits a word across two lines with a hyphen, and the text file keeps the break
# as a hyphen and one space ("chil- dren"). A quote's reading text joins exactly that: a letter,
# a hyphen, one space, then a lowercase letter. Nothing else changes, case and spacing included,
# so "Her dower" stays as it is. The reading text is for people to read. The quote checker always
# checks the verbatim text.
SCAN_BREAK = re.compile(r"(?<=[A-Za-z])- (?=[a-z])")
BROKEN_WORD = re.compile(r"[A-Za-z]+- [a-z]+")


def reading_text(text: str) -> str:
    return SCAN_BREAK.sub("", text)


def joins(text: str) -> list[str]:
    """Each broken word reading_text joins, as it appears in the verbatim text."""
    return [m.group() for m in BROKEN_WORD.finditer(text)]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


SPANS = frozenset({"statute", "annotation", "opinion"})


@dataclass(frozen=True)
class SourceFile:
    source_id: str
    kind: str
    url: str
    path: str
    sha256: str
    span: str
    title: str


def manifest_files(root: Path) -> dict[str, SourceFile]:
    """Every committed source file the manifest knows, keyed by its repo-relative path."""
    data: dict[str, Any] = json.loads((root / "sources" / "manifest.json").read_text("utf-8"))
    files: dict[str, SourceFile] = {}
    for source in data["sources"]:
        if source["store"] == "whole":
            entries = [(source["path"], source["sha256"], source["span"])]
        else:
            entries = [(e["path"], e["sha256"], e["span"]) for e in source["extracts"]]
        for path, digest, span in entries:
            if span not in SPANS:
                raise ValueError(f"{path}: span {span!r} is not one of {sorted(SPANS)}")
            files[path] = SourceFile(
                source["id"], source["kind"], source["url"], path, digest, span, source["title"]
            )
    return files


@cache
def _text_of(path: Path, digest: str) -> str:
    raw = path.read_bytes()
    if path.suffix == ".json":
        data = json.loads(raw)
        body = data["casebody"]
        parts = [body.get("head_matter") or ""] + [o.get("text", "") for o in body["opinions"]]
        return normalise(" ".join(parts))
    return normalise(raw.decode("utf-8"))


def check_quote(root: Path, file: str, source_id: str, text: str) -> list[str]:
    """Return the problems with one quote; an empty list means it was found verbatim."""
    if not normalise(text):
        return ["the quote is empty, and an empty string is inside every text"]
    files = manifest_files(root)
    entry = files.get(file)
    if entry is None:
        return [f"{file} is not in sources/manifest.json"]
    if entry.source_id != source_id:
        return [f"{file} belongs to source {entry.source_id}, not {source_id}"]
    path = root / file
    if not path.is_file():
        return [f"{file} is missing"]
    actual = sha256_file(path)
    if actual != entry.sha256:
        return [f"{file} sha256 {actual[:12]} does not match the manifest {entry.sha256[:12]}"]
    if normalise(text) not in _text_of(path, actual):
        return [f"quote not found verbatim in {file}"]
    return []
