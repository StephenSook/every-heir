"""Check the App Store text in ios/app-store/listing.json, and write the paste-ready copy.

    uv run python ios/app-store/check_listing.py             # check; the copies must be current
    uv run python ios/app-store/check_listing.py --write     # write STORE-TEXT.md, review-notes.txt
    uv run python ios/app-store/check_listing.py --final     # also: the support and privacy URLs
    uv run python ios/app-store/check_listing.py --controls  # prove each check can fail

listing.json holds every sentence of the store text with its evidence, so a sentence cannot
claim what the app does not do:

- {"file": path, "has": text}: the file holds that exact text.
- {"absent": regex, "in": folder}: no Swift file under the folder matches (at least one is read).
- {"court_headline": {...}}: the court family's export has that many owners on that date and
  that smallest share.
- {"court_people_by": date}: every person in the court family is known alive on, or died by,
  that date, so each was born by then.

Only a line that ends in ":" (a lead-in to steps) may carry no evidence. Evidence is lexical:
it proves the named text, pattern or figure is there, not that the sentence means what the code
does, so a person still reads each sentence against its evidence (docs/mobile-test.md, item 6).

The checks also hold Apple's limits (name and subtitle 30, promotional text 170, description
4000, What's New 4000, keywords 100, review notes 4000), require What's New text for the next
version (every version after the first needs it), keep out dashes, curly quotes, semicolons and
the AI-tone words, and allow "legal advice" only as "Not legal advice" or "not legal advice".
There must be at least MIN_SHOTS screenshots, no two the same file (by resolved path) or the
same image (by bytes), each a whole PNG (every chunk's CRC, compression and filter method 0,
non-interlaced image data inflating to exactly 1320 x 2868 rows of 8-bit RGB, each row's filter
type 0 to 4, no alpha, and an IEND). A support or privacy URL that is set must be an https URL
with a lowercase DNS host (labels of 1 to 63 characters, a letters-only last label, so no IP
address), a page path, no spaces and no "@"; a URL with an "@" is never printed. --final also
requires both. The About sheet's code, with its comments taken out, must declare privacyPolicy
once as the listing's privacy URL, hold one Link, to it, and build or open no other URL. At
least MIN_SENTENCES sentences must be read. --write writes nothing while any problem stands. It
exits 1 on any problem.
"""

from __future__ import annotations

import copy
import hashlib
import json
import plistlib
import re
import struct
import sys
import tempfile
import zlib
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
LISTING = HERE / "listing.json"
STORE_TEXT = HERE / "STORE-TEXT.md"
REVIEW_NOTES = HERE / "review-notes.txt"
EXPORT = REPO / "data" / "export" / "reed-v-norman.json"
PRIVACY_MANIFEST = Path("ios/EveryHeir/PrivacyInfo.xcprivacy")
ABOUT_SHEET = Path("ios/EveryHeir/Screens/AboutSheet.swift")

LIMITS = {
    "name": 30,
    "subtitle": 30,
    "promotional_text": 170,
    "description": 4000,
    "whats_new": 4000,
}
KEYWORDS_LIMIT = 100
REVIEW_LIMIT = 4000
SHOT_SIZE = (1320, 2868)
MIN_SHOTS = 3
MIN_SENTENCES = 20
BANNED_CHARS = {
    chr(0x2014): "em dash",
    chr(0x2013): "en dash",
    chr(0x2018): "curly quote",
    chr(0x2019): "curly quote",
    chr(0x201C): "curly quote",
    chr(0x201D): "curly quote",
    ";": "semicolon",
}
AI_WORDS = re.compile(
    r"\b(leverag\w*|seamless\w*|robust|delve\w*|comprehensive|empower\w*|elevat\w*|streamlin\w*"
    r"|cutting-edge|revolutionary|effortless\w*|intuitive|powerful|transform\w*|unlock\w*"
    r"|ecosystem|easily|simply|sophisticated|amazing|game-chang\w*)\b",
    re.IGNORECASE,
)

Listing = dict[str, Any]
Item = dict[str, Any]
Problems = list[str]


def paragraphs(field: list[list[Item]]) -> str:
    return "\n\n".join(" ".join(s["text"] for s in para) for para in field)


def promotional(listing: Listing) -> str:
    return " ".join(s["text"] for s in listing["promotional_text"])


def sentences(listing: Listing) -> list[tuple[str, Item]]:
    out = [("subtitle", listing["subtitle"])]
    out += [("promotional text", s) for s in listing["promotional_text"]]
    for field in ("description", "review_notes"):
        out += [(field, s) for para in listing[field] for s in para]
    out += [("what's new", s) for para in listing["whats_new"] for s in para]
    out += [
        ("screenshot label", {"text": s["label"], "evidence": s["evidence"]})
        for s in listing["screenshots"]
    ]
    return out


def export_rows() -> tuple[Item, Item]:
    data = json.loads(EXPORT.read_text(encoding="utf-8"))
    return data["expected"], data["facts"]


def check_evidence(item: Item, root: Path) -> str | None:
    if "file" in item:
        path = root / item["file"]
        if not path.is_file():
            return f"no file {item['file']}"
        if item["has"] not in path.read_text(encoding="utf-8"):
            return f"{item['file']} does not hold {item['has']!r}"
        return None
    if "absent" in item:
        files = sorted((root / item["in"]).rglob("*.swift"))
        if not files:
            return f"no Swift files under {item['in']}"
        pattern = re.compile(item["absent"])
        hits = [
            str(f.relative_to(root)) for f in files if pattern.search(f.read_text(encoding="utf-8"))
        ]
        return f"{item['absent']!r} occurs in {', '.join(hits)}" if hits else None
    if "court_headline" in item:
        want = item["court_headline"]
        expected, _ = export_rows()
        rows = [r for r in expected.get(want["as_of"], []) if r["tract"] == "reed-premises"]
        if not rows:
            return f"the export has no owners on {want['as_of']}"
        smallest = min(Fraction(int(r["num"]), int(r["den"])) for r in rows)
        if len(rows) != want["owners"] or str(smallest) != want["smallest"]:
            return f"the export has {len(rows)} owners and smallest {smallest} on {want['as_of']}"
        return None
    if "court_people_by" in item:
        by = item["court_people_by"]
        _, facts = export_rows()
        people = facts["people"]
        late = [
            p["id"]
            for p in people
            if not ((p.get("alive_on") or "9") <= by or (p.get("died_from") or "9") <= by)
        ]
        if not people or late:
            return f"not every person is dated by {by}: {late or 'no people'}"
        return None
    return f"unknown evidence {sorted(item)}"


def tone(where: str, text: str) -> Problems:
    found = [f"{where}: {name} in {text!r}" for ch, name in BANNED_CHARS.items() if ch in text]
    found += [f"{where}: AI-tone word {m.group(0)!r}" for m in AI_WORDS.finditer(text)]
    for m in re.finditer(r"legal advice", text, re.IGNORECASE):
        if text[max(0, m.start() - 4) : m.start()].lower() != "not ":
            found.append(f"{where}: 'legal advice' that is not 'Not legal advice'")
    return found


def png_shape(path: Path) -> tuple[int, int, int, int]:
    """Reads the whole PNG: the signature, every chunk with its CRC, IHDR first and IEND last,
    and the image data, which must inflate to exactly the rows IHDR states (non-interlaced)."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    at, chunks, idat = 8, [], b""
    while at < len(data):
        if at + 12 > len(data):
            raise ValueError("a chunk is cut off")
        (length,) = struct.unpack(">I", data[at : at + 4])
        kind, body = data[at + 4 : at + 8], data[at + 8 : at + 8 + length]
        if len(body) != length or at + 12 + length > len(data):
            raise ValueError(f"the {kind!r} chunk is cut off")
        (crc,) = struct.unpack(">I", data[at + 8 + length : at + 12 + length])
        if zlib.crc32(kind + body) != crc:
            raise ValueError(f"the {kind!r} chunk fails its CRC")
        chunks.append(kind)
        if kind == b"IDAT":
            idat += body
        at += 12 + length
    if not chunks or chunks[0] != b"IHDR" or chunks[-1] != b"IEND":
        raise ValueError("IHDR is not first or IEND is not last")
    width, height, depth, color, method, filtering, interlace = struct.unpack(
        ">IIBBBBB", data[16:29]
    )
    if method or filtering:
        raise ValueError(f"compression method {method} or filter method {filtering} is not 0")
    bytes_per_pixel = {2: 3, 6: 4}.get(color, 0)
    if depth != 8 or not bytes_per_pixel:
        return width, height, depth, color
    if interlace:
        raise ValueError("interlaced, not a plain row-by-row PNG")
    if b"IDAT" not in chunks:
        raise ValueError("no image data")
    try:
        raw = zlib.decompress(idat)
    except zlib.error as error:
        raise ValueError(f"the image data does not inflate: {error}") from error
    stride = 1 + width * bytes_per_pixel
    if len(raw) != height * stride:
        raise ValueError(f"the image data is {len(raw)} bytes, not {width}x{height} rows")
    bad = next((row for row in range(height) if raw[row * stride] > 4), None)
    if bad is not None:
        raise ValueError(f"row {bad} has filter type {raw[bad * stride]}, not 0 to 4")
    return width, height, depth, color


LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
# One or more labels, then a letters-only last label: a DNS name, never an IP address.
HOST = re.compile(rf"(?:{LABEL}\.)+[a-z]{{2,63}}")


def url_problem(key: str, value: object) -> str | None:
    """An https URL with a lowercase DNS host, a page path, no user info and no whitespace. The
    message never repeats a URL that carries user info, so a pasted password is not printed."""
    text = str(value or "")
    # Checked on the whole string, before any message repeats it: a password with a "/" in it
    # would put the "@" in the path, not the host part.
    if "@" in text:
        return f"{key} carries an @, so it may hold a user name or password (not shown)"
    parts = urlsplit(text)
    if any(ch.isspace() for ch in text) or parts.scheme != "https":
        return f"{key} is not an https URL without spaces: {text!r}"
    if len(parts.netloc) > 253 or not HOST.fullmatch(parts.netloc):
        return f"{key} has no plain host name: {text!r}"
    if parts.path.strip("/") == "":
        return f"{key} has no page path: {text!r}"
    return None


def problems(listing: Listing, root: Path = REPO, final: bool = False) -> Problems:
    found: Problems = []
    texts = {
        "name": listing["name"],
        "subtitle": listing["subtitle"]["text"],
        "promotional_text": promotional(listing),
        "description": paragraphs(listing["description"]),
        "whats_new": paragraphs(listing["whats_new"]),
    }
    for field, limit in LIMITS.items():
        if len(texts[field]) > limit:
            found.append(f"{field} is {len(texts[field])} characters, over {limit}")
    if not texts["whats_new"].strip():
        found.append("What's New is empty")
    notes = paragraphs(listing["review_notes"])
    if len(notes) > REVIEW_LIMIT:
        found.append(f"review notes are {len(notes)} characters, over {REVIEW_LIMIT}")
    keywords = listing["keywords"]
    words = keywords.split(",")
    if len(keywords) > KEYWORDS_LIMIT:
        found.append(f"keywords are {len(keywords)} characters, over {KEYWORDS_LIMIT}")
    if len(set(words)) != len(words) or any(w != w.strip() or not w for w in words):
        found.append("keywords repeat, or have spaces or empty entries around commas")
    if listing["app_privacy"] != "Data Not Collected":
        found.append("the App Privacy answer is not Data Not Collected")
    manifest = root / PRIVACY_MANIFEST
    info = plistlib.loads(manifest.read_bytes()) if manifest.is_file() else {}
    if (
        info.get("NSPrivacyCollectedDataTypes") != []
        or info.get("NSPrivacyTracking") is not False
        or info.get("NSPrivacyTrackingDomains", []) != []
    ):
        found.append(f"{PRIVACY_MANIFEST} does not match Data Not Collected")
    for must in ("Georgia", "Not legal advice."):
        if must not in texts["description"]:
            found.append(f"the description does not say {must!r}")

    for where, sentence in sentences(listing):
        found += tone(where, sentence["text"])
        if not sentence["evidence"] and not sentence["text"].endswith(":"):
            found.append(f"{where}: no evidence for {sentence['text']!r}")
        for item in sentence["evidence"]:
            if (why := check_evidence(item, root)) is not None:
                found.append(f"{where}: {sentence['text']!r}: {why}")
    for where, text in (("name", texts["name"]), ("keywords", keywords)):
        found += tone(where, text)

    files = [s["file"] for s in listing["screenshots"]]
    places = {(root / f).resolve() for f in files}
    images = {hashlib.sha256(p.read_bytes()).hexdigest() for p in places if p.is_file()}
    if len(places) != len(files):
        found.append("a screenshot file is listed more than once")
    if len(images) != len([p for p in places if p.is_file()]):
        found.append("two screenshots are the same image")
    if len(images) < MIN_SHOTS:
        found.append(f"{len(images)} different screenshot images, fewer than {MIN_SHOTS}")
    for shot in listing["screenshots"]:
        path = root / shot["file"]
        if not path.is_file():
            found.append(f"no screenshot {shot['file']}")
            continue
        try:
            width, height, depth, color = png_shape(path)
        except ValueError as error:
            found.append(f"{shot['file']}: {error}")
            continue
        if (width, height) != SHOT_SIZE or depth != 8 or color != 2:
            found.append(
                f"{shot['file']}: {width}x{height}, depth {depth}, color type {color}"
                ", not 1320x2868 8-bit RGB"
            )
    for key in ("support_url", "privacy_policy_url"):
        value = listing.get(key)
        if (final or value is not None) and (why := url_problem(key, value)) is not None:
            found.append(why)
    privacy = listing.get("privacy_policy_url")
    if privacy and (why := about_problem(root / ABOUT_SHEET, privacy)) is not None:
        found.append(why)
    return found


def about_problem(about: Path, privacy: str) -> str | None:
    """The About sheet's code, with its comments taken out, must declare privacyPolicy once as
    this URL, hold one Link, to it, and build or open no other URL. No message prints a URL."""
    if not about.is_file():
        return f"no {ABOUT_SHEET}"
    code = re.sub(r"/\*.*?\*/", "", about.read_text(encoding="utf-8"), flags=re.DOTALL)
    # A line comment is a whole line starting with //, or " // " after code; "https://" is
    # neither.
    code = re.sub(r"(?m)^\s*//.*$|\s//\s.*$", "", code)
    # The code with every string emptied, so a word inside a string is not counted as code.
    bare = re.sub(r'"(?:[^"\\\n]|\\.)*"', '""', code)
    declared = re.findall(
        r'static\s+let\s+privacyPolicy\s*=\s*URL\s*\(\s*string:\s*"([^"]*)"\s*\)\s*!', code
    )
    if declared != [privacy]:
        return f"{ABOUT_SHEET} does not declare privacyPolicy once as the listing's privacy URL"
    link = r'\bLink\s*\(\s*"Privacy policy"\s*,\s*destination:\s*Self\.privacyPolicy\s*\)'
    if len(re.findall(link, code)) != 1 or len(re.findall(r"\bLink\b", bare)) != 1:
        return f"{ABOUT_SHEET} does not hold one Link, to the privacy policy"
    if len(re.findall(r"\bURL\s*\(", bare)) != 1 or re.search(r"\bopenURL\b|\.open\s*\(", bare):
        return f"{ABOUT_SHEET} builds or opens a URL other than privacyPolicy"
    return None


def gate(listing: Listing, root: Path = REPO, final: bool = False) -> Problems:
    """Every problem, the sentence count included, before anything is written."""
    found = problems(listing, root, final)
    counted = len(sentences(listing))
    if counted < MIN_SENTENCES:
        found.append(f"only {counted} sentences read, fewer than {MIN_SENTENCES}")
    return found


def write_copies(wanted: dict[Path, str], found: Problems) -> bool:
    """Writes the paste-ready copies only when the listing has no problems."""
    if found:
        return False
    for path, text in wanted.items():
        path.write_text(text, encoding="utf-8")
    return True


def store_text(listing: Listing) -> str:
    notes = paragraphs(listing["review_notes"])
    description = paragraphs(listing["description"])
    rows = [
        ("Name", listing["name"]),
        ("Subtitle", listing["subtitle"]["text"]),
        ("Promotional text", promotional(listing)),
        ("Keywords", listing["keywords"]),
        ("Support URL", listing["support_url"] or "PENDING: the orchestrator's public page"),
        (
            "Privacy policy URL",
            listing["privacy_policy_url"] or "PENDING: the orchestrator's public page",
        ),
        ("Primary category", listing["primary_category"]),
        ("Secondary category", listing["secondary_category"]),
        ("Copyright", listing["copyright"]),
        ("Price", listing["price"]),
    ]
    out = [
        "# App Store text for Every Heir",
        "",
        "Written by `ios/app-store/check_listing.py --write` from `listing.json`.",
        "Edit the JSON, not this file. Paste each field as it stands.",
        "",
    ]
    for label, value in rows:
        out += [f"## {label} ({len(value)} characters)", "", value, ""]
    out += [f"## Description ({len(description)} characters)", "", description, ""]
    whats_new = paragraphs(listing["whats_new"])
    out += [f"## What's New in This Version ({len(whats_new)} characters)", "", whats_new, ""]
    out += [
        f"## Review notes ({len(notes)} characters)",
        "",
        "The same text is in `review-notes.txt`.",
        "",
    ]
    out += ["## Screenshots (6.9-inch, 1320 x 2868)", ""]
    out += [
        f"{i}. `{s['file'].split('/')[-1]}`: {s['label']}"
        for i, s in enumerate(listing["screenshots"], 1)
    ]
    return "\n".join(out) + "\n"


def copies(listing: Listing) -> dict[Path, str]:
    return {
        STORE_TEXT: store_text(listing),
        REVIEW_NOTES: paragraphs(listing["review_notes"]) + "\n",
    }


def controls(listing: Listing) -> int:
    """Each planted fault must produce a problem. Returns the number that did not."""

    def report(label: str, caught: Problems) -> int:
        print(f"{'ok  ' if caught else 'MISS'} control {label}: {caught[0] if caught else 'none'}")
        return 0 if caught else 1

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        )

    def png(path: Path, width: int, height: int, color: int, shade: int = 0) -> None:
        """A whole, valid PNG of that size: rows of one shade, 8-bit RGB (2) or RGBA (6)."""
        path.parent.mkdir(parents=True, exist_ok=True)
        row = b"\x00" + bytes([shade]) * (width * {2: 3, 6: 4}[color])
        path.write_bytes(
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, color, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height))
            + chunk(b"IEND", b"")
        )

    def edit(change: Callable[[Listing], None]) -> Listing:
        planted = copy.deepcopy(listing)
        change(planted)
        return planted

    def set_subtitle(x: Listing, text: str) -> None:
        x["subtitle"]["text"] = text

    def respell_first_shot(x: Listing) -> None:
        first = x["screenshots"][0]
        folder, _, name = first["file"].rpartition("/")
        spellings = [
            first["file"],
            f"{folder}/./{name}",
            f"{folder}/../{folder.rsplit('/', 1)[-1]}/{name}",
        ]
        x.update(screenshots=[dict(first, file=f) for f in spellings])

    def first_evidence(x: Listing) -> Item:
        item: Item = x["description"][0][0]["evidence"][0]
        return item

    plants: list[tuple[str, Listing, Path]] = [
        (
            "subtitle over 30",
            edit(lambda x: set_subtitle(x, "A worksheet for heirs' land, now")),
            REPO,
        ),
        (
            "an em dash",
            edit(lambda x: set_subtitle(x, f"A worksheet {chr(0x2014)} for land")),
            REPO,
        ),
        ("a semicolon", edit(lambda x: set_subtitle(x, "A worksheet; for land")), REPO),
        ("an AI-tone word", edit(lambda x: set_subtitle(x, "A seamless worksheet")), REPO),
        ("legal advice claimed", edit(lambda x: set_subtitle(x, "Real legal advice")), REPO),
        (
            "evidence text missing",
            edit(lambda x: first_evidence(x).update(has="no such text 7f3a")),
            REPO,
        ),
        ("a sentence with none", edit(lambda x: x["description"][0][0].update(evidence=[])), REPO),
        (
            "an absent pattern found",
            edit(lambda x: x["review_notes"][0][0]["evidence"][0].update(absent="SwiftUI")),
            REPO,
        ),
        (
            "court owners wrong",
            edit(
                lambda x: x["description"][1][1]["evidence"][0]["court_headline"].update(owners=9)
            ),
            REPO,
        ),
        (
            "people dated too early",
            edit(
                lambda x: x["review_notes"][1][1]["evidence"][0].update(
                    court_people_by="1899-01-01"
                )
            ),
            REPO,
        ),
        ("keywords over 100", edit(lambda x: x.update(keywords=x["keywords"] + ",a" * 60)), REPO),
        (
            "What's New over 4000",
            edit(lambda x: x["whats_new"][0][0].update(text="New " * 1001)),
            REPO,
        ),
        ("no What's New", edit(lambda x: x.update(whats_new=[])), REPO),
        (
            "a What's New sentence with none",
            edit(lambda x: x["whats_new"][0][0].update(evidence=[])),
            REPO,
        ),
        ("two screenshots", edit(lambda x: x.update(screenshots=x["screenshots"][:2])), REPO),
        (
            "one screenshot listed three times",
            edit(lambda x: x.update(screenshots=[x["screenshots"][0]] * 3)),
            REPO,
        ),
        ("one screenshot under three spellings", edit(respell_first_shot), REPO),
    ]
    missed = 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        # A copy of the repo's evidence files under a temporary root, with planted screenshots.
        for _, sentence in sentences(listing):
            for item in sentence["evidence"]:
                if "file" in item:
                    target = root / item["file"]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(
                        (REPO / item["file"]).read_text(encoding="utf-8"), encoding="utf-8"
                    )
                if "absent" in item:
                    for f in (REPO / item["in"]).rglob("*.swift"):
                        target = root / f.relative_to(REPO)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
        for kept in (ABOUT_SHEET, PRIVACY_MANIFEST):
            target = root / kept
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((REPO / kept).read_bytes())
        shots = [root / s["file"] for s in listing["screenshots"]]
        for shade, shot in enumerate(shots):
            png(shot, *SHOT_SIZE, 2, shade)
        if problems(listing, root, final=False):
            print("control setup: the clean copy already has problems", file=sys.stderr)
            return len(plants) + 3
        png(shots[0], 1290, 2796, 2)
        plants.append(("a 6.7-inch screenshot", listing, root))
        for label, planted, where in plants:
            caught = problems(planted, where)
            missed += report(label, caught)
        png(shots[0], *SHOT_SIZE, 6)
        caught = problems(listing, root)
        missed += report("a screenshot with alpha", caught)
        png(shots[0], *SHOT_SIZE, 2)
        whole = shots[0].read_bytes()
        shots[0].write_bytes(whole[: len(whole) // 2] + whole[-12:])
        missed += report("a cut-off screenshot", problems(listing, root))
        shots[0].write_bytes(whole[:-12])
        missed += report("a screenshot with no IEND", problems(listing, root))
        interlaced = bytearray(whole)
        interlaced[28] = 1  # the interlace byte, with its CRC made right again
        interlaced[29:33] = struct.pack(">I", zlib.crc32(bytes(interlaced[12:29])))
        shots[0].write_bytes(bytes(interlaced))
        missed += report("an interlaced screenshot", problems(listing, root))
        header = whole[:33]
        shots[0].write_bytes(header + chunk(b"IEND", b""))
        missed += report("a screenshot with no image data", problems(listing, root))
        row = b"\x07" + bytes(SHOT_SIZE[0] * 3)
        shots[0].write_bytes(
            header + chunk(b"IDAT", zlib.compress(row * SHOT_SIZE[1])) + chunk(b"IEND", b"")
        )
        missed += report("a screenshot with a bad row filter", problems(listing, root))
        shots[0].write_bytes(whole)
        shots[1].unlink()
        missed += report("a missing screenshot", problems(listing, root))
        png(shots[1], *SHOT_SIZE, 2, 1)
        shots[1].write_bytes(whole)
        missed += report("the same image under two names", problems(listing, root))
        png(shots[1], *SHOT_SIZE, 2, 1)
        for at, label in ((26, "compression"), (27, "filter")):
            header_plant = bytearray(whole)
            header_plant[at] = 1
            header_plant[29:33] = struct.pack(">I", zlib.crc32(bytes(header_plant[12:29])))
            shots[0].write_bytes(bytes(header_plant))
            missed += report(f"a screenshot with {label} method 1", problems(listing, root))
        shots[0].write_bytes(whole)
        planted_manifest = root / PRIVACY_MANIFEST
        clean_manifest = planted_manifest.read_bytes()
        info = plistlib.loads(clean_manifest)
        info["NSPrivacyCollectedDataTypes"] = [{"NSPrivacyCollectedDataType": "Name"}]
        planted_manifest.write_bytes(plistlib.dumps(info))
        missed += report("a manifest that collects data", problems(listing, root))
        planted_manifest.write_bytes(clean_manifest)
        url_plants: list[tuple[str, dict[str, str | None]]] = [
            ("--final with no URLs", {"support_url": None, "privacy_policy_url": None}),
            ("a bare https://", {"support_url": "https://"}),
            ("an http URL", {"support_url": "http://every-heir-privacy.vercel.app/support"}),
            ("a URL with no page path", {"support_url": "https://every-heir-privacy.vercel.app/"}),
            ("a space in the host", {"support_url": "https://every-heir priv.vercel.app/support"}),
            ("a trailing space", {"support_url": "https://every-heir-privacy.vercel.app/support "}),
            ("a loopback address", {"support_url": "https://127.0.0.1/support"}),
            ("a 64-character label", {"support_url": f"https://{'a' * 64}.example.com/support"}),
        ]
        for label, urls in url_plants:

            def set_urls(x: Listing, u: dict[str, str | None] = urls) -> None:
                x.update(u)

            planted = edit(set_urls)
            caught = [p for p in problems(planted, root, final=True) if "url" in p]
            missed += report(label, caught)
        secret = "s3cr3t-7f3a"
        for key in ("support_url", "privacy_policy_url"):
            for label, url in (
                ("a password", f"https://me:{secret}@example.com/s"),
                ("a password with a slash", f"https://me:{secret}/x@example.com/s"),
            ):
                for final in (True, False):

                    def set_key(x: Listing, k: str = key, u: str = url) -> None:
                        x[k] = u

                    found = gate(edit(set_key), root, final=final)
                    caught = [p for p in found if key in p]
                    leaked = any(secret in p for p in found)
                    mode = "--final" if final else "--write"
                    missed += report(
                        f"{key} with {label}, {mode}, not printed", [] if leaked else caught
                    )

        about = root / ABOUT_SHEET
        clean_about = about.read_text(encoding="utf-8")
        privacy = "https://every-heir-privacy.vercel.app/privacy"
        linked = edit(lambda x: x.update(privacy_policy_url=privacy))
        live = 'Link("Privacy policy", destination: Self.privacyPolicy)'
        url_line = f'static let privacyPolicy = URL(string: "{privacy}")!'
        if live not in clean_about or url_line not in clean_about:
            print("control setup: the About sheet does not hold its link lines", file=sys.stderr)
            return missed + 1
        about_plants = [
            (
                "an About sheet with another privacy URL",
                clean_about.replace(privacy, privacy + "x"),
            ),
            (
                "an About link pointed elsewhere, the real line in a comment",
                clean_about.replace(
                    live,
                    'Link("Privacy policy", destination: URL(string: "https://x.example/p")!)'
                    f" // {live}",
                ),
            ),
            (
                "an About Link spelled with a space to another page, the real one in /* */",
                clean_about.replace(
                    live,
                    'Link ("Privacy policy", destination: URL(string: "https://x.example/p")!)'
                    f" /* {live} */",
                ),
            ),
            (
                "an About sheet that builds another URL",
                clean_about.replace(
                    url_line,
                    f'{url_line}\n    static let other = URL(string: "https://x.example/p")!',
                ),
            ),
            (
                "an About URL in a comment only",
                clean_about.replace(
                    url_line,
                    f'static let privacyPolicy = URL(string: "https://x.example/p")! // {url_line}',
                ),
            ),
        ]
        for label, text in about_plants:
            about.write_text(text, encoding="utf-8")
            missed += report(
                label, [p for p in problems(linked, root) if "About" in p or "AboutSheet" in p]
            )
        about.write_text(clean_about, encoding="utf-8")

        few = edit(lambda x: x.update(review_notes=[], description=x["description"][:1]))
        if len(sentences(few)) >= MIN_SENTENCES:
            print("control setup: the trimmed listing still has enough sentences", file=sys.stderr)
            return missed + 1
        missed += report(
            "fewer sentences than the floor",
            [p for p in gate(few, root) if "sentences read" in p],
        )

        target = root / "copy.md"
        wrote = write_copies({target: "text"}, ["a planted problem"])
        missed += report(
            "--write with a problem writes nothing", [] if wrote or target.exists() else ["refused"]
        )
    return missed


def main(argv: list[str]) -> int:
    modes = {"--write", "--final", "--controls"}
    if len(argv) > 2 or (len(argv) == 2 and argv[1] not in modes):
        print(__doc__, file=sys.stderr)
        return 2
    mode = argv[1] if len(argv) == 2 else None
    listing = json.loads(LISTING.read_text(encoding="utf-8"))
    if mode == "--controls":
        missed = controls(listing)
        print(f"{missed} control(s) missed" if missed else "every control failed as planted")
        return 1 if missed else 0
    found = gate(listing, final=mode == "--final")
    wanted = copies(listing)
    if mode == "--write":
        if write_copies(wanted, found):
            for path in wanted:
                print(f"wrote {path.relative_to(REPO)}")
        else:
            print("nothing written: fix the problems first")
    else:
        for path, text in wanted.items():
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                found.append(f"{path.relative_to(REPO)} is not current: run --write")
    for problem in found:
        print(f"FAIL {problem}")
    print(f"{len(sentences(listing))} sentences, each with its evidence; {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
