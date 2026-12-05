"""The README's "Port it to another state" section names files, functions, quote ids and
scripts. Each one is checked here against the code, so the steps can't drift from it."""

from __future__ import annotations

import inspect

from everyheir import engine, rules
from everyheir.rules import REPO_ROOT


def section() -> str:
    text = (REPO_ROOT / "docs/porting.md").read_text(encoding="utf-8")
    return text.split("\n### Port it to another state\n", 1)[1].split("\n### ", 1)[0]


def test_load_rules_reads_the_one_rules_file_the_section_names() -> None:
    assert "`rules/georgia.json`" in section() and "`load_rules`" in section()
    assert '"rules" / "georgia.json"' in inspect.getsource(rules.load_rules)


def test_the_quote_ids_it_names_are_the_ones_the_engine_keys_on() -> None:
    keyed = {engine.SPOUSE_WITH_DESCENDANTS, engine.DESCENDANTS, engine.NEAREST_DEGREE}
    assert keyed == {"spouse-and-descendants", "children-first-degree", "nearest-degree"}
    assert all(f"`{q}`" in section() for q in keyed)


def test_the_scripts_and_files_it_names_exist() -> None:
    for path in (
        "scripts/fetch_sources.py",
        "scripts/record_person_check.py",
        "sources/manifest.json",
    ):
        assert f"`{path}`" in section() and (REPO_ROOT / path).is_file(), path
    assert "`uv run everyheir check-opinions`" in section()


def test_an_unverified_or_unchecked_era_is_refused_as_the_section_says() -> None:
    source = inspect.getsource(engine.Graph._checked_era)
    assert '"unverified_era"' in source and '"not_person_checked"' in source
