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


# Google Books search snippets print OCR text with a space on both sides of each punctuation
# mark ("( 2 ) If , upon", "one - fifth"). A source that names this rule gets its reading text
# closed up: no space before , ; : . or ), none after (, and none around a hyphen between two
# letters. Only spaces change, so the words and the punctuation stay the source's own.
OCR_SPACING = "google-ocr-spacing"
SNIPPET_LABEL = "1982 Official Code, read from search snippets of two printings. No page image."
OCR_SPACE_BEFORE = re.compile(r"\s+(?=[,;:.)])")
OCR_SPACE_AFTER = re.compile(r"(?<=\()\s+")
OCR_SPACED_HYPHEN = re.compile(r"(?<=[A-Za-z]) - (?=[A-Za-z])")
READING_RULES = frozenset({"", OCR_SPACING})


def reading_text(text: str, rule: str = "") -> str:
    if rule not in READING_RULES:
        raise ValueError(f"no reading rule named {rule}")
    if rule == OCR_SPACING:
        text = OCR_SPACED_HYPHEN.sub("-", OCR_SPACE_AFTER.sub("", OCR_SPACE_BEFORE.sub("", text)))
    return SCAN_BREAK.sub("", text)


def joins(text: str) -> list[str]:
    """Each broken word reading_text joins, as it appears in the verbatim text."""
    return [m.group() for m in BROKEN_WORD.finditer(text)]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_pin(value: object) -> bool:
    """A SHA-256 pin as the manifest records it: 64 lowercase hex digits, nothing else."""
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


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
    reading: str = ""
    is_snippet: bool = False
    # A PDF source keeps only its text layer: sha256 above is that text's, and this is the
    # PDF's own hash at origin. Empty for every other source.
    origin_sha256: str = ""
    is_pdf_text: bool = False


def manifest_files(root: Path) -> dict[str, SourceFile]:
    """Every committed source file the manifest knows, keyed by its repo-relative path."""
    data: dict[str, Any] = json.loads((root / "sources" / "manifest.json").read_text("utf-8"))
    files: dict[str, SourceFile] = {}
    for source in data["sources"]:
        # A missing or null pin reads as empty, so the era that rests on it is refused rather
        # than the whole rule book failing to load.
        if source["store"] in ("whole", "snippets"):
            entries = [(source["path"], source.get("sha256") or "", source["span"])]
        elif source["store"] == "pdf-text":
            # The repo keeps the PDF's text layer; its own SHA-256 is text_sha256.
            entries = [(source["path"], source.get("text_sha256") or "", source["span"])]
        else:
            entries = [(e["path"], e.get("sha256") or "", e["span"]) for e in source["extracts"]]
        for path, digest, span in entries:
            if span not in SPANS:
                raise ValueError(f"{path}: span {span!r} is not one of {sorted(SPANS)}")
            files[path] = SourceFile(
                source["id"], source["kind"], source["url"], path, digest, span,
                source["title"], source.get("reading", ""), source["store"] == "snippets",
                (source.get("sha256") or "") if source["store"] == "pdf-text" else "",
                source["store"] == "pdf-text",
            )  # fmt: skip
    return files


# Each stretch between omissions can support a quote on its own.
SNIPPET_SKIP = re.compile(r"\.\.\.|\u2026")


@cache
def _stretches(path: Path, digest: str) -> tuple[str, ...]:
    raw = path.read_bytes()
    if path.suffix == ".json":
        data = json.loads(raw)
        if "snippets" in data:
            return tuple(
                normalise(part)
                for snippet in data["snippets"]
                for part in SNIPPET_SKIP.split(snippet["text"])
                if normalise(part)
            )
        body = data["casebody"]
        parts = [body.get("head_matter") or ""] + [o.get("text", "") for o in body["opinions"]]
        return (normalise(" ".join(parts)),)
    return (normalise(raw.decode("utf-8")),)


def check_quote(root: Path, file: str, source_id: str, text: str) -> list[str]:
    """Return an empty list if the source contains the whole quote."""
    phrase = normalise(text)
    if not phrase:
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
    if not is_pin(entry.sha256):
        return [f"{file} has no pinned SHA-256 in sources/manifest.json"]
    try:
        actual = sha256_file(path)
        if actual != entry.sha256:
            return [f"{file} sha256 {actual[:12]} does not match the manifest {entry.sha256[:12]}"]
        if not any(phrase in stretch for stretch in _stretches(path, actual)):
            return [f"quote not found verbatim in {file}"]
    except OSError as error:
        return [f"{file} can't be read: {error.strerror}"]
    return []
