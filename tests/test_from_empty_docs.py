"""README.md and docs/family-format.md state how many calls in vectors/from-empty.json the
engine refuses, counted from the vector itself so the docs cannot drift from it."""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("doc_path", ["docs/engine.md", "docs/family-format.md"])
def test_from_empty_docs_count_refused_calls(doc_path: str) -> None:
    vector = json.loads((ROOT / "vectors/from-empty.json").read_text(encoding="utf-8"))
    refused = sum("refused" in step["expect"] for step in vector["steps"])
    calls = "call" if refused == 1 else "calls"
    doc = (ROOT / doc_path).read_text(encoding="utf-8")
    assert f"{refused} {calls} the engine refuses" in doc, (
        f"{doc_path} must report {refused} refused calls from the vector"
    )
