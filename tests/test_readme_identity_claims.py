"""Every README sentence that says two things are identical, the same, or match, outside the
generated blocks, is listed here with what backs it. A result is read from the committed results or
facts/FACTS.json. A claim about code is read from that code. A claim another test proves names that
test, which must exist. Prose (a caption, a pointer, a license line) says why it isn't a result.

A new sentence of this kind fails here until it's listed, and a listed sentence that leaves the
README fails too. The generated blocks are left out: each is written from FACTS or the results by
its own script, and that script's --check, run by scripts/verify.py, keeps it current.

The sections that moved from the README to docs (Where Relate runs, Other ways into the store,
Rebuild the data and Phone apps) are held to the same rule in MOVED, one list per doc."""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Callable
from pathlib import Path

import pytest

from everyheir.rules import REPO_ROOT

README = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
FACTS = json.loads((REPO_ROOT / "facts/FACTS.json").read_text(encoding="utf-8"))["facts"]
SAYS_SAME = re.compile(r"\b(identical|same|match(es|ed)?|byte for byte)\b", re.IGNORECASE)
ANDROID_TESTS = "android/app/src/androidTest/kotlin/com/stephensookra/everyheir"


def fact(key: str) -> object:
    return FACTS[key]["value"]


def text(path: str) -> str:
    return (REPO_ROOT / path).read_text(encoding="utf-8")


def results(path: str) -> object:
    return json.loads(text(path))


def has_test(path: str, name: str) -> bool:
    """A test function at the top of the file, by this name, that asserts something. A nested
    helper or a body of `pass` isn't a test pytest runs or one that can fail."""
    tree = ast.parse(text(path))
    return any(
        isinstance(n, ast.FunctionDef) and n.name == name and own_asserts(n) for n in tree.body
    )


def own_asserts(fn: ast.FunctionDef) -> bool:
    """Whether the function's own body asserts, leaving out functions, lambdas and classes
    defined inside it, which may never run."""
    nested = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
    stack: list[ast.AST] = list(fn.body)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Assert):
            return True
        if not isinstance(node, nested):
            stack.extend(ast.iter_child_nodes(node))
    return False


def sentences(readme: str = README) -> list[str]:
    """The README's own sentences that claim sameness, outside code, images and generated blocks.
    Code spans count as CODE, so a Cypher MATCH isn't a claim."""
    t = re.sub(r"```.*?```", "", readme, flags=re.S)
    t = re.sub(r"<!-- ([A-Z-]+):START -->.*?<!-- \1:END -->", "", t, flags=re.S)
    t = re.sub(r"`[^`\n]*`", "CODE", t)
    t = re.sub(r"<img[^>]*>", "", t)
    found = (" ".join(s.split()) for s in re.split(r"(?<=[.!?])\s+|\n", t))
    return [s for s in found if SAYS_SAME.search(s)]


def prose(why: str) -> Callable[[], bool]:
    def check() -> bool:
        return bool(why)

    return check


# Each fragment is part of exactly one README sentence.
BACKED: dict[str, Callable[[], bool]] = {
    "The same land and path on a phone.": prose("a photo caption: one court family on both"),
    # holdings.cypher collects each owner's paths and adds them in one RETURN per owner.
    "and adds up the lines that end at the same person.": lambda: (
        "WITH o, collect(part) AS parts" in text("cypher/holdings.cypher")
    ),
    "has the same SHA-256 at the end as at the start.": lambda: (
        has_test("tests/test_verify.py", "test_verify_fails_when_the_store_changes_during_the_run")
        and "hashed before and after" in text("scripts/verify.py")
    ),
    "Point your own agent at the same store": prose("a pointer to the MCP config section"),
    "has the same walk with links into the page": prose("a pointer to docs/JUDGES.md"),
    "prints how many match the walk": lambda: (
        (r := results("results/split-check.json"))["matched"] == r["families"] == 1000  # type: ignore[index]
    ),
    "the same 60 in CI.": lambda: (
        "@settings(max_examples=60, deadline=None)" in text("tests/test_properties.py")
        and has_test("tests/test_properties.py", "test_ci_runs_the_property_tests_derandomized")
    ),
    "adds up the paths that end at the same person, all in one query.": lambda: (
        "WITH o, collect(part) AS parts" in text("cypher/holdings.cypher")
    ),
    "loop and same-line marriage guards": lambda: (
        "ANY SHORTEST" in text("cypher/guard_add_marriage.cypher")
    ),
    "the engine refused all 20 times": lambda: (
        fact("model_test.full.held_out.B.open_refused")
        == fact("model_test.full.held_out.B.open_total")
        == 20
        and has_test("tests/test_verify.py", "test_the_pages_fail_when_a_published_number_drifts")
    ),
    # The run on Aura itself was by hand (docs/relate-notes.md). What CI proves is that the graph
    # copied back out of Aura gives the same 8 holdings rows as the committed store.
    "gives the same 8 owners on Neo4j Aura": lambda: (
        has_test("tests/test_aura_rebuild.py", "test_the_export_rebuilds_the_committed_stores_data")
        and '"holdings on 1920-12-31: 8 rows, the same on both stores",'
        in text("tests/test_aura_rebuild.py")
    ),
    "rebuilds a store with the same 94 nodes, 97 relationships": lambda: (
        (e := results("results/aura-export-2026-12-05.json")[0])["node_count"] == 94  # type: ignore[index]
        and e["rel_count"] == 97
        and has_test(
            "tests/test_aura_rebuild.py", "test_the_export_rebuilds_the_committed_stores_data"
        )
    ),
    "All four clients run their Cypher from the same": lambda: shared_cypher_folder(),
    "and every figure the court decided matches.": lambda: (
        fact("court.development.matched") == fact("court.development.figures") == 9
    ),
    "isn't byte for byte the one committed in": lambda: has_test(
        "tests/test_readme_court_families.py", "test_the_held_out_results_are_the_sealed_ones"
    ),
    "replays the same eight cases with today's engine.": lambda: fact("court.sealed.families") == 8,
    # The intro's court sentence is built from the sealed facts by its own test in test_readme.py.
    "On 8 Georgia court cases, the engine matched 3 of the 7 court figures": lambda: (
        (fact("court.sealed.families"), fact("court.sealed.matched"), fact("court.sealed.figures"))
        == (8, 3, 7)
        and has_test(
            "tests/test_readme.py",
            "test_the_first_2000_characters_name_relate_the_eight_states_and_the_court_check",
        )
    ),
    # The New York court lines are read from state-courts/comparison.json and the opinions by
    # their own tests in test_state_claims.py.
    "All 9 figure rows from the 4 opinions matched, with 0 wrong and 0 refused.": lambda: (
        results("state-courts/comparison.json")["summary"]["families"] == 4  # type: ignore[index]
        and has_test(
            "tests/test_state_claims.py",
            "test_the_new_york_court_lines_come_from_the_sealed_comparison",
        )
    ),
    "a complete heir list comes from the same sentence as the figure": lambda: has_test(
        "tests/test_state_claims.py", "test_the_new_york_court_caveats_rest_on_the_opinions"
    ),
    "The same session read each whole opinion, figures included": lambda: has_test(
        "tests/test_state_claims.py", "test_the_new_york_court_caveats_rest_on_the_opinions"
    ),
    # The line under the court table is computed figure by figure from today's run and the seal.
    "Its numbers are the same.": lambda: (
        "Today's engine, which changed after the seal, gives every held-out case the same result"
        " on the figures a court decided." in README
    ),
    "installs it in CODE only if they match.": lambda: has_test(
        "tests/test_install_relate.py",
        "test_a_file_that_differs_from_its_pin_is_refused_and_nothing_installed",
    ),
    "CI installs relate with the same script.": lambda: has_test(
        "tests/test_install_relate.py",
        "test_ci_installs_relate_with_the_script_and_pins_it_nowhere_else",
    ),
    "The file stays byte for byte the same.": lambda: has_test(
        "tests/test_readme_troubleshooting.py", "test_read_only_write_and_writable_copy"
    ),
    "Each line runs on it or on the same family:": prose("introduces a list of commands"),
    # A state's graph is a Graph that keeps its holdings(), which runs cypher/holdings.cypher.
    "(cypher/holdings.cypher) reads each one.": lambda: (
        "class StateGraph(Graph):" in text("src/everyheir/states/engine.py")
        and "def holdings(" not in text("src/everyheir/states/engine.py")
        and 'self.query(query("holdings")' in text("src/everyheir/engine.py")
    ),
    "you get the same eight rows as the CODE line.": lambda: (
        has_test("tests/test_mcp_door.py", "test_the_readme_config_serves_the_store_read_only")
        and 'assert body["rows"] == cli_rows()' in text("tests/test_mcp_door.py")
    ),
    "That matches the Caselaw Access Project": prose("a license line"),
    "shared on the same terms": prose("a license line"),
}


# Sections that moved from the README to docs keep the same rule. Each region runs from its
# heading to the next heading of its level, or, in docs/try-it.md, to the first line the page had
# before the move.
REGIONS: dict[str, tuple[str, str | None]] = {
    "docs/relate-notes.md": ("\n## Where Relate runs\n", "\n## "),
    "docs/try-it.md": ("\n## Other ways into the store\n", "\nAn unknown tract id prints nothing"),
    "docs/engine.md": ("\n## Rebuild the data\n", "\n## "),
    "docs/mobile.md": ("\n## Phone apps\n", "\n## "),
}


def region(path: str, page: str | None = None) -> str:
    """The moved section of a doc."""
    start, end = REGIONS[path]
    body = (text(path) if page is None else page).split(start, 1)[1]
    return body.split(end, 1)[0] if end else body


# Each fragment is part of exactly one sentence of its doc's moved section.
MOVED: dict[str, dict[str, Callable[[], bool]]] = {
    "docs/relate-notes.md": {
        "CLI and the MCP server open the same file with": lambda: (
            "relate --database data/every-heir.rl --read-only" in README
            and '"--read-only", "--database", "data/every-heir.rl"' in README
        ),
        'The match is the "verified on this phone" line.': prose("names the line each phone shows"),
        "| Android | The same check.": lambda: (
            "DigestOutputStream"
            in text(
                "android/app/src/main/kotlin/com/stephensookra/everyheir/engine/BundledStore.kt"
            )
        ),
        "The working copy settles every death again and must match the reference.": lambda: (
            "actual != reference.owners"
            in text("android/app/src/main/kotlin/com/stephensookra/everyheir/engine/FamilyStore.kt")
        ),
        "| Same as the iPhone.": prose("a table cell pointing at the iPhone row"),
        "All four clients run their Cypher from the same": lambda: shared_cypher_folder(),
        "its parity tests get the same shares": lambda: (
            # A device run, recorded in docs/mobile.md. The vectors it compares against are
            # committed, and the test is in the repo.
            (REPO_ROOT / ANDROID_TESTS / "StoreParityTest.kt").is_file()
            and "StoreParityTest" in text("docs/mobile.md")
        ),
    },
    "docs/try-it.md": {
        "for a Neo4j driver on the same machine.": prose("says where a driver can connect from"),
        "and its owners match the engine's": lambda: has_test(
            "tests/test_csv_import.py", "test_an_imported_family_owns_what_the_engine_says"
        ),
    },
    "docs/engine.md": {
        "So the check compares the exports byte for byte": lambda: (
            "compares the same things with a rebuild" in text("scripts/build_store.py")
        ),
    },
    "docs/mobile.md": {
        "end with the same questions for a lawyer.": lambda: has_test(
            "tests/test_web_copy.py", "test_the_phone_worksheets_ask_the_web_worksheets_questions"
        ),
    },
}


def shared_cypher_folder() -> bool:
    return (
        "- path: ../cypher" in text("ios/project.yml")
        and 'rootDir.resolve("../cypher")' in text("android/app/build.gradle.kts")
        and "'../../../cypher/*.cypher'" in text("web/src/engine/queries.ts")
    )


def test_every_sameness_sentence_is_listed_once_and_every_listing_is_in_the_readme() -> None:
    said = sentences()
    # 24 after the moves to docs. With the moved sections the walk finds 35, and the test below
    # holds the two together to the 30 this floor was before.
    assert len(said) >= 20, "the walk must find the README's sentences"
    unlisted = [s for s in said if sum(f in s for f in BACKED) != 1]
    assert unlisted == []
    # Each listing backs one sentence, so a second copy of a claim must be listed on its own.
    not_once = [f for f in BACKED if sum(f in s for s in said) != 1]
    assert not_once == []


def test_every_sameness_sentence_in_a_moved_section_is_listed_once() -> None:
    found = 0
    for path, backed in MOVED.items():
        said = sentences(region(path))
        assert said, f"the walk found no sentence in {path}'s moved section"
        found += len(said)
        unlisted = [s for s in said if sum(f in s for f in backed) != 1]
        assert unlisted == [], path
        stale = [f for f in backed if not any(f in s for s in said)]
        assert stale == [], path
    assert found + len(sentences()) >= 30, "the walk must find the README's and the docs' sentences"


def test_every_listed_sentence_holds() -> None:
    failed = [fragment for fragment, check in BACKED.items() if not check()]
    assert failed == []
    moved = [f for backed in MOVED.values() for f, check in backed.items() if not check()]
    assert moved == []


def test_a_new_sameness_sentence_in_a_moved_section_must_be_listed() -> None:
    path = "docs/mobile.md"
    page = text(path).replace(
        "\n## Phone apps\n", "\n## Phone apps\n\nThe phone gives the same answer as the page.\n", 1
    )
    said = sentences(region(path, page))
    assert [s for s in said if not any(f in s for f in MOVED[path])] == [
        "The phone gives the same answer as the page."
    ]


def test_a_new_sameness_sentence_must_be_listed() -> None:
    planted = README + "\n\nThe phone gives the same answer as the page.\n"
    said = sentences(planted)
    assert [s for s in said if not any(f in s for f in BACKED)] == [
        "The phone gives the same answer as the page."
    ]


def test_backed_checks_fail_when_what_backs_them_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    """A record that didn't match, a fact that moved, or a test reduced to `pass` each fails
    the entry that rests on it."""
    import sys

    here = sys.modules[__name__]
    record = results("results/split-check.json")
    assert isinstance(record, dict)
    missed = {**record, "matched": record["families"] - 1}
    monkeypatch.setattr(here, "results", lambda path: missed)
    assert BACKED["prints how many match the walk"]() is False
    monkeypatch.setattr(here, "fact", lambda key: 19 if key.endswith("open_refused") else 20)
    assert BACKED["the engine refused all 20 times"]() is False
    monkeypatch.setattr(here, "text", lambda path: "def test_a():\n    pass\n")
    assert has_test("tests/x.py", "test_a") is False
    nested = "def test_a():\n    def never():\n        assert False\n"
    monkeypatch.setattr(here, "text", lambda path: nested)
    assert has_test("tests/x.py", "test_a") is False


def test_the_test_files_named_here_exist() -> None:
    named = set(re.findall(r'"(tests/test_[a-z_]+\.py)"', Path(__file__).read_text("utf-8")))
    assert named and all((REPO_ROOT / n).is_file() for n in named)
