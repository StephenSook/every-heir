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
import shutil
import subprocess
import sys
from collections import Counter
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
    "states-georgia-full-new-york-smaller",
    "states-ny-court-sealed",
    "states-ny-court-matched",
    "states-ny-court-woodson-five",
    "states-ny-court-woodson-net-value",
    "states-ny-court-own-figure",
    "states-ny-court-other-figures",
    "states-ny-court-same-sentence",
    "states-ny-court-same-session",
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
UNCLAIMED = (
    "How it works is in [docs/states/DESIGN.md](docs/states/DESIGN.md), and",
    "How the check runs is in [state-courts/README.md](state-courts/README.md).",
)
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


COURTS = ROOT / "state-courts"


def ny_families() -> dict[str, dict[str, Any]]:
    return {
        path.stem: json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((COURTS / "families").glob("*.json"))
    }


def opinion_text(family: dict[str, Any]) -> str:
    """The opinion a court family cites, whitespace collapsed, as the quote checker reads it."""
    from everyheir import quotes

    source = family["opinion"]["source"]
    (entry,) = [f for f in quotes.manifest_files(ROOT).values() if f.source_id == source]
    (text,) = quotes._stretches(ROOT / entry.path, entry.sha256)
    return text


def sentence_with(text: str, quote: str) -> str:
    """The sentence of the opinion that holds the quote: from the last ". " before it to the
    next ". " after it."""
    at = text.index(quote)
    start = text.rfind(". ", 0, at)
    end = text.find(". ", at + len(quote))
    return text[start + 2 if start >= 0 else 0 : end if end >= 0 else len(text)]


def test_the_new_york_court_lines_come_from_the_sealed_comparison() -> None:
    """Each number in the README's New York court lines is read from state-courts/comparison.json:
    the figures, the verdicts, and how many are a court's own figure, a narrative or a claim."""
    text = prose()
    comparison = json.loads((COURTS / "comparison.json").read_text(encoding="utf-8"))
    figures = comparison["figures"]
    kinds = Counter(row["figure_kind"] for row in figures)
    verdicts = Counter(row["verdict"] for row in figures)
    assert {row["state"] for row in figures} == {"NY"}
    families = ny_families()
    assert len(families) == comparison["summary"]["families"] == 4
    assert all("A.D.3d" in family["opinion"]["cite"] for family in families.values())
    assert "For New York, four New York appellate opinions were encoded as family files" in text
    n = len(figures)
    assert verdicts["matched"] == n and not (verdicts["mismatched"] or verdicts["refused"])
    assert (
        f"All {n} figure rows from the {len(families)} opinions matched, with"
        f" {verdicts['mismatched']} wrong and {verdicts['refused']} refused." in text
    )
    assert comparison["summary"]["decided"] == kinds["court"] == 1
    assert f"Only {kinds['court']} of the {n} is a court's own figure" in text
    assert n - kinds["court"] == kinds["narrative"] + kinds["claim"]
    assert (
        f"The other {n - kinds['court']} are {kinds['narrative']} statements the opinions recount"
        f" and {kinds['claim']} claims a party made." in text
    )


def test_five_new_york_rows_rest_on_one_sentence_about_net_value() -> None:
    """Five of the nine rows are one 2016 sentence about each child's 20% of the estate's net
    value, each compared with that child's 1/5 of the tract the opinion calls the estate's
    primary asset. The README says so rather than counting them as five land figures."""
    from everyheir.quotes import normalise

    text = prose()
    comparison = json.loads((COURTS / "comparison.json").read_text(encoding="utf-8"))
    by_quote = Counter(row["quote"] for row in comparison["figures"])
    ((quote, five),) = [(q, k) for q, k in by_quote.items() if k > 1]
    assert five == 5
    rows = [row for row in comparison["figures"] if row["quote"] == quote]
    assert {row["family"] for row in rows} == {"matter-of-woodson"}
    assert {(row["court"], row["engine"]) for row in rows} == {("1/5", "1/5")}
    assert len({row["owners"][0] for row in rows}) == 5
    assert "20% of the net value of the decedent" in quote
    family = ny_families()["matter-of-woodson"]
    assert family["opinion"]["cite"].endswith("136 A.D.3d 691 (2d Dep't 2016)")
    (holding,) = [h for h in family["holdings"] if h["tract"] == rows[0]["tract"]]
    assert holding["quote"].startswith("The primary asset of the estate was real property")
    assert normalise(quote) in opinion_text(family)
    assert (
        f"Five of the {len(comparison['figures'])} come from one sentence in the 2016 opinion at"
        " 136 A.D.3d 691, that each of five children would be entitled to 20% of the net value"
        " of the estate." in text
    )
    assert (
        "Each is compared with that child's 1/5 of the land the opinion calls the estate's primary"
        " asset, and the sentence gives a share of the estate's net value, not a share of the land"
        " as such." in text
    )


def test_the_new_york_court_caveats_rest_on_the_opinions() -> None:
    """The caveats are read from the opinions and the family files: which matches share a
    sentence with the heir list, the 2018 opinion's own reasoning and its affirmance on another
    ground, and that one session read the opinions and encoded them."""
    from everyheir.quotes import normalise

    text = prose()
    comparison = json.loads((COURTS / "comparison.json").read_text(encoding="utf-8"))
    families = ny_families()
    same = set()
    for row in comparison["figures"]:
        family = families[row["family"]]
        heirs = [
            quote
            for person in family["people"]
            for quote in person.get("evidence", {}).get("descendants_complete", [])
        ]
        assert heirs, row["family"]
        around = sentence_with(opinion_text(family), normalise(row["quote"]))
        if all(normalise(quote) in around for quote in heirs):
            same.add(row["family"])
    assert same == {"hogan-v-kelly", "matter-of-woodson", "39e67th-v-bivins"}
    assert len(families) - len(same) == 1
    assert (
        "In three of the four cases, the evidence quoted for a complete heir list comes from the"
        " same sentence as the figure, so those matches check the arithmetic, not whether the heir"
        " list is complete." in text
    )

    (own,) = [row for row in comparison["figures"] if row["figure_kind"] == "court"]
    family = families[own["family"]]
    assert family["opinion"]["cite"].endswith("157 A.D.3d 588 (1st Dep't 2018)")
    assert "in the 2018 First Department opinion at 157 A.D.3d 588" in text
    opinion = opinion_text(family)
    # The vesting answers the motion court's reasoning, and the affirmance rests on another ground.
    reasoning = opinion.index("The motion court found that this consideration was illusory")
    vesting = opinion.index(normalise(own["quote"]))
    affirmed = opinion.index(
        "We affirm the dismissal of the contract claim. First, the only proper plaintiff"
    )
    assert reasoning < vesting < affirmed
    assert "because the court affirmed on other grounds" in text

    assert all(
        family["encoded_by"].startswith("court lane session, which read each whole opinion")
        for family in families.values()
    )
    assert (
        "The same session read each whole opinion, figures included, and encoded it, so the seal"
        " shows the order of the commits, not blind encoding." in text
    )
    courts_readme = flat((COURTS / "README.md").read_text(encoding="utf-8"))
    assert "Florida has no family here, because no qualifying opinion was found." in courts_readme
    assert "so the search isn't complete." in courts_readme
    assert not any(row["state"] == "FL" for row in comparison["figures"])


def test_the_readme_names_the_new_york_seal_and_reveal_commits() -> None:
    # tests/conftest.py turns a skip under CI into a failure, and CI checks out the full history.
    if shutil.which("git") is None:
        pytest.skip("needs git and the repo's history")

    def added(path: str) -> str:
        found = subprocess.run(
            ["git", "log", "--diff-filter=A", "--format=%H", "--", path],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if found.returncode != 0 or not found.stdout.strip():
            pytest.skip("the seal and the answers are not both in this checkout's history")
        return found.stdout.split()[-1]

    sealed, revealed = added("state-courts/sealed.json"), added("state-courts/answers.json")
    assert (
        f"sealed in `{sealed[:8]}` before the answer file with the courts' figures went in, in"
        f" `{revealed[:8]}`." in prose()
    )
