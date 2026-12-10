"""The README's eight-state section, its eight-state line, the judges' guide's steps four and five,
and the privacy sentences about a typed family each have claims ledger rows (claims/claims.yml). These tests check what
claims_grep.py can't: that the section has no sentence without a row, that the states the pages name
are the states the code takes, and that the numbers and output the section states come from the
code and the rule files."""

from __future__ import annotations

import importlib.util
import json
import re
import shlex
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from everyheir import cli
from everyheir.families import FamilyError
from everyheir.states.families import check_state_facts
from everyheir.states.rules import STATE_CODES

ROOT = Path(__file__).resolve().parents[1]
NEW_STATES = (
    "florida",
    "new-york",
    "north-carolina",
    "south-carolina",
    "texas",
    "virginia",
    "alabama",
)
SECTION = "\n### Land in more than one state\n"
# The ledger rows written for the three features, so none can go without this test failing.
ROWS = {
    "states-eight-cli",
    "states-eight-web",
    "states-situs",
    "states-family-file",
    "states-own-graph",
    "states-refusal-stays-in-its-state",
    "states-web-form",
    "states-judges-page-example",
    "states-worked-example-georgia",
    "states-worked-example-florida",
    "states-worked-example-statute-lines",
    "states-verbatim",
    "states-line-count",
    "states-release-needs-the-check",
    "states-only-georgia-court-checked",
    "states-statutes-page",
    "judges-eight-states",
    "judges-ga-fl-route",
    "judges-ga-fl-shares",
    "judges-both-answers-route",
    "judges-both-answers",
    "privacy-family-stays-in-tab",
    "privacy-copy-link",
}
# Words in the section that no ledger row claims, each with its reason. A link to another page
# claims nothing about the code. The person check is a record in rules/*.json (person_checks),
# and no code can show who matched each line against the live page.
UNCLAIMED = (
    "How it works is in [docs/states/DESIGN.md](docs/states/DESIGN.md), and",
    "I checked each line against the state's live official page, and",
)


def flat(text: str) -> str:
    return " ".join(text.split())


@pytest.fixture(scope="module")
def rows() -> list[dict[str, Any]]:
    spec = importlib.util.spec_from_file_location(
        "claims_grep", ROOT / "scripts" / "claims_grep.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    ledger: list[dict[str, Any]] = module.parse_ledger(
        (ROOT / "claims" / "claims.yml").read_text(encoding="utf-8")
    )
    return ledger


def section() -> str:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    return readme.split(SECTION, 1)[1].split("\n### ", 1)[0]


def prose() -> str:
    return flat(re.sub(r"```.*?```", "", section(), flags=re.S))


def test_the_three_features_rows_are_in_the_ledger_and_wired(rows: list[dict[str, Any]]) -> None:
    wired = {str(row["id"]) for row in rows if row["status"] == "WIRED"}
    assert not ROWS - wired, sorted(ROWS - wired)
    # Each names a test, so none of them joins the short list of rows no test can check.
    assert all(row.get("test") for row in rows if row["id"] in ROWS)


def test_every_sentence_of_the_land_section_has_a_ledger_row(rows: list[dict[str, Any]]) -> None:
    """Take out each states- row's wording and the unclaimed words: no letter or digit is left.
    A new sentence in the section needs its own row, or a place on the unclaimed list."""
    text = prose()
    for words in UNCLAIMED:
        assert words in text, words
    ours = [row for row in rows if str(row["id"]).startswith("states-")]
    assert ours and all(row["surface"] == "README.md" for row in ours)
    says = {flat(str(row["says"])) for row in ours}
    for words in sorted(says | set(UNCLAIMED), key=len, reverse=True):
        text = text.replace(words, " ")
    assert not re.search(r"[A-Za-z0-9]", text), text


def test_the_pages_name_the_states_the_code_takes() -> None:
    """The README's list, the judges' guide's list and the web page's names are the engine's eight
    states, in its order, and a family file may give a tract any of them."""
    names = list(STATE_CODES)
    readme = re.search(r"A family file can give each tract its state: ([^.]+)\.", prose())
    assert readme and re.split(r", | or ", readme[1]) == names
    judges = flat((ROOT / "docs" / "JUDGES.md").read_text(encoding="utf-8"))
    guide = re.search(r"The page covers land in ([^.]+)\.", judges)
    assert guide and re.split(r", | and ", guide[1]) == names
    page = (ROOT / "web" / "src" / "engine" / "state-names.ts").read_text(encoding="utf-8")
    block = page.split("export const stateNames = {", 1)[1].split("}", 1)[0]
    shown = dict(re.findall(r"([A-Z]{2}): '([^']+)'", block))
    assert shown == {code: name for name, code in STATE_CODES.items()}
    family = {
        "people": [{"id": "owner", "name": "Owner"}],
        "holdings": [
            {"tract": f"{code.lower()}-tract", "state": code} for code in STATE_CODES.values()
        ],
    }
    # A test fixture: eight one-holder tracts, enough for the state check to read each code.
    check_state_facts(family)
    with pytest.raises(FamilyError, match="state must be one of"):
        check_state_facts({**family, "holdings": [{"tract": "x-tract", "state": "XX"}]})


def test_the_readme_worked_example_prints_the_split_it_describes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Run the section's command as printed. The Georgia tract goes 1/2 to the spouse and 1/2 to the
    child under O.C.G.A. § 53-2-1, the Florida tract all to the spouse under Fla. Stat. §
    732.102(2), and each share names the statute line it rests on, printed with its source."""
    command = re.search(r"```bash\n(.+?)\n```", section(), flags=re.S)
    assert command
    words = shlex.split(command[1])
    assert words[:3] == ["uv", "run", "everyheir"]
    assert cli.main(words[3:]) == cli.EXIT_OWNERS
    out = capsys.readouterr().out
    body = out.split("\n\nNot legal advice.")[0]
    states = re.split(r"\n(?=(?:Florida \(FL\)|Georgia \(GA\)): )", body)
    assert [block.split(":", 1)[0] for block in states[1:]] == ["Florida (FL)", "Georgia (GA)"]
    owners = {}
    for block in states[1:]:
        state = block[block.index("(") + 1 : block.index(")")]
        shares = re.findall(r"^    (\S+)\s+(\d+/\d+)\s+.*\[([^\]]+)\]$", block, flags=re.M)
        lines: dict[str, tuple[str, str]] = {}
        for quote, text, url in re.findall(
            r'^  (\S+) \(\S+\): "(.+)"\n    (https://\S+)$', block, flags=re.M
        ):
            lines[quote] = (text, url)
        assert shares and {quote for _, _, quote in shares} == set(lines), block
        held = block.split("owners on 2026-12-01:\n", 1)[1].split("  total ", 1)[0]
        owners[state] = {
            heir: Fraction(share) for heir, share in re.findall(r"^  (\S+)\s+(\d+/\d+)", held, re.M)
        }
        if state == "GA":
            assert "O.C.G.A. § 53-2-1" in block
            assert all(url.startswith("https://") for _, url in lines.values())
        else:
            text, url = lines["spouse-and-descendants"]
            assert text.startswith("(2) If the decedent is survived by one or more descendants")
            assert "0732.102.html" in url
    assert owners == {
        "FL": {"spouse": Fraction(1)},
        "GA": {"spouse": Fraction(1, 2), "child": Fraction(1, 2)},
    }


def test_the_seven_new_states_quote_the_lines_the_readme_counts() -> None:
    quotes = [
        quote
        for name in NEW_STATES
        for era in json.loads((ROOT / "rules" / f"{name}.json").read_text(encoding="utf-8"))["eras"]
        for quote in era["quotes"]
    ]
    count = re.search(r"quote their official codes word for word, (\d+) lines in all\.", prose())
    assert count and int(count[1]) == len(quotes)
    # Each era's recorded check names every one of its lines.
    for name in NEW_STATES:
        (era,) = json.loads((ROOT / "rules" / f"{name}.json").read_text(encoding="utf-8"))["eras"]
        checked = {quote for check in era["person_checks"] for quote in check["quotes"]}
        assert checked == {quote["id"] for quote in era["quotes"]}, name


def test_statutes_md_holds_every_state_line_with_its_source() -> None:
    page = (ROOT / "docs" / "states" / "STATUTES.md").read_text(encoding="utf-8")
    text = flat(page)
    quotes = [
        quote
        for name in NEW_STATES
        for era in json.loads((ROOT / "rules" / f"{name}.json").read_text(encoding="utf-8"))["eras"]
        for quote in era["quotes"]
    ]
    for quote in quotes:
        assert flat(quote["text"]) in text, quote["id"]
        assert quote["url"] in page, quote["id"]
    # One quoted extract per line, and no extract the rules don't quote.
    assert sum(1 for line in page.splitlines() if line.startswith("> ")) == len(quotes)
