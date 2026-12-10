"""The README's eight-state section, its eight-state line, the judges' guide's steps four and five,
and the privacy sentences about a typed family each have claims ledger rows (claims/claims.yml).
These tests check what claims_grep.py can't: that the section has no sentence without a row, that
the states the pages name are the states the code takes, and that the numbers, output and source
links the section states come from the code and the rule files. Each link check is also run on a
planted wrong link, and has to catch it."""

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
from everyheir.states.rules import STATE_CODES, RuleBook, load_rules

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
LIVE_PAGE = "Each quote matched word for word against the live official page"
# The ledger rows written for these claims, so none can go without this test failing.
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
    "states-saved-extract",
    "states-live-page-record",
    "states-release-needs-the-record-cli",
    "states-release-needs-the-record-web",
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
# Words in the section that no ledger row claims: a link to another page claims nothing about
# the code.
UNCLAIMED = ("How it works is in [docs/states/DESIGN.md](docs/states/DESIGN.md), and",)
STATUTE_LINE = re.compile(r'^  (\S+) \((\S+)\): "(.+)"\n    (https://\S+)$', re.M)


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


def eras() -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for name in NEW_STATES:
        found += json.loads((ROOT / "rules" / f"{name}.json").read_text(encoding="utf-8"))["eras"]
    return found


def quotes() -> list[dict[str, Any]]:
    return [quote for era in eras() for quote in era["quotes"]]


def statute_line_problems(out: str, book: RuleBook) -> list[str]:
    """Each statute line `holdings` prints, with its era, against that era's own quote: the same
    text and exactly the same source link."""
    problems = []
    for quote_id, era_id, text, url in STATUTE_LINE.findall(out):
        quote = next((q for q in book.era(era_id).quotes if q.id == quote_id), None)
        if quote is None:
            problems.append(f"{era_id} has no line {quote_id}")
        elif (text, url) != (quote.text, quote.url):
            problems.append(f"{era_id} {quote_id}: printed {url}, the rule says {quote.url}")
    return problems


def extract_problems(lines: list[dict[str, Any]], manifest: dict[str, Any]) -> list[str]:
    """Each quote names its saved extract and its source. The extract is one of that source's
    files, and the quote's link is exactly that source's link."""
    sources = {source["id"]: source for source in manifest["sources"]}
    problems = []
    for quote in lines:
        source = sources.get(quote["source"])
        if source is None:
            problems.append(f"{quote['id']}: no source {quote['source']}")
            continue
        if quote["file"] not in {extract["path"] for extract in source["extracts"]}:
            problems.append(f"{quote['id']}: {quote['file']} is not an extract of {source['id']}")
        if quote["url"] != source["url"]:
            problems.append(f"{quote['id']}: links {quote['url']}, its source is {source['url']}")
    return problems


def statutes_page_problems(page: str, lines: list[dict[str, Any]]) -> list[str]:
    """docs/states/STATUTES.md: each quoted extract is followed by its Official source link. Each
    rule line is on the page once, and its own link is exactly the quote's link."""
    extracts: list[tuple[str, str]] = []
    pending = None
    for line in page.splitlines():
        if line.startswith("> "):
            pending = flat(line[2:])
        elif pending is not None and line.strip():
            link = re.match(r"\[Official source\]\((\S+)\)", line)
            extracts.append((pending, link[1] if link else ""))
            pending = None
    links: dict[str, list[str]] = {}
    for text, url in extracts:
        links.setdefault(text, []).append(url)
    problems = [
        f"{quote['id']}: {links.get(flat(quote['text']))}"
        for quote in lines
        if links.get(flat(quote["text"])) != [quote["url"]]
    ]
    if len(extracts) != len(lines):
        problems.append(f"{len(extracts)} extracts on the page for {len(lines)} rule lines")
    return problems


def test_the_rows_for_these_claims_are_in_the_ledger_and_wired(rows: list[dict[str, Any]]) -> None:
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
    732.102(2), and each share names the statute line it rests on, printed with its own source."""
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
        printed = {quote for quote, _, _, _ in STATUTE_LINE.findall(block)}
        assert shares and {quote for _, _, quote in shares} == printed, block
        held = block.split("owners on 2026-12-01:\n", 1)[1].split("  total ", 1)[0]
        owners[state] = {
            heir: Fraction(share) for heir, share in re.findall(r"^  (\S+)\s+(\d+/\d+)", held, re.M)
        }
    assert "O.C.G.A. § 53-2-1" in states[2]
    assert '  spouse-and-descendants (fl-2011): "(2) If the decedent is survived' in states[1]
    assert owners == {
        "FL": {"spouse": Fraction(1)},
        "GA": {"spouse": Fraction(1, 2), "child": Fraction(1, 2)},
    }
    book = load_rules()
    assert statute_line_problems(out, book) == []
    # A planted wrong link on a Georgia line is caught.
    (georgia_url,) = {url for _, era, _, url in STATUTE_LINE.findall(out) if era.startswith("ga-")}
    planted = out.replace(georgia_url, "https://example.org/wrong-statute", 1)
    assert statute_line_problems(planted, book)


def test_the_seven_new_states_quote_the_lines_the_readme_counts() -> None:
    count = re.search(r"quote their official codes word for word, (\d+) lines in all\.", prose())
    assert count and int(count[1]) == len(quotes())


def test_each_quote_is_checked_against_its_own_saved_extract() -> None:
    """The engine checks each quote word for word against its saved extract (quotes.py), so every
    era is verified. Each quote's extract belongs to its own source, and its link is that source's
    link exactly."""
    book = load_rules()
    for code in STATE_CODES.values():
        if code != "GA":
            (era,) = book.eras_for(code)
            assert era.verified, (code, era.problems)
    manifest = json.loads(
        (ROOT / "docs" / "states" / "sources" / "manifest.json").read_text(encoding="utf-8")
    )
    lines = quotes()
    assert extract_problems(lines, manifest) == []
    # A planted link to another section of the code is caught.
    wrong = next(q["url"] for q in lines if q["url"] != lines[0]["url"])
    assert extract_problems([{**lines[0], "url": wrong}, *lines[1:]], manifest)


def test_each_state_rule_records_every_line_matched_against_the_live_page() -> None:
    """Each era's record of the live-page match names every one of its lines, and the rule book
    counts the record as there."""
    for raw in eras():
        live = [check for check in raw["person_checks"] if check["method"].startswith(LIVE_PAGE)]
        named = {quote for check in live for quote in check["quotes"]}
        assert named == {quote["id"] for quote in raw["quotes"]}, raw["id"]
    book = load_rules()
    for code in STATE_CODES.values():
        if code != "GA":
            (era,) = book.eras_for(code)
            assert era.person_checked, (code, era.person_problems)


def test_statutes_md_holds_every_state_line_with_its_source() -> None:
    page = (ROOT / "docs" / "states" / "STATUTES.md").read_text(encoding="utf-8")
    lines = quotes()
    assert statutes_page_problems(page, lines) == []
    # A planted link to another section after one extract is caught, though that section's link
    # is still on the page beside its own extract.
    first = lines[0]
    wrong = next(q["url"] for q in lines if q["url"] != first["url"])
    at = page.index("> " + first["text"])
    link = page.index("[Official source](", at)
    end = page.index(")", link)
    planted = page[:link] + f"[Official source]({wrong}" + page[end:]
    assert wrong in page
    assert statutes_page_problems(planted, lines)
