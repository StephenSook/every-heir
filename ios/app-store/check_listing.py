"""Check the App Store text in ios/app-store/listing.json, and write the paste-ready copy.

    uv run python ios/app-store/check_listing.py             # check; the copies must be current
    uv run python ios/app-store/check_listing.py --write     # write STORE-TEXT.md, review-notes.txt
    uv run python ios/app-store/check_listing.py --final     # also: URLs set, screenshots present
    uv run python ios/app-store/check_listing.py --controls  # prove each check can fail

listing.json holds every sentence of the store text with its evidence, so a sentence cannot
claim what the app does not do:

- {"file": path, "has": text}: the file holds that exact text.
- {"absent": regex, "in": folder}: no Swift file under the folder matches (at least one is read).
- {"court_headline": {...}}: the court family's export has that many owners on that date and
  that smallest share.
- {"court_people_by": date}: every person in the court family is known alive on, or died by,
  that date, so each was born by then.

Only a line that ends in ":" (a lead-in to steps) may carry no evidence. The checks also hold
Apple's limits (name and subtitle 30, promotional text 170, description 4000, keywords 100,
review notes 4000), keep out dashes, curly quotes, semicolons and the AI-tone words, and allow
"legal advice" only as "Not legal advice" or "not legal advice". Screenshots must be 1320 x 2868
PNGs, 8-bit RGB with no alpha. It exits 1 on any problem.
"""

from __future__ import annotations

import copy
import json
import plistlib
import re
import struct
import sys
import tempfile
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
LISTING = HERE / "listing.json"
STORE_TEXT = HERE / "STORE-TEXT.md"
REVIEW_NOTES = HERE / "review-notes.txt"
EXPORT = REPO / "data" / "export" / "reed-v-norman.json"
PRIVACY_MANIFEST = Path("ios/EveryHeir/PrivacyInfo.xcprivacy")

LIMITS = {"name": 30, "subtitle": 30, "promotional_text": 170, "description": 4000}
KEYWORDS_LIMIT = 100
REVIEW_LIMIT = 4000
SHOT_SIZE = (1320, 2868)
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
    head = path.read_bytes()[:33]
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise ValueError("not a PNG")
    width, height, depth, color = struct.unpack(">IIBB", head[16:26])
    return width, height, depth, color


def problems(listing: Listing, root: Path = REPO, final: bool = False) -> Problems:
    found: Problems = []
    texts = {
        "name": listing["name"],
        "subtitle": listing["subtitle"]["text"],
        "promotional_text": promotional(listing),
        "description": paragraphs(listing["description"]),
    }
    for field, limit in LIMITS.items():
        if len(texts[field]) > limit:
            found.append(f"{field} is {len(texts[field])} characters, over {limit}")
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

    for shot in listing["screenshots"]:
        path = root / shot["file"]
        if not path.is_file():
            if final:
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
    if final:
        for key in ("support_url", "privacy_policy_url"):
            if not str(listing.get(key) or "").startswith("https://"):
                found.append(f"{key} is not set to an https URL")
    return found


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

    def png(path: Path, width: int, height: int, color: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(
            b"\x89PNG\r\n\x1a\n"
            + b"\x00\x00\x00\x0dIHDR"
            + struct.pack(">IIBB", width, height, 8, color)
            + bytes(7)
        )

    def edit(change: Callable[[Listing], None]) -> Listing:
        planted = copy.deepcopy(listing)
        change(planted)
        return planted

    def set_subtitle(x: Listing, text: str) -> None:
        x["subtitle"]["text"] = text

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
        shots = [root / s["file"] for s in listing["screenshots"]]
        for shot in shots:
            png(shot, *SHOT_SIZE, 2)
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
        planted_manifest = root / PRIVACY_MANIFEST
        clean_manifest = planted_manifest.read_bytes()
        info = plistlib.loads(clean_manifest)
        info["NSPrivacyCollectedDataTypes"] = [{"NSPrivacyCollectedDataType": "Name"}]
        planted_manifest.write_bytes(plistlib.dumps(info))
        missed += report("a manifest that collects data", problems(listing, root))
        planted_manifest.write_bytes(clean_manifest)
        caught = problems(listing, root, final=True)
        url_caught = [p for p in caught if "url" in p]
        missed += report("--final with no URLs", url_caught)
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
    found = problems(listing, final=mode == "--final")
    wanted = copies(listing)
    if mode == "--write":
        for path, text in wanted.items():
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(REPO)}")
    else:
        for path, text in wanted.items():
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                found.append(f"{path.relative_to(REPO)} is not current: run --write")
    counted = len(sentences(listing))
    for problem in found:
        print(f"FAIL {problem}")
    if counted < 20:
        print(f"FAIL only {counted} sentences read")
        return 1
    print(f"{counted} sentences, each with its evidence; {len(found)} problem(s)")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
