"""The quote checker matches a quote against the committed source text with only whitespace
collapsed: no spelling, case, punctuation or OCR repair, so a quote is the source's own text."""

from __future__ import annotations

from everyheir.quotes import check_quote, manifest_files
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
