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
