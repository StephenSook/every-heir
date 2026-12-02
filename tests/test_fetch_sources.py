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
