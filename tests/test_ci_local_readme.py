"""Keep the local CI command's Node requirement in sync with the web guide."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_ci_local_sentence_names_the_web_node_requirement() -> None:
    web_readme = (ROOT / "web" / "README.md").read_text(encoding="utf-8")
    requirement = re.search(
        r"^Run these commands from `web/` with (Node \d+(?:\.\d+)* or later)\b",
        web_readme,
        re.MULTILINE,
    )
    assert requirement is not None, "The web README must name the minimum Node version."

    readme = (ROOT / "docs" / "ci.md").read_text(encoding="utf-8")
    command = re.search(r"^`bash scripts/ci_local\.sh` [^\n]+", readme, re.MULTILINE)
    assert command is not None, "docs/ci.md must name the local CI command."
    assert "[docs/ci.md](docs/ci.md)" in (ROOT / "README.md").read_text(encoding="utf-8")
    sentence = command[0].split(". ", 1)[0]
    assert requirement[1] in sentence
