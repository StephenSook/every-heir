"""Extract slicing: every anchor and cut marker must occur exactly once, and catchlines drop."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
HTML = """
<h3 id="s1"><b>1-1. Catchline words.</b></h3>
<ol><li id="s1a">Statute words one.</li><li id="s1b">Statute words two.</li></ol>
<p>History. Enacted somewhere.</p>
<h4 id="s1-comment"><b>COMMENT</b></h4><p>Commentary words.</p>
<h4 id="s1-end">END</h4>
"""


def load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "fetch_sources", ROOT / "scripts/fetch_sources.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fs = load()


def test_statute_extract_drops_the_catchline_and_everything_from_history_on() -> None:
    spec = {"from_id": "s1", "to_id": "s1-comment", "after_heading": True, "cut_before": "History."}
    assert fs.extract_text(HTML, spec) == "Statute words one. Statute words two.\n"


def test_a_plain_extract_keeps_its_heading() -> None:
    spec = {"from_id": "s1-comment", "to_id": "s1-end"}
    assert fs.extract_text(HTML, spec) == "COMMENT Commentary words.\n"


def test_a_missing_anchor_fails() -> None:
    with pytest.raises(ValueError, match="occurs 0 times"):
        fs.extract_text(HTML, {"from_id": "nope", "to_id": "s1-end"})


def test_a_repeated_anchor_fails() -> None:
    doubled = HTML + '<p id="s1-end">again</p>'
    with pytest.raises(ValueError, match="occurs 2 times"):
        fs.extract_text(doubled, {"from_id": "s1", "to_id": "s1-end"})


def test_a_cut_marker_that_is_missing_or_repeated_fails() -> None:
    spec = {"from_id": "s1", "to_id": "s1-end", "after_heading": True, "cut_before": "words"}
    with pytest.raises(ValueError, match="cut marker"):
        fs.extract_text(HTML, spec)
    spec["cut_before"] = "Repealed."
    with pytest.raises(ValueError, match="occurs 0 times"):
        fs.extract_text(HTML, spec)


SCAN = """Section 1. The right of dower is
hereby abolished.

Page 124

 Section 2. Title 31 is repealed.  Approved March 26, 1969.    NEXT ACT HEADING."""


def test_a_text_extract_runs_from_its_start_marker_to_its_end_marker() -> None:
    spec = {
        "from_text": "Section 1.",
        "to_text": "NEXT ACT HEADING.",
        "drop_lines_matching": r"Page \d+",
    }
    assert fs.extract_text(SCAN, spec) == (
        "Section 1. The right of dower is hereby abolished. Section 2. Title 31 is repealed."
        " Approved March 26, 1969.\n"
    )


def test_page_lines_stay_unless_asked_to_drop() -> None:
    spec = {"from_text": "Section 1.", "to_text": "NEXT ACT HEADING."}
    assert "Page 124" in fs.extract_text(SCAN, spec)


def test_text_markers_must_each_occur_once_and_in_order() -> None:
    with pytest.raises(ValueError, match="occurs 2 times"):
        fs.extract_text(SCAN, {"from_text": "Section", "to_text": "NEXT ACT HEADING."})
    with pytest.raises(ValueError, match="comes before"):
        fs.extract_text(SCAN, {"from_text": "Section 2.", "to_text": "Section 1."})


VOLUME = """No. 138 (House Bill No. 1). An Act about roads. Section 1. Roads are kept.
Approved March 1, 1969.  No. 139 (House Bill No. 303). An Act to abolish the right of dower.
Be it enacted:  Section 1. The right of dower is hereby abolished.  Section 2. Title 31 is
repealed.  Approved March 26, 1969.    NEXT ACT HEADING."""
ACT_139 = {"from_text": "No. 139 (House Bill No. 303).", "to_text": "NEXT ACT HEADING."}


def test_inner_markers_cut_the_operative_sections_out_of_one_act() -> None:
    """'Section 1.' occurs in two acts of the volume, but once inside act 139, so the inner
    markers find it there. The caption, enacting clause and approval line are left out."""
    spec = {**ACT_139, "inner_from": "Section 1.", "inner_to": "Approved"}
    assert fs.extract_text(VOLUME, spec) == (
        "Section 1. The right of dower is hereby abolished. Section 2. Title 31 is repealed.\n"
    )


def test_an_inner_start_with_no_inner_end_runs_to_the_end_of_the_act() -> None:
    spec = {**ACT_139, "inner_from": "Approved"}
    assert fs.extract_text(VOLUME, spec) == "Approved March 26, 1969.\n"


def test_inner_markers_must_each_occur_once_inside_the_act() -> None:
    with pytest.raises(ValueError, match="occurs 2 times"):
        fs.extract_text(VOLUME, {**ACT_139, "inner_from": "Section"})


def test_a_snippet_source_is_never_fetched_and_its_file_is_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Search snippets can't be downloaded again as one document, so the committed file is the
    source: its bytes must keep the SHA-256 the manifest pins."""
    import hashlib

    def no_fetch(url: str) -> bytes:
        raise AssertionError(f"fetched {url}")

    monkeypatch.setattr(fs, "REPO", tmp_path)
    monkeypatch.setattr(fs, "fetch", no_fetch)
    body = b'{"snippets": []}\n'
    (tmp_path / "s.json").write_bytes(body)
    source = {
        "id": "x",
        "url": "https://example.invalid/feed",
        "store": "snippets",
        "path": "s.json",
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
    }
    assert fs.process(source, write=True) == []
    (tmp_path / "s.json").write_bytes(b'{"snippets": ["changed"]}\n')
    assert fs.process(source, write=False) == [
        "x: committed snippet file differs from the SHA-256 the manifest pins"
    ]


def test_only_picks_the_named_sources_and_refuses_an_unknown_one() -> None:
    manifest = {"sources": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}
    assert [s["id"] for s in fs.chosen(manifest, ["c", "a"])] == ["a", "c"]
    assert [s["id"] for s in fs.chosen(manifest, [])] == ["a", "b", "c"]
    with pytest.raises(SystemExit, match="no source with id d"):
        fs.chosen(manifest, ["d"])


def test_a_pdf_source_re_extracts_its_text_when_the_origin_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A refresh that records a new PDF hash must also write that PDF's text, or the next check
    would pass a stale text against the new pin."""
    origin = {"body": b"%PDF-1 FIRST STATUTE"}
    monkeypatch.setattr(fs, "REPO", tmp_path)
    monkeypatch.setattr(fs, "fetch", lambda url: origin["body"])
    monkeypatch.setattr(fs, "pdf_text", lambda body: body.decode()[7:] + "\n")
    monkeypatch.setattr(fs, "pdf_tool", lambda: "pdftotext 26.04.0 -layout")
    source = {
        "id": "act",
        "url": "https://example.invalid/act.pdf",
        "content_check": "pdf",
        "store": "pdf-text",
        "path": "act.txt",
    }
    assert fs.process(source, write=True) == []
    assert (tmp_path / "act.txt").read_text() == "FIRST STATUTE\n"
    origin["body"] = b"%PDF-1 AMENDED STATUTE"
    changed = fs.process(dict(source), write=False)
    assert len(changed) == 1 and "origin bytes changed" in changed[0]
    assert (tmp_path / "act.txt").read_text() == "FIRST STATUTE\n"
    refreshed = fs.process(source, write=True)
    assert len(refreshed) == 1 and "origin bytes changed" in refreshed[0]
    assert (tmp_path / "act.txt").read_text() == "AMENDED STATUTE\n"
    assert fs.process(source, write=False) == []


def test_a_first_pdf_pin_extracts_fresh_text_even_over_an_old_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no origin hash pinned yet, nothing ties an existing text file to this PDF."""
    import hashlib

    stale = "FIRST STATUTE\n"
    (tmp_path / "act.txt").write_text(stale)
    monkeypatch.setattr(fs, "REPO", tmp_path)
    monkeypatch.setattr(fs, "fetch", lambda url: b"%PDF-1 AMENDED STATUTE")
    monkeypatch.setattr(fs, "pdf_text", lambda body: body.decode()[7:] + "\n")
    monkeypatch.setattr(fs, "pdf_tool", lambda: "pdftotext 26.04.0 -layout")
    source = {
        "id": "act",
        "url": "https://example.invalid/act.pdf",
        "content_check": "pdf",
        "store": "pdf-text",
        "path": "act.txt",
        "text_sha256": hashlib.sha256(stale.encode()).hexdigest(),
    }
    assert fs.process(source, write=True) == []
    assert (tmp_path / "act.txt").read_text() == "AMENDED STATUTE\n"
    assert source["text_sha256"] == hashlib.sha256(b"AMENDED STATUTE\n").hexdigest()


def test_check_refuses_a_pdf_source_with_no_origin_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Before the first pin nothing ties the text to the PDF, so --check can't call it ok."""
    import hashlib

    stale = "FIRST STATUTE\n"
    (tmp_path / "act.txt").write_text(stale)
    monkeypatch.setattr(fs, "REPO", tmp_path)
    monkeypatch.setattr(fs, "fetch", lambda url: b"%PDF-1 AMENDED STATUTE")
    source = {
        "id": "act",
        "url": "https://example.invalid/act.pdf",
        "content_check": "pdf",
        "store": "pdf-text",
        "path": "act.txt",
        "text_sha256": hashlib.sha256(stale.encode()).hexdigest(),
    }
    problems = fs.process(source, write=False)
    assert problems == ["act: no origin hash pinned yet: run without --check to pin and extract"]


def test_an_extraction_records_the_extractor_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fs, "REPO", tmp_path)
    monkeypatch.setattr(fs, "fetch", lambda url: b"%PDF-1 STATUTE")
    monkeypatch.setattr(fs, "pdf_text", lambda body: "STATUTE\n")
    monkeypatch.setattr(fs, "pdf_tool", lambda: "pdftotext 26.04.0 -layout")
    source = {
        "id": "act",
        "url": "https://example.invalid/act.pdf",
        "content_check": "pdf",
        "store": "pdf-text",
        "path": "act.txt",
    }
    assert fs.process(source, write=True) == []
    assert source["extracted_with"] == "pdftotext 26.04.0 -layout"
