"""docs/refusals.json lists every refusal code the engine can raise, with one plain reason and
one fix each, so the page and both phones show the same words."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys

import pytest

from everyheir import mcp_server, refusals
from everyheir.modeltest.facts import CHECK_CODES
from everyheir.modeltest.tools import TOOL_CODES
from everyheir.rules import REPO_ROOT, load_rules

COMMITTED = REPO_ROOT / "docs" / "refusals.json"


def literal_refusal_codes() -> set[str]:
    """Read literal codes in refusal calls, code tuples and CLI messages."""
    codes: set[str] = set()
    for path in (REPO_ROOT / "src" / "everyheir").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            match node:
                case ast.Call(func=fn, args=[ast.Constant(value=str() as code), *_]):
                    if getattr(fn, "id", getattr(fn, "attr", "")) in (
                        "Reason",
                        "Refused",
                        "refuse",
                        "_refusal",
                    ):
                        codes.add(code)
                case ast.Call(func=ast.Name(id="_Refuse"), args=items):
                    for item in items:
                        match item:
                            case ast.Tuple(elts=[ast.Constant(value=str() as code), _]):
                                codes.add(code)
                case ast.Tuple(elts=[ast.Constant(value=str() as code)]):
                    if path.stem in {"court_check", "sealed", "export"}:
                        codes.add(code)
                case ast.Constant(value=str() as message) if path.stem == "cli":
                    if match := re.match(r"\s*([a-z][a-z0-9]*(?:_[a-z0-9]+)+): ", message):
                        codes.add(match[1])
    return codes


def phone_refusal_codes(extension: str, *source_dirs: str) -> set[str]:
    """Read literal code arguments in phone refusal calls, even across lines."""
    call = re.compile(
        r"\b(?:Reason|refuse|Refused|refused|Stop|StopCard)\s*\(\s*(?:code\s*[:=]\s*)?"
        r'"([a-z][a-z0-9_]*)"\s*[,)]'
    )
    return {
        code
        for source_dir in source_dirs
        for path in (REPO_ROOT / source_dir).rglob(f"*.{extension}")
        for code in call.findall(path.read_text(encoding="utf-8"))
    }


def test_the_list_holds_every_shipped_refusal_code() -> None:
    schemas = sorted((REPO_ROOT / "eval" / "prompts").glob("*.A.schema.json"))
    assert schemas
    registered: set[str] = set()
    for path in schemas:
        schema = json.loads(path.read_text(encoding="utf-8"))
        choices = schema["properties"]["answers"]["items"]["properties"]["refusal_code"]["anyOf"]
        codes = {code for choice in choices for code in choice.get("enum", [])}
        assert codes, path
        registered.update(codes)

    swift = phone_refusal_codes("swift", "ios/EveryHeir", "ios/EveryHeirCore/Sources")
    kotlin = phone_refusal_codes(
        "kt", "android/app/src/main/kotlin", "android/core/src/main/kotlin"
    )
    assert "store_not_verified" in swift, "Swift scan missed the store check"
    assert "store_not_verified" in kotlin, "Kotlin scan missed the store check"

    gaps = {e.gap_code for e in load_rules().eras if e.gap_code}
    want = (
        literal_refusal_codes()
        | refusals.engine_codes().keys()
        | gaps
        | TOOL_CODES.keys()
        | CHECK_CODES.keys()
        | registered
        | swift
        | kotlin
        | {"inheritance_unconfirmed", "child_not_eligible"}
    )
    assert len(want) >= 38 and "share_arithmetic_out_of_range" in want and gaps
    listed = {row["code"] for row in refusals.table()}
    # The MCP entry server's own codes stay out of the list on purpose: both phones bundle it
    # (mcp_server.py, beside SCREEN_CODES), and neither runs that server.
    entry_only = set(mcp_server.ENTRY_CODES) | set(mcp_server.SCREEN_CODES)
    assert "already_married" in entry_only and not entry_only & listed
    want -= entry_only
    missing = want - listed
    assert not missing, sorted(missing)
    assert not listed - want, sorted(listed - want)


def test_no_reason_or_fix_has_a_semicolon_or_em_dash() -> None:
    for row in refusals.table():
        for wording in (row["reason"], row["fix"]):
            assert ";" not in wording and chr(0x2014) not in wording, (row["code"], wording)


def test_the_committed_list_equals_a_fresh_build() -> None:
    assert json.loads(COMMITTED.read_text(encoding="utf-8")) == refusals.document()


def test_every_row_has_a_reason_a_fix_and_when_it_happens() -> None:
    rows = refusals.table()
    assert [r["code"] for r in rows] == sorted(r["code"] for r in rows)
    for row in rows:
        assert set(row) == {"code", "when", "reason", "fix"}, row
        assert row["reason"].strip() and row["fix"].strip(), row["code"]
        assert set(row["when"]) <= WHENS and row["when"], row
        for text in (row["reason"], row["fix"]):
            assert chr(0x2014) not in text and chr(0x2013) not in text, row["code"]
    when = {r["code"]: r["when"] for r in rows}
    assert when["cycle"] == ["entry"] and when["era_span"] == ["settle"]
    assert when["earlier_death_refused"] == ["court_check"]
    assert when["store_not_verified"] == ["phone_store"]


def test_a_code_without_wording_stops_the_build() -> None:
    wording = dict(refusals.WORDING)
    wording.pop("cycle")
    with pytest.raises(refusals.WordingError, match="cycle"):
        refusals.table(wording)
    wording = {**refusals.WORDING, "not_a_code": ("a reason", "a fix")}
    with pytest.raises(refusals.WordingError, match="not_a_code"):
        refusals.table(wording)


def test_the_writer_checks_the_committed_file() -> None:
    run = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "write_refusals.py"), "--check"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr


WHENS = {"entry", "settle", "holdings", "court_check", "model_tool", "phone_store"}


def when_problems(rows: list[dict[str, object]]) -> list[str]:
    """Each `when` must be a flat, sorted, non-empty list of distinct known strings."""
    problems = []
    for row in rows:
        when = row["when"]
        if not (
            isinstance(when, list)
            and when
            and all(isinstance(w, str) and w in WHENS for w in when)
            and when == sorted(set(when))
        ):
            problems.append(f"{row['code']}: {when!r}")
    return problems


def test_when_is_a_flat_list_of_strings_in_the_committed_file() -> None:
    rows = json.loads(COMMITTED.read_text(encoding="utf-8"))["refusals"]
    assert len(rows) >= 38 and when_problems(rows) == []
    planted: list[dict[str, object]] = [
        {"code": "x", "when": [["settle"]]},
        {"code": "y", "when": "settle"},
    ]
    planted += [{"code": "z", "when": ["settle", "entry"]}, {"code": "w", "when": []}]
    assert len(when_problems(planted)) == 4


# Wording the orchestrator set for screens people type into (2026-12-02).
ALIVE_FIX = "Add a date when they were known to be alive, if the record shows one."
SET_WORDING = {
    "survivorship_unclear": (None, ALIVE_FIX),
    "no_living_descendants": (None, ALIVE_FIX),
    "bad_value": (None, "Check this entry's format."),
    "unverified_era": (
        "This rule isn't verified yet. Its quotes don't check against their source, or its"
        " statute wording hasn't been read.",
        "Nothing you can add changes this. The rule has to check first.",
    ),
    "already_settled": (
        "This death's shares are already worked out.",
        "Edit the fact you want to change. The engine replays every death it already worked out.",
    ),
    "facts_frozen": (
        "Shares are already worked out, so this needs to be an edit.",
        "An edit replays every worked-out death.",
    ),
    "rule_date_disputed": (
        "The start date of this rule is disputed: the 1968 act has no effective date, and"
        " Seymour v. Presley (1977) applies the old rule to deaths before July 1, 1969.",
        None,
    ),
}  # fmt: skip


def test_the_set_wording_is_used() -> None:
    rows = {r["code"]: r for r in refusals.table()}
    for code, (reason, fix) in SET_WORDING.items():
        if reason is not None:
            assert rows[code]["reason"] == reason, code
        if fix is not None:
            assert rows[code]["fix"] == fix, code
    assert rows["rule_date_disputed"]["fix"] == refusals.GAP_FIX
    assert refusals.NO_FAMILY_FIX == "Nothing you can add changes this."
    assert sum(r["fix"].startswith(refusals.NO_FAMILY_FIX) for r in rows.values()) >= 10


def test_no_screen_text_names_a_field_or_a_file() -> None:
    for row in refusals.table():
        for text in (row["reason"], row["fix"]):
            assert "family file" not in text, row["code"]
            assert not re.search(r"\b[a-z]+_[a-z_]+\b|docs/|\.md\b|\.json\b", text), (
                row["code"],
                text,
            )


def test_gap_wording_for_a_code_that_is_not_a_gap_stops_the_build() -> None:
    with pytest.raises(refusals.WordingError, match="not_a_gap"):
        refusals.table(gap_reasons={"not_a_gap": "a reason"})


def test_the_mcp_server_refusals_have_rows_with_the_same_fix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The entry server answers bad arguments and a tool that raised with its own codes, and the
    list gives each the fix the server prints."""
    from everyheir import mcp_server
    from everyheir.modeltest.tools import Session

    rows = {r["code"]: r for r in refusals.table()}
    session = Session(load_rules())

    def refused(reply: dict[str, object]) -> dict[str, str]:
        content = reply["content"]
        assert isinstance(content, list)
        (only,) = json.loads(content[0]["text"])["refused"]
        return dict(only)

    bad = refused(mcp_server._call_tool(session, "add_person", "not an object"))

    def boom(name: str, arguments: object) -> dict[str, object]:
        raise RuntimeError("boom")

    monkeypatch.setattr(session, "call", boom)
    # A name with no schema goes straight to the session, which raises here.
    assert "no_such_tool" not in mcp_server.SCHEMAS
    error = refused(mcp_server._call_tool(session, "no_such_tool", {}))
    for got in (bad, error):
        row = rows[got["code"]]
        assert row["fix"] == got["fix"] and row["when"] == ["model_tool"], got
    assert {bad["code"], error["code"]} == {"bad_arguments", "tool_error"}


def test_the_mcp_refusal_reasons_cover_what_the_server_says() -> None:
    """Every way the server refuses arguments is bad_arguments with the same fix, and the list's
    reason names each way. tool_error's reason says what the server says: the tool raised."""
    from everyheir import mcp_server
    from everyheir.modeltest.tools import Session

    rows = {r["code"]: r for r in refusals.table()}
    session = Session(load_rules())
    # (the catalog's words for the problem, the start of the server's own reason)
    probes = {
        ("a JSON object", "The tool needs a JSON object"): ("add_child_link", "not an object"),
        ("missing", "The tool needs these fields (parent)"): ("add_child_link", {"child": "c"}),
        ("extra", "The call has extra fields ('extra')"): (
            "add_child_link",
            {"child": "c", "parent": "p", "extra": 1},
        ),
        ("a value doesn't fit", "The value for 'child' must match"): (
            "add_child_link",
            {"child": 1, "parent": "p"},
        ),
    }
    for (words, said), (tool, arguments) in probes.items():
        reply = mcp_server._call_tool(session, tool, arguments)
        (only,) = json.loads(reply["content"][0]["text"])["refused"]
        assert only["code"] == "bad_arguments" and only["fix"] == rows["bad_arguments"]["fix"]
        assert only["reason"].startswith(said), only
        assert words in rows["bad_arguments"]["reason"], words
    assert rows["tool_error"]["reason"].startswith("The tool raised ")

    def boom(name: str, arguments: object) -> dict[str, object]:
        raise RuntimeError("boom")

    raising = Session(load_rules())
    raising.call = boom  # type: ignore[method-assign]
    reply = mcp_server._call_tool(raising, "settle_all", {"deaths": []})
    (only,) = json.loads(reply["content"][0]["text"])["refused"]
    assert only == {
        "code": "tool_error",
        "reason": "The tool raised RuntimeError.",
        "fix": rows["tool_error"]["fix"],
    }


STEPS = (
    "A death is checked in steps. A missing death date, a problem with its rule era, or a family"
    " deeper than 30 generations is reported first and alone. The reasons about the heirs show once"
    " that is fixed."
)


def test_the_refusals_page_says_a_date_or_era_problem_comes_first() -> None:
    page = (REPO_ROOT / "docs" / "refusals.md").read_text(encoding="utf-8")
    assert " ".join(page.split()).count(STEPS) == 1
