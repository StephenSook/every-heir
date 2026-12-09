"""docs/JUDGES.md: the three-minute judge itinerary. Every page link is a route the page's own
end-to-end test opens, every repo link resolves, every command is one the README runs in its own
tests, the expected line is the README's, and the criteria are the Official Rules' five."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from everyheir.rules import REPO_ROOT

DOC = REPO_ROOT / "docs" / "JUDGES.md"
README = REPO_ROOT / "README.md"
PAGE = "https://every-heir.vercel.app/"
REPO = "https://github.com/StephenSook/every-heir"
# Official Rules, Section 5, in order, with their points.
CRITERIA = [
    ("Relate and connected context", 30),
    ("Functionality and completeness", 25),
    ("Usefulness", 20),
    ("Documentation and reproducibility", 15),
    ("Creativity", 10),
]


def text() -> str:
    return DOC.read_text(encoding="utf-8")


def fences(value: str) -> list[str]:
    return re.findall(r"```[a-z]*\n(.*?)```", value, flags=re.S)


def test_every_page_link_is_a_route_the_page_test_opens() -> None:
    routes = re.findall(re.escape(PAGE) + r"(#[^)\s]*)", text())
    assert len(routes) >= 4
    tested = "".join(
        (REPO_ROOT / "web" / "tests" / "e2e" / f).read_text(encoding="utf-8")
        for f in ("judge.e2e.ts", "shell.e2e.ts")
    )
    for route in routes:
        assert f"'{route}'" in tested, route


def heading_slugs(markdown: str) -> set[str]:
    slugs = set()
    for heading in re.findall(r"(?m)^#+ (.+)$", markdown):
        slug = re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-")
        slugs.add(slug)
    return slugs


def test_every_repo_link_resolves() -> None:
    links = re.findall(r"\]\((?!https?://)([^)#]*)(#[^)]*)?\)", text())
    assert len(links) >= 4
    for path, anchor in links:
        target = (DOC.parent / path).resolve() if path else DOC
        assert target.exists(), path
        if anchor:
            assert target.suffix == ".md", path
            assert anchor[1:] in heading_slugs(target.read_text(encoding="utf-8")), (path, anchor)


def test_every_command_is_one_the_readme_runs() -> None:
    readme = "\n".join(
        path.read_text(encoding="utf-8") for path in (README, DOC.parent / "try-it.md")
    )
    commands = [line for block in fences(text()) for line in block.splitlines() if line]
    commands = [c for c in commands if not c.startswith("Held-out test (")]
    assert f"git clone {REPO} && cd every-heir" in commands
    commands.remove(f"git clone {REPO} && cd every-heir")
    assert len(commands) >= 3
    for command in commands:
        assert command in readme, command


def test_the_expected_line_is_the_readmes() -> None:
    readme = README.read_text(encoding="utf-8")
    expected = readme.split("<!-- JUDGE-EXPECTED:START -->", 1)[1].split("<!-- JUDGE-EXPECTED")[0]
    (line,) = [x for x in expected.splitlines() if x.startswith("Held-out test (")]
    assert line in text()


def test_the_criteria_are_the_rules_five_in_order() -> None:
    rows = [r for r in text().splitlines() if r.startswith("| ") and "(" in r.split("|")[1]]
    found = [re.fullmatch(r" (.+) \((\d+)\) ", r.split("|")[1]) for r in rows]
    assert [(m[1], int(m[2])) for m in found if m] == CRITERIA


def test_the_guide_names_the_page_states_and_says_not_legal_advice() -> None:
    first = text().split("\n## ", 1)[0]
    assert (
        "The page covers land in Georgia, Florida, New York, North Carolina, South Carolina, Texas,"
        " Virginia and Alabama." in first
    )
    assert "not legal advice" in first


@pytest.mark.parametrize("mark", [chr(0x2014), chr(0x2013), ";"])
def test_no_dashes_or_semicolons_outside_code(mark: str) -> None:
    prose = re.sub(r"```.*?```", "", text(), flags=re.S)
    assert mark not in prose


def test_the_ledger_covers_the_itinerary() -> None:
    ledger = (REPO_ROOT / "claims" / "claims.yml").read_text(encoding="utf-8")
    assert ledger.count('surface: "docs/JUDGES.md"') >= 8
    assert Path(DOC).is_file()


def test_a_judge_without_uv_gets_the_pip_forms() -> None:
    """judge-demo.sh builds .venv-pip when uv isn't installed, so the later steps say how to run
    from it."""
    demo = (REPO_ROOT / "scripts" / "judge-demo.sh").read_text(encoding="utf-8")
    assert ".venv-pip/bin/everyheir" in demo
    text = " ".join(DOC.read_text(encoding="utf-8").split())
    assert "Without uv, run `.venv-pip/bin/python scripts/verify.py` after step 2." in text
    assert "Without uv, use `.venv-pip/bin/everyheir` in place of `uv run everyheir`." in text


def test_step_3_points_to_the_three_newer_questions() -> None:
    """The law walk, the owner route and the court check, each a try-it.md section that runs
    its command as printed (tests/test_law_walk.py, tests/test_owner_route.py,
    tests/test_court_opinions.py)."""
    step = text().split("## 3. Ask the store yourself", 1)[1].split("\n## ", 1)[0]
    flat = " ".join(step.split())
    for link in (
        "[the shares and owners that rest on a statute line]"
        "(try-it.md#walk-from-the-law-to-the-owners)",
        "[how the records link each owner to the first holder]"
        "(try-it.md#how-each-owner-is-linked-to-the-first-holder)",
        "[every figure the court opinions state beside the engine's share, in Cypher]"
        "(try-it.md#check-the-courts-figures-in-cypher)",
    ):
        assert link in flat, link
