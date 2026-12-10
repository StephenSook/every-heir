"""The README's quick start: the JUDGE blocks have the one-line form the submission kit's smoke
test reads, the expected text and the pasted output come from a real run, and every other
command the README prints runs on the committed store without changing it."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from everyheir import cli, store
from everyheir.rules import REPO_ROOT

README = REPO_ROOT / "README.md"
COMMAND = "bash scripts/judge-demo.sh"
ENGINE = REPO_ROOT / "docs/engine.md"
TRY_IT = REPO_ROOT / "docs/try-it.md"
LIMITS = REPO_ROOT / "docs/limits.md"
RELATE_NOTES = REPO_ROOT / "docs/relate-notes.md"


def text() -> str:
    return README.read_text(encoding="utf-8")


def all_limits() -> str:
    """The README's Limits section and docs/limits.md, which holds the rest, as one flat text."""
    section = text().split("### Limits", 1)[1].split("\n### ", 1)[0]
    return " ".join((section + "\n" + LIMITS.read_text(encoding="utf-8")).split())


def field(readme: str, name: str, language: str) -> str:
    """The value between a JUDGE block's markers, read with the kit's own pattern: exactly one
    block, holding one fenced line."""
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    assert readme.count(start) == 1 and readme.count(end) == 1, name
    match = re.search(rf"(?m)^{start}\n```{language}\n([^\n]+)\n```\n{end}$", readme)
    assert match is not None, f"{name} must hold a single {language} line"
    return match[1].strip()


def fence_after(readme: str, marker: str) -> str:
    """The body of the first fenced block after the line that holds `marker`."""
    tail = readme[readme.index(marker) :]
    match = re.search(r"(?m)^```[a-z]*\n(.*?)^```$", tail, flags=re.DOTALL)
    assert match is not None, marker
    return match[1]


def test_the_quick_start_is_one_keyless_command() -> None:
    assert field(text(), "JUDGE-QUICK-START", "bash") == COMMAND


def test_the_expected_text_and_the_pasted_output_come_from_a_run(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert cli.main(["check-opinions"]) == 0
    out = capsys.readouterr().out
    expected = field(text(), "JUDGE-EXPECTED", "text")
    assert expected.startswith("Held-out test (engine 552ba1d7, sealed in 2da54fc): ")
    assert expected in out.splitlines()
    pasted = fence_after(text(), "The last lines it prints:")
    assert len(pasted.splitlines()) >= 8
    assert out.endswith(pasted.split("\n\n", 1)[0].rstrip("\n") + "\n")


def test_every_other_command_runs_and_leaves_the_store_as_it_was() -> None:
    lines = fence_after(text(), "### Ask the store yourself").splitlines()
    assert len(lines) == 3
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"}
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    files = sorted(p.name for p in store.STORE.parent.iterdir())
    outputs = []
    for line in lines:
        run = subprocess.run(
            ["bash", "-euo", "pipefail", "-c", line],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            env=env,
            timeout=300,
        )
        assert run.returncode == 0, f"{line}\n{run.stdout}\n{run.stderr}"
        outputs.append(run.stdout)
    assert "J. C. Reed" in outputs[0] and "Not legal advice." in outputs[0]
    assert "matches data/MANIFEST.sha256" in outputs[1]
    row = fence_after(text(), "J. C. Reed's row:").strip()
    assert row in outputs[2].splitlines()
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in store.STORE.parent.iterdir()) == files


# The organizers' template headings, in order. A heading may be missing only while the surface
# it describes isn't live; one that's there must sit in this order.
TEMPLATE = (
    "## Use case",
    "## How it uses Relate",
    "### Relate primitives",
    "## Setup and run",
    "## Where the data lives",
    "### AI use and earlier work",
    "### What changed porting to Relate",
    "### Run the page without the host",
    "### Browser support",
    "### Phone apps",
    "### Where this comes from",
    "### Related work",
    "### Limits",
    "### License",
)
HELD = {
    "### What changed porting to Relate",
    "### Run the page without the host",
    "### Browser support",
}


def headings(readme: str) -> list[str]:
    body = re.sub(r"(?ms)^```.*?^```$", "", readme)
    return [line for line in body.splitlines() if re.match(r"#{1,3} ", line)]


def test_heading_order_matches_template() -> None:
    found = headings(text())
    assert found[0] == "# Every Heir"
    assert [h for h in found if h.startswith("## ")] == [h for h in TEMPLATE if h.startswith("## ")]
    present = [h for h in found if h in TEMPLATE]
    assert present == [h for h in TEMPLATE if h in present]
    assert set(TEMPLATE) - set(present) <= HELD


def test_readme_says_not_legal_advice() -> None:
    first_screen = text().split("\n## ", 1)[0]
    assert "not legal advice" in first_screen
    assert "The web page and the command line cover land in eight states" in first_screen


def test_every_claim_is_in_application_code() -> None:
    script = str(REPO_ROOT / "scripts" / "claims_grep.py")
    for args in ([], ["--selftest"]):
        run = subprocess.run(
            [sys.executable, "-I", script, *args],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert run.returncode == 0, f"{args}\n{run.stdout}\n{run.stderr}"
    assert len(run.stdout.splitlines()) == 3


def test_the_primitives_table_is_the_claims_block() -> None:
    """The CLAIMS block claims_grep.py checks is the primitives table itself, so no second list
    repeats it and the two can't drift."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "claims_grep", REPO_ROOT / "scripts" / "claims_grep.py"
    )
    assert spec and spec.loader
    claims_grep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(claims_grep)
    readme = text()
    section = readme.split("### Relate primitives\n\n", 1)[1]
    assert section.startswith("<!-- CLAIMS:START -->\n| Primitive | Where | What it does |\n")
    block = section.split("<!-- CLAIMS:START -->\n", 1)[1].split("<!-- CLAIMS:END -->", 1)[0]
    assert all(line.startswith("| ") for line in block.splitlines())
    rows = block.splitlines()[2:]
    named = [lit for row in rows for lit in re.findall(r"`([^`]+)`", row.split(" | ", 1)[0])]
    assert len(rows) >= 10
    assert named == claims_grep.read_claims(README)
    rest = re.split(r"\n#{2,3} ", readme.split("### Relate primitives", 1)[1], maxsplit=1)[0]
    assert not re.search(r"(?m)^- `", rest)


PERSON = (
    "Your family inherited land and nobody left a will. Now every heir owns a piece,"
    " and nobody can say who owns how much."
)
PITCH = (
    "Every Heir lets you add each relative and watch the land split, death by death: who owns a"
    " piece today, how small each piece is, and whose signature it may need."
)


# The demo film, public on YouTube, linked right under the live demo here and in docs/JUDGES.md.
VIDEO = "Demo video (1:59): https://youtu.be/9SQATZLBsHo"


def test_the_film_link_sits_under_the_live_demo_and_in_the_judges_guide() -> None:
    judges = (REPO_ROOT / "docs" / "JUDGES.md").read_text(encoding="utf-8").splitlines()
    assert VIDEO in judges
    assert judges.index(VIDEO) < judges.index("## 1. Watch the land split (about a minute)")


def test_the_pitch_opens_the_readme_and_each_part_is_on_the_page() -> None:
    """The person and their problem come first, then the live demo link and one thing to do on
    it, then the pitch, then the worksheet-not-advice line. Each promise in the pitch's first
    sentence points at the page code that keeps it."""
    parts = text().split("\n\n", 7)
    assert parts[1] == PERSON
    assert parts[2] == "Live demo (no install): https://every-heir.vercel.app"
    assert parts[3] == VIDEO
    assert parts[4] == ACTION
    first = parts[5]
    assert " ".join(first.split()).startswith(PITCH)
    assert parts[6].startswith("The web page and the command line cover land in eight states")
    assert "A worksheet to bring to a lawyer, not legal advice." in parts[6]
    ui = REPO_ROOT / "web" / "src" / "ui"
    land = (ui / "Land.tsx").read_text(encoding="utf-8")
    # add each relative: the edit sheet's first tab and the own-family form both add people
    assert "'Add a person'" in (ui / "EditSheet.tsx").read_text(encoding="utf-8")
    assert "call: 'add_person'" in (ui / "OwnFamilyForm.tsx").read_text(encoding="utf-8")
    # watch the land split, who owns a piece and how small: the land bar sizes each owner's
    # piece by its share, and the date slider moves it through the deaths
    assert "<LandBar rows={snapshot.rows}" in land and "<DateSlider" in land
    bar = (ui / "LandBar.tsx").read_text(encoding="utf-8")
    assert "layoutLandBar(ordered, width, waitingOn)" in bar
    # whose signature it may need: the signature list, opened from the land bar. Only a court
    # family none of whose deaths is worked out shows the worksheet link there instead, since its
    # dead holder is no signer; every family with a worked-out death keeps the list.
    signatures = (ui / "SignatureList.tsx").read_text(encoding="utf-8")
    assert "export function SignatureList" in signatures and ">Whose signature<" in signatures
    assert "signatures={stoppedLabel ? " in land
    assert ": <SignatureList snapshot={snapshot} people={people}" in land
    # A stopped family whose one tract is a recorded interest says the split is not worked out, and
    # the line under the bar names that interest.
    assert (
        "const stoppedLabel = stoppedFamily && !unclear\n"
        "    ? stoppedInterest ? 'The split is not worked out.' : stoppedHoldingText(rows, names)\n"
        "    : undefined;" in land
    )
    assert (
        "const stoppedFamily = !privateFamily && deaths.length > 0"
        " && deaths.every(({ settled }) => !settled);" in land
    )


def test_the_raw_relate_line_says_it_skips_the_unclear_check() -> None:
    """The raw holdings query answers on a date inside a death's range. The README says so and
    points to the command that checks it."""
    text = " ".join((REPO_ROOT / "README.md").read_text(encoding="utf-8").split())
    assert (
        "The `relate` line skips the check for a death whose date range includes the date"
        " ([holdings_unclear.cypher](cypher/holdings_unclear.cypher)), and so does `read_cypher`"
        " with that one query. Run `everyheir holdings` for the checked answer." in text
    )


def test_the_readme_says_the_mcp_entry_tools_skip_the_eligibility_question() -> None:
    """The web app and the phones ask one question before every child link they add. The MCP entry
    tools take only the two ids, so the README says they don't ask it."""
    from everyheir.modeltest.tools import TOOLS

    (tool,) = [t for t in TOOLS if t["name"] == "add_child_link"]
    assert set(tool["input_schema"]["properties"]) == {"child", "parent"}
    text = " ".join((REPO_ROOT / "README.md").read_text(encoding="utf-8").split())
    example = " ".join(TRY_IT.read_text(encoding="utf-8").split())
    section = example.split("### Enter a family with MCP", 1)[1].split(" ### ", 1)[0]
    assert (
        "The entry tools take each child link as the facts state it and don't ask the eligibility"
        " question. The web app asks it before every child link you add (a family you enter"
        " yourself, the Edit sheet and the late-heir example), and the phone apps ask it before"
        " every child link you add (a family you enter yourself and the Add a relative sheet)."
        " The court example fills Yes from the court record." in section
    )
    assert (
        "the apps ask [one question](docs/family-format.md#before-each-child-link-required)"
        " before every child link you add. The court example fills Yes from the court record."
        in text
    )


def test_the_what_if_blocks_are_what_the_commands_print(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both what-if blocks are real output, byte for byte. The past-death one is labelled a
    hypothetical, since the court applied the 1863 rule. The dies-tomorrow one is pinned to the
    date it was run, and the cutoff it names is the end of the newest era in the rules."""
    import shlex
    from datetime import date

    from everyheir.rules import load_rules

    readme = TRY_IT.read_text(encoding="utf-8")
    section = readme.split("\n### Ask what one death would change\n", 1)[1].split("\n### ", 1)[0]
    blocks = re.findall(r"```(\w+)\n(.*?)```", section, flags=re.DOTALL)
    assert [kind for kind, _ in blocks] == ["bash", "text", "bash", "text"]
    (past, past_out), (tomorrow, tomorrow_out) = [
        (blocks[i][1].strip(), blocks[i + 1][1]) for i in (0, 2)
    ]
    flat = " ".join(section.split())
    assert "if the 1969 rule had applied to his death" in flat
    assert "The court applied the 1863 rule, so this isn't what happened." in flat

    words = shlex.split(past)
    assert words[:3] == ["uv", "run", "everyheir"] and "--death" in words
    assert cli.main(words[3:]) == 0
    assert capsys.readouterr().out == past_out

    ran = re.search(r"On (\d{4}-\d{2}-\d{2}) it printed:", section)
    assert ran, "the dies-tomorrow block needs the date it was run"
    run_day = date.fromisoformat(ran[1])

    class RunDay(date):
        @classmethod
        def today(cls) -> RunDay:
            return cls(run_day.year, run_day.month, run_day.day)

    monkeypatch.setattr(cli, "date", RunDay)
    words = shlex.split(tomorrow)
    assert words[:3] == ["uv", "run", "everyheir"] and "--dies-tomorrow" in words
    assert cli.main(words[3:]) == 1
    assert capsys.readouterr().out == tomorrow_out

    newest = max(load_rules(REPO_ROOT).eras, key=lambda era: era.start)
    assert newest.end is not None
    assert f"A death dated on or after {newest.end.isoformat()}" in flat
    assert run_day < newest.end


RAW = "https://raw.githubusercontent.com/StephenSook/every-heir/main"
# This checkout, from the test's own path, so a shared virtual environment can't point the
# README, the store or the working folder at a sibling checkout.
HERE = Path(__file__).resolve().parents[1]


def run_zero_clone(query_url: str) -> subprocess.CompletedProcess[str]:
    """The README's zero-clone line with the store URL swapped for this checkout's store and
    the query URL for query_url. curl still fetches the query, so its failures still count."""
    examples = (HERE / "docs/try-it.md").read_text(encoding="utf-8")
    section = examples.split("\nYou don't need a clone for this one.", 1)[1].split("\n### ", 1)[0]
    blocks = re.findall(r"```(\w+)\n(.*?)```", section, flags=re.DOTALL)
    (command,) = [body.strip() for kind, body in blocks if kind == "bash" and RAW in body]
    store_url = f"{RAW}/data/every-heir.rl"
    query = f"{RAW}/cypher/holdings.cypher"
    assert command.count(store_url) == 1 and command.count(query) == 1
    local = command.replace(store_url, "data/every-heir.rl").replace(query, query_url)
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"}
    return subprocess.run(
        ["bash", "-c", local], cwd=HERE, capture_output=True, text=True, env=env, timeout=300
    )


def test_the_zero_clone_line_prints_the_readme_block_from_a_local_copy() -> None:
    """With the two raw URLs swapped for this checkout's files, the zero-clone line prints the
    README's block byte for byte and leaves the store as it was. The raw URLs are checked live
    once the repo is public."""
    examples = (HERE / "docs/try-it.md").read_text(encoding="utf-8")
    section = examples.split("\nYou don't need a clone for this one.", 1)[1].split("\n### ", 1)[0]
    blocks = re.findall(r"```(\w+)\n(.*?)```", section, flags=re.DOTALL)
    at = next(i for i, (kind, body) in enumerate(blocks) if kind == "bash" and RAW in body)
    assert blocks[at + 1][0] == "text"
    printed = blocks[at + 1][1]
    store_file = HERE / "data/every-heir.rl"
    before = hashlib.sha256(store_file.read_bytes()).hexdigest()
    run = run_zero_clone((HERE / "cypher/holdings.cypher").as_uri())
    assert run.returncode == 0, run.stderr
    assert run.stdout == printed
    assert len(printed.splitlines()) == 8
    assert '{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,' in printed
    assert hashlib.sha256(store_file.read_bytes()).hexdigest() == before


def test_the_zero_clone_line_fails_when_the_query_cant_be_fetched() -> None:
    """A failed download must fail the line, not run relate on an empty query and exit 0 with
    no rows, which reads as no owners."""
    run = run_zero_clone((HERE / "cypher/no-such-query.cypher").as_uri())
    assert run.returncode != 0
    assert run.stdout == ""


DECIDES = "## What Relate decides, what Python decides"


def decides_section() -> str:
    engine = ENGINE.read_text(encoding="utf-8")
    assert engine.count(DECIDES) == 1
    return engine.split(DECIDES, 1)[1].split("\n## ", 1)[0]


def test_the_decides_table_names_real_queries_and_functions() -> None:
    section = decides_section()
    rows = [line for line in section.splitlines() if line.startswith("| ")]
    source = "\n".join(
        (REPO_ROOT / "src" / "everyheir" / f).read_text(encoding="utf-8")
        for f in ("engine.py", "families.py", "cli.py")
    )
    assert rows[0] == "| Question | Relate (Cypher on the store) | Python |"
    assert len(rows) >= 6
    for row in rows[2:]:
        question, relate_cell, python_cell = row.removeprefix("| ").removesuffix(" |").split(" | ")
        assert question.endswith("?"), row
        files = re.findall(r"\]\(\.\./(cypher/[a-z_]+\.cypher)\)", relate_cell)
        assert files, row
        for name in files:
            assert (REPO_ROOT / name).is_file(), name
        names = re.findall(r"`([a-z_]+)`", python_cell)
        assert names, row
        for name in names:
            assert re.search(rf"(?m)^\s*def {name}\(", source), name


def test_the_without_relate_sentence_comes_from_the_facts() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("verify", REPO_ROOT / "scripts" / "verify.py")
    assert spec and spec.loader
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    facts = json.loads((REPO_ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    held_out = "model_test.full.held_out"
    assert facts[f"{held_out}.A.open_total"]["value"] == facts[f"{held_out}.B.open_total"]["value"]
    section = text().split("<!-- FLAT-LOOKUP:END -->", 1)[1].split("\n### ", 1)[0]
    assert " ".join(section.split()).count(verify.relate_sentence(facts)) == 1


def test_the_limits_line_names_every_era_with_an_unsettled_line_count() -> None:
    """The README's shares_count_unsettled bullet gives the exact death dates and line counts the
    rules hold, joining eras that touch, so a midyear rule change lands on the right day."""
    from datetime import date, timedelta

    rules = json.loads((REPO_ROOT / "rules" / "georgia.json").read_text(encoding="utf-8"))
    spans: list[list[Any]] = []
    for era in rules["eras"]:
        for count in (era.get("spouse") or {}).get("unsettled_line_counts") or []:
            start, end = date.fromisoformat(era["from"]), date.fromisoformat(era["to"])
            if spans and spans[-1][0] == count and spans[-1][2] == start:
                spans[-1][2] = end
            else:
                spans.append([count, start, end])

    def day(d: date) -> str:
        return f"{d:%B} {d.day}, {d.year}"

    words = {4: "four", 5: "five"}
    parts: list[str] = []
    for i, (count, start, end) in enumerate(spans):
        span = f"from {day(start)} through {day(end - timedelta(days=1))}"
        same = i > 0 and spans[i - 1][0] == count
        parts.append(f"and {span}" if same else f"{words[count]} child lines for deaths {span}")
    expected = "(" + ", ".join(parts).replace(", and ", " and ") + ")"
    (bullet,) = [
        line
        for line in LIMITS.read_text(encoding="utf-8").splitlines()
        if "`shares_count_unsettled`" in line and line.startswith("- ")
    ]
    assert expected in bullet, expected


PROMISES = (
    "goes here when",
    "when the repository goes public",
    "when the app is live",
    "will be published",
)


def test_judge_facing_text_makes_no_promise_about_later() -> None:
    """Judge-facing text says what is true today. A link or release that doesn't exist yet is
    added at the flip, not promised."""
    pages = [
        "README.md",
        "AGENTS.md",
        "docs/JUDGES.md",
        "ios/app-store/STORE-TEXT.md",
        "web/src/ui/JudgePage.tsx",
    ]
    found = [
        (page, phrase)
        for page in pages
        for phrase in PROMISES
        if phrase in (REPO_ROOT / page).read_text(encoding="utf-8").lower()
    ]
    assert not found


def test_the_ai_use_section_says_who_encoded_the_held_out_families() -> None:
    """The held-out families' files say a separate agent encoded them, and the README says so."""
    section = text().split("### AI use and earlier work", 1)[1].split("\n### ", 1)[0]
    encoded = [
        p.stem
        for p in sorted((REPO_ROOT / "families").glob("*.json"))
        if p.stem != "held-out-answers"
        and json.loads(p.read_text(encoding="utf-8")).get("encoded_by") == "held-out agent"
    ]
    words = {8: "eight"}
    assert len(encoded) == 8
    assert f"found the {words[len(encoded)]} held-out Georgia court cases" in " ".join(
        section.split()
    )
    assert "`2da54fc`" in section
    # The opinions themselves are in the repo, so the sentence names the separate answer file.
    assert "court's answers out of the repo" not in section
    assert "`families/held-out-answers.json`" in section


def test_only_the_answer_file_came_after_the_sealed_commit() -> None:
    """The opinions, which state the holdings, were in sources/ before 2da54fc. What came after
    was the answer file, so no judge-facing text says the court's answers were added later."""
    surfaces = [
        "README.md",
        "docs/JUDGES.md",
        "docs/FACTS.md",
        "docs/fact-sheet.md",
        "src/everyheir/cli.py",
        "scripts/make_facts.py",
        "web/src/ui/CourtCheckTable.tsx",
        "web/src/ui/UnderTheHood.tsx",
        "web/README.md",
    ]
    for name in surfaces:
        body = (REPO_ROOT / name).read_text(encoding="utf-8")
        for phrase in (
            "court's answers were added",
            "court's answers added",
            "court answers were added",
        ):
            assert phrase not in body, (name, phrase)
    (sealed,) = [
        p
        for p in text().split("\n\n")
        if p.startswith("The `Held-out test` line is the result at the top of this page")
    ]
    for needed in ("`families/held-out-answers.json`", "`0d6fec7`", "`sources/`", "`2da54fc`"):
        assert needed in sealed, needed
    # The opinions were in the repo before the seal, so the README says the test isn't blind.
    assert "so this isn't a blind test" in sealed


def test_the_mcp_screen_sentence_claims_shapes_not_every_instruction() -> None:
    """A pattern list can't catch every instruction ("Please alphabetize these names." passes),
    so the README names the shapes it refuses and the data notice that backs it."""
    from everyheir import mcp_server

    assert mcp_server.screen_problem("name", "Please alphabetize these names.") is None
    section = " ".join(
        TRY_IT.read_text(encoding="utf-8")
        .split("### Enter a family with MCP", 1)[1]
        .split("\n### ", 1)[0]
        .split()
    )
    assert "refuses text that reads like an instruction to a model" not in section
    assert "common shapes of an instruction to a model" in section
    assert "A list of shapes can't catch every instruction" in section


def listed(names: list[str]) -> str:
    """Names as a sentence lists them: "a", "a and b", "a, b, and c"."""
    return (
        names[0]
        if len(names) == 1
        else (", ".join(names[:-1]) + (", and " if len(names) > 2 else " and ") + names[-1])
    )


def test_the_unused_relate_families_are_the_ones_the_footprint_finds_unused() -> None:
    """The README names each Relate capability family the judged path doesn't use, and only
    those, as scripts/relate_footprint.py finds them in the code."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "relate_footprint", REPO_ROOT / "scripts" / "relate_footprint.py"
    )
    assert spec and spec.loader
    footprint = importlib.util.module_from_spec(spec)
    sys.modules["relate_footprint"] = footprint
    spec.loader.exec_module(footprint)
    found, walked = footprint.footprint(REPO_ROOT)
    assert walked > 100
    unused = [f.name for f in footprint.FAMILIES if not found.get(f.number)]
    used = [f.name for f in footprint.FAMILIES if found.get(f.number)]
    code = footprint.in_code(found)
    commands = [f.name for f in footprint.FAMILIES if found.get(f.number) and f.number not in code]
    total = len(footprint.FAMILIES)
    # The list is the script's own grouping, so the README says whose it is.
    source = (REPO_ROOT / "scripts" / "relate_footprint.py").read_text(encoding="utf-8")
    assert "# The 24 families a judge can notice" in source
    (sentence,) = [
        p for p in text().split("\n\n") if p.startswith("`scripts/relate_footprint.py` checks ")
    ]
    assert " ".join(sentence.split()) == (
        f"`scripts/relate_footprint.py` checks a list of {total} Relate capability families that"
        " I put together for this project. It's my own grouping of what Relate can do, not an"
        f" official Neo4j list. It finds {len(used)} on the judged path: {len(code)} in the code,"
        f" and {len(commands)} only in command lines in the README or docs/try-it.md that a test"
        f" runs ({listed(commands)}). [docs/relate-notes.md](docs/relate-notes.md#what-every-heir-"
        f"uses) lists all {total} and says why the other {len(unused)} aren't needed."
    )
    # Each command-only family is found only in those two pages.
    for number, hits in found.items():
        if number not in code:
            assert {hit.split(":", 1)[0] for hit in hits} <= set(footprint.COMMAND_DOCS)
    notes = (REPO_ROOT / "docs" / "relate-notes.md").read_text(encoding="utf-8")
    (paragraph,) = [p for p in notes.split("\n\n") if p.startswith(f"The {len(unused)} it ")]
    flat = " ".join(paragraph.split())
    assert len(unused) == total - len(used) and unused
    for name in unused:
        assert name in flat, name
    for name in used:
        assert name not in flat, name


def test_the_readme_never_offers_the_cli_for_a_personal_family() -> None:
    """A family file holds one court opinion's family, and the loader refuses one whose opinion
    isn't in sources/manifest.json, so the CLI can't read a person's own family."""
    families = (REPO_ROOT / "src" / "everyheir" / "families.py").read_text(encoding="utf-8")
    assert "is not one court opinion in the manifest" in families
    flat = " ".join((text() + "\n" + TRY_IT.read_text(encoding="utf-8")).split())
    assert "or run `everyheir holdings` on a family file" not in flat
    assert "On your own family, `everyheir holdings`" not in flat
    assert (
        "If you don't want that for your own family, enter it in the web page or a phone app."
        in flat
    )


LIMIT_LINES = (
    "The page keeps an owner whose own death was refused, as an unsettled estate, and names the"
    " refusal. `everyheir holdings` refuses that date instead.",
    "A share that passes to a grandchild through a child who died first cites the descendants"
    " clause. The representation clause isn't quoted on its own yet.",
    "Death order is checked against each death's earliest date, not a day someone was known to be"
    " alive, so the engine can refuse an order the record proves.",
    "A what-if settles every recorded death before its date first, so the earlier death of someone"
    " who never held the land can stop it.",
    "On Windows, run the quick start in WSL. Its pip fallback looks for `.venv-pip/bin`, which"
    " Windows Python doesn't make.",
    "The own-family forms on the page and in both phone apps ask the widow's election only for the"
    " first holder's death. An heir's death before April 8, 1968 that leaves a widow and a child"
    " line is refused as `election_unknown` and named, and the land still opens on the deaths"
    " before it.",
)


def test_the_limits_name_what_the_engine_and_the_page_dont_do_yet() -> None:
    """Each line rests on the code as it stands."""
    engine = (REPO_ROOT / "src" / "everyheir" / "engine.py").read_text(encoding="utf-8")
    assert "planned.append(PlannedShare(kin.id, part, DESCENDANTS))" in engine
    assert "x.died_from" in (REPO_ROOT / "cypher" / "descendants.cypher").read_text(
        encoding="utf-8"
    )
    assert ".venv-pip/bin/python" in (REPO_ROOT / "scripts" / "judge-demo.sh").read_text(
        encoding="utf-8"
    )
    # The page and both phones send an election only on the first holder. The phone code marries
    # each spouse to the person picked under "Married to", as the page does.
    form = (REPO_ROOT / "web" / "src" / "ui" / "OwnFamilyForm.tsx").read_text(encoding="utf-8")
    assert form.count("spouse_election") == 1 and "{ id: holderId, died: dates" in form
    ios = (REPO_ROOT / "ios" / "EveryHeir" / "Engine" / "OwnFamily.swift").read_text(
        encoding="utf-8"
    )
    # The one election argument sits on the first holder's own person call.
    holder_ios = (
        r"id: Self\.holderID, name: trim\(holder\), died: Edit\.DateRange\(from: from, to: to\),"
    )
    assert ios.count("spouseElection:") == 1
    assert re.search(holder_ios + r"\s+spouseElection:", ios)
    assert ".marriage(a: $0.partner, b: $0.spouse)" in ios
    android = (
        REPO_ROOT / "android/app/src/main/kotlin/com/stephensookra/everyheir/engine/OwnFamily.kt"
    ).read_text(encoding="utf-8")
    holder_android = r"holderId, holder\.trim\(\), died = Edit\.DateRange\(from, to\),"
    assert android.count("spouseElection =") == 1
    assert re.search(holder_android + r"\s+spouseElection =", android)
    assert "StoreRunner.Entry.Marriage(it.partner, it.spouse)" in android
    limits = all_limits()
    for line in LIMIT_LINES:
        assert line in limits, line
    # Version 1.2, on the App Store since December 5, 2026, has the "Married to" picker
    # (docs/mobile.md), so the old line about 1.1 is gone.
    assert "iPhone version 1.1 on the App Store" not in limits


def test_the_readme_keeps_seven_limits_and_links_the_rest() -> None:
    section = text().split("### Limits", 1)[1].split("\n### ", 1)[0]
    bullets = [line for line in section.splitlines() if line.startswith("- ")]
    # The sixth names the quoted clauses the engine doesn't apply (rules/coverage.json), and the
    # seventh says the graph holds only who was entered.
    assert len(bullets) == 7
    assert "[docs/limits.md](docs/limits.md)" in section
    page = LIMITS.read_text(encoding="utf-8")
    moved = [line for line in page.splitlines() if line.startswith("- ")]
    assert moved and not set(moved) & set(bullets)


REMOTE_HEIRS_LIMITS = (
    "A day someone was seen alive doesn't place their birth. A relative whose birth range overlaps"
    " the death is refused as `birth_unclear` even when they were seen alive before it, because a"
    " sighting can contradict the family. A death before the decedent's does place them.",
    "A relative born after the death, other than the decedent's own child, is refused as"
    " `born_after`. No quote covers that case, and one conceived before the death may count.",
    "Dates carry no time zone, so every date is read on one clock. A child born after the death"
    " counts as living 120 hours when a day they were alive is seven or more days after the"
    " birth.",
)


def test_the_remote_heirs_limits_rest_on_the_code() -> None:
    """The status queries test a death before a birth range, and no sighting, for birth_unclear;
    a relative's born_after refuses; the after-born rule counts seven days."""
    import inspect

    from everyheir import engine

    for name in ("descendants.cypher", "remote_kin.cypher"):
        lines = (REPO_ROOT / "cypher" / name).read_text(encoding="utf-8").splitlines()
        (unclear,) = [line for line in lines if "THEN 'birth_unclear'" in line]
        assert "alive_on" not in unclear, name
        assert any("THEN 'predeceased'" in line for line in lines), name
    assert '"born_after"' in inspect.getsource(engine._blocked)
    assert engine.AFTER_BIRTH_DAYS == 7
    limits = all_limits()
    for line in REMOTE_HEIRS_LIMITS:
        assert line in limits, line
    assert "The descendant, relative and holdings reads follow every path" in limits


TRACT_IDS = (
    "DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl"
    " 'MATCH (t:Tract) RETURN t.id AS tract'"
)


def test_the_raw_relate_line_says_an_unknown_tract_prints_nothing() -> None:
    """The raw holdings query takes any tract id. An unknown one gives no rows and exit 0, so the
    README says what no rows means and gives the line that lists the ids."""
    text = " ".join(TRY_IT.read_text(encoding="utf-8").split())
    assert (
        "An unknown tract id prints nothing and exits 0, so no rows means no tract has that id."
        " This line lists the tract ids:" in text
    )
    assert TRACT_IDS in TRY_IT.read_text(encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"} | {"DO_NOT_TRACK": "1"}
    holdings = (REPO_ROOT / "cypher" / "holdings.cypher").read_text(encoding="utf-8")
    unknown = subprocess.run(
        [
            store.relate_cli("read the store"),
            "--database",
            "data/every-heir.rl",
            "--read-only",
            "--mode",
            "jsonl",
            "--max-rows",
            "0",
            "--param",
            "tract=no-such-tract",
            "--param",
            'as_of="1920-12-31"',
            holdings,
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert (unknown.returncode, unknown.stdout) == (0, "")
    listed = subprocess.run(
        [
            store.relate_cli("read the store"),
            "--database",
            "data/every-heir.rl",
            "--read-only",
            "--mode",
            "jsonl",
            "MATCH (t:Tract) RETURN t.id AS tract",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert listed.returncode == 0
    assert [json.loads(line) for line in listed.stdout.splitlines()] == [{"tract": "reed-premises"}]


@pytest.mark.parametrize(
    ("surface", "sentence", "named"),
    [
        (
            README,
            "`everyheir check-opinions` (which `bash scripts/judge-demo.sh` runs) checks the result"
            " against court cases",
            "scripts/judge-demo.sh",
        ),
        (
            RELATE_NOTES,
            "In CI, `scripts/relate_version_assert.py` fails unless both are 1.5.0.",
            "scripts/relate_version_assert.py",
        ),
        (
            ENGINE,
            "`tests/test_readme_questions.py` runs each one read-only on `data/every-heir.rl` and"
            " checks its answer for Reed v. Norman.",
            "tests/test_readme_questions.py",
        ),
        (
            TRY_IT,
            "`tests/test_csv_import.py` imports every court family this way",
            "tests/test_csv_import.py",
        ),
        (
            LIMITS,
            "The court check and the sealed digests in `results/held-out-sealed.json` catch edits.",
            "results/held-out-sealed.json",
        ),
    ],
)
def test_each_verification_line_names_its_check(surface: Path, sentence: str, named: str) -> None:
    text = " ".join(surface.read_text(encoding="utf-8").split())
    assert sentence in text
    assert (REPO_ROOT / named).is_file()


def test_the_descendants_predicate_is_shown_whole() -> None:
    """The primitives table shows the predicate exactly as cypher/descendants.cypher has it, not
    cut off partway."""
    cypher = " ".join((REPO_ROOT / "cypher" / "descendants.cypher").read_text("utf-8").split())
    row = next(line for line in text().splitlines() if "[descendants.cypher]" in line)
    literals = re.findall(r"`([^`]+)`", row.split(" | ", 1)[0])
    start = next(i for i, lit in enumerate(literals) if lit.startswith("all(k IN "))
    shown = " ".join(literals[start:])
    # Shown as one literal per line of the Cypher, so claims_grep can find each one, and
    # together they are the whole predicate.
    assert shown == (
        "all(k IN nodes(p)[1..-1] WHERE (k.died_to IS NOT NULL AND k.died_to < x.died_from)"
        " OR EXISTS { (k)-[:DIED_WITH]-(x) })"
    )
    assert f"WHERE {shown} RETURN" in cypher


ACTION = (
    "Open the page and tap J. C. Reed: two lines, 1/2 + 1/8 = 5/8, each with the statute line"
    " behind it."
)
RELATE_SUMS = (
    "Relate works out that 5/8 itself. One Cypher query,"
    " [cypher/holdings.cypher](cypher/holdings.cypher), multiplies the fractions down each"
    " `PASSED_TO` line of descent and adds up the lines that end at the same person. Python reads"
    " the Georgia rule for each death on the command line (the page does this in TypeScript"
    " when you enter a family or edit one), works out that one death's split, and refuses when"
    " the record can't settle it."
)


def test_the_first_lines_give_one_action_and_say_relate_does_the_sum() -> None:
    """The first line says whose problem this is, and right after it a skimming judge gets the
    live demo and one thing to do on it. Before the results, the README says the 5/8 is Relate's
    arithmetic and what Python does. The page's own e2e tests pin every string the action names,
    and tests/test_holdings.py pins the sum."""
    lines = text().splitlines()
    assert lines[2] == PERSON
    assert lines[4].startswith("Live demo (no install): ")
    assert lines[6] == VIDEO
    assert lines[8] == ACTION
    assert RELATE_SUMS in lines
    assert text().index(RELATE_SUMS) < text().index("<!-- RESULTS:START -->")
    e2e = REPO_ROOT / "web" / "tests" / "e2e"
    path = (e2e / "path.e2e.ts").read_text(encoding="utf-8")
    assert "family.getByRole('button', { name: /J\\. C\\. Reed/ })" in path
    assert "toHaveText(['1/2', '1/8'])" in path
    assert "toHaveText('1/2 + 1/8 = 5/8')" in path
    land = (e2e / "land.e2e.ts").read_text(encoding="utf-8")
    assert "getByRole('link', { name: /§ 2452\\(4\\)/ })" in land
    assert "await expect(citations).toHaveCount(2);" in land


def test_the_first_2000_characters_name_relate_the_eight_states_and_the_court_check() -> None:
    """relatedb.ai/projects reads the first 2,000 characters of each README to sort projects. In
    them the README says whose problem this is, that Relate holds the family and the shares, the
    eight states, and the court check, whose figures come from facts/FACTS.json."""
    facts = json.loads((REPO_ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]

    def fact(key: str) -> Any:
        return facts[f"court.sealed.{key}"]["value"]

    court = (
        f"On {fact('families')} Georgia court cases, the engine matched {fact('matched')} of the"
        f" {fact('figures')} court figures, refused the other {fact('refused')} and named the"
        f" missing fact, and gave no wrong answer. Its predictions were committed before the"
        " court's answer file."
    )
    assert fact("mismatched") == 0
    assert fact("matched") + fact("refused") == fact("figures")
    relate = (
        "Relate is the knowledge layer: the family and every share passed at a death live in a"
        " Relate graph, and one Cypher query adds up each owner's lines of descent."
    )
    head = text()[:2000]
    assert head.splitlines()[2] == PERSON
    for sentence in (relate, court, "The web page and the command line cover land in eight states"):
        assert sentence in head, sentence
    assert head.index(PERSON) < head.index(relate) < head.index(court) < head.index("eight states")
