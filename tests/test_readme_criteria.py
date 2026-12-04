"""The README's "Judging criteria at a glance" block: the Official Rules' five criteria in order,
with their points, as docs/JUDGES.md has them, each pointing at a README section or a repo file
that exists. It sits near the top, before the use case, so a judge meets it first."""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
HEADING = "### Judging criteria at a glance"


def judges() -> Any:
    spec = importlib.util.spec_from_file_location(
        "judges", Path(__file__).with_name("test_judges.py")
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation dropped, spaces to hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def block() -> str:
    text = README.read_text(encoding="utf-8")
    assert HEADING in text
    return text.split(HEADING, 1)[1].split("\n#", 1)[0]


def test_the_block_comes_before_the_use_case() -> None:
    text = README.read_text(encoding="utf-8")
    assert text.index(HEADING) < text.index("\n## Use case")


def test_the_block_lists_the_rules_five_in_order() -> None:
    rows = [r for r in block().splitlines() if r.startswith("| ") and "(" in r.split("|")[1]]
    found = [re.fullmatch(r" (.+) \((\d+)\) ", r.split("|")[1]) for r in rows]
    assert [(m[1], int(m[2])) for m in found if m] == judges().CRITERIA


def test_every_anchor_is_a_readme_heading() -> None:
    headings = {
        slug(line.lstrip("#"))
        for line in README.read_text(encoding="utf-8").splitlines()
        if line.startswith("#")
    }
    anchors = re.findall(r"\]\(#([^)]+)\)", block())
    assert anchors
    assert [a for a in anchors if a not in headings] == []


def test_every_repo_link_resolves() -> None:
    links = [
        link for link in re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", block()) if "://" not in link
    ]
    assert links
    assert [link for link in links if not (REPO_ROOT / link).exists()] == []


def test_a_slug_drops_punctuation() -> None:
    assert slug(" J. C. Reed's two paths") == "j-c-reeds-two-paths"
    assert slug(" Keyless quick start, without Docker") == "keyless-quick-start-without-docker"
