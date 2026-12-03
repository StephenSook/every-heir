"""The quote checker matches a quote against the committed source text with only whitespace
collapsed: no spelling, case, punctuation or OCR repair, so a quote is the source's own text."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from everyheir.quotes import check_quote, manifest_files, reading_text
from everyheir.rules import REPO_ROOT

SOURCE = "cap-ga-157-183"
FILE = next(p for p, e in manifest_files(REPO_ROOT).items() if e.source_id == SOURCE)
# The CAP text layer of Reed v. Norman reads "ease" where the printed opinion means "case".
OCR = "If she did, the plaintiffs in this ease are entitled to recover a three-eighths interest"


def problems(text: str) -> list[str]:
    return check_quote(REPO_ROOT, FILE, SOURCE, text)


def test_a_quote_that_keeps_the_scans_ocr_error_matches() -> None:
    assert problems(OCR) == []


def test_the_corrected_spelling_does_not_match() -> None:
    assert problems(OCR.replace("this ease", "this case")) == [
        f"quote not found verbatim in {FILE}"
    ]


def test_only_whitespace_is_collapsed() -> None:
    assert problems(OCR.replace(" ", "\n   ")) == []
    assert problems(OCR.upper()) != []
    assert problems(OCR.replace("three-eighths", "three eighths")) != []


# Two saved search snippets, as Google Books prints them: OCR spacing around punctuation, and
# "..." where the snippet skips text.
SNIPPETS = [
    "... 53-4-2 . Rules of inheritance generally . ( 1 ) Upon the death of the husband without"
    " lineal descendants , the wife is his sole heir and upon the ...",
    "... the wife shall have a child's part , unless the shares exceed five in number ... in"
    " which case the wife shall have one - fifth part of the estate ; ( 3 ) ...",
]
OCR_RULE = "google-ocr-spacing"


def snippet_root(tmp_path: Path) -> tuple[Path, str]:
    body = json.dumps({"volume": "V", "snippets": [{"text": t} for t in SNIPPETS]}).encode()
    path = "sources/snip/v.json"
    (tmp_path / "sources" / "snip").mkdir(parents=True)
    (tmp_path / path).write_bytes(body)
    source = {
        "id": "snip",
        "title": "A snippet source",
        "kind": "statute",
        "url": "https://example.invalid/feed",
        "store": "snippets",
        "path": path,
        "span": "statute",
        "reading": OCR_RULE,
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
    }
    manifest = {"sources": [source]}
    (tmp_path / "sources" / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path, path


def test_a_snippet_quote_must_sit_inside_one_fragment(tmp_path: Path) -> None:
    root, path = snippet_root(tmp_path)
    missing = [f"quote not found verbatim in {path}"]
    inside = "the wife shall have a child's part , unless the shares exceed five in number"
    assert check_quote(root, path, "snip", inside) == []
    assert check_quote(root, path, "snip", "( 1 ) Upon the death of the husband") == []
    across_a_gap = "unless the shares exceed five in number in which case the wife"
    assert check_quote(root, path, "snip", across_a_gap) == missing
    assert check_quote(root, path, "snip", "five in number \u241e in which case") == missing
    across_snippets = "his sole heir and upon the the wife shall have"
    assert check_quote(root, path, "snip", across_snippets) == missing
    assert check_quote(root, path, "snip", "( 1 ) Upon the death of the wife") == missing


def test_a_snippet_source_carries_its_reading_rule(tmp_path: Path) -> None:
    root, path = snippet_root(tmp_path)
    entry = manifest_files(root)[path]
    assert (entry.source_id, entry.span, entry.reading) == ("snip", "statute", OCR_RULE)
    assert manifest_files(REPO_ROOT)[FILE].reading == ""


def test_the_ocr_spacing_rule_closes_up_spaces_and_changes_nothing_else() -> None:
    condition = "( 2 ) If , upon the death of the husband , there are children or rep- resentatives"
    assert reading_text(condition, OCR_RULE) == (
        "(2) If, upon the death of the husband, there are children or representatives"
    )
    floor = "in which case the wife shall have one - fifth part of the estate ;"
    assert reading_text(floor, OCR_RULE) == (
        "in which case the wife shall have one-fifth part of the estate;"
    )
    assert reading_text(floor) == floor
    for text in (condition, floor, *SNIPPETS):
        joined = reading_text(text)
        assert "".join(reading_text(text, OCR_RULE).split()) == "".join(joined.split())


def test_an_unknown_reading_rule_is_refused() -> None:
    with pytest.raises(ValueError, match="no reading rule named made-up"):
        reading_text("x", "made-up")


def test_a_quotes_reading_text_follows_its_sources_rule(tmp_path: Path) -> None:
    from everyheir import rules

    root, path = snippet_root(tmp_path)
    text = "( 1 ) Upon the death of the husband without lineal descendants , the wife"
    q = {"id": "q", "source": "snip", "file": path, "text": text, "cite": "c"}
    quote = rules._quote(q, manifest_files(root))
    assert quote.text == text
    assert (
        quote.reading_text
        == "(1) Upon the death of the husband without lineal descendants, the wife"
    )
