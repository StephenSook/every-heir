"""docs/engine.md says plainly what a table and recursive SQL could do too, and what the graph
adds here. Each thing it claims for the graph is checked against the file that does it, so the
section can't drift from the code."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE_DOC = ROOT / "docs" / "engine.md"


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def section() -> str:
    text = ENGINE_DOC.read_text(encoding="utf-8")
    return " ".join(text.split("\n## Could a table do this?\n", 1)[1].split("\n## ", 1)[0].split())


def test_the_section_says_what_recursive_sql_could_do_too() -> None:
    text = section()
    assert text.startswith("Some of it, yes. A table of child links and a recursive SQL query")
    assert "closure over parent links" in text


def test_two_paths_to_one_owner_are_multiplied_and_added_by_holdings_cypher() -> None:
    text = section()
    assert "J. C. Reed holds 5/8 of the Reed land: 1/2 straight from J. J. Reed" in text
    assert "`(g)-[:PASSED_TO]->{0,30}(o:Person)`" in text
    holdings = read("cypher/holdings.cypher")
    assert "MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)" in holdings
    assert "(z[0] / g1) * (e.num / g2)" in holdings  # the product along one path
    assert "WITH o, collect(part) AS parts" in holdings  # the paths that end at one owner


def test_each_share_edge_carries_its_rule_and_quote() -> None:
    assert "stores the rule era and the quote that set its share" in section()
    writes = read("cypher/write_shares.cypher")
    assert re.search(r"CREATE \(x\)-\[:PASSED_TO \{[^}]*rule: r\.id, quote: s\.quote", writes)
    steps = read("cypher/owner_path_steps.cypher")
    assert "rule: e.rule, quote: e.quote" in steps


def test_the_guards_use_any_shortest() -> None:
    assert "`EXISTS { MATCH ANY SHORTEST ... }`" in section()
    for name in ("guard_add_child", "guard_add_marriage"):
        assert "EXISTS { MATCH ANY SHORTEST" in read(f"cypher/{name}.cypher"), name


def test_a_what_if_always_rolls_back_and_the_counts_are_checked() -> None:
    assert "A what-if writes its shares inside one and always rolls it back" in section()
    engine = read("src/everyheir/engine.py")
    body = engine.split("    def what_if(", 1)[1].split("\n    def ", 1)[0]
    assert "self.db.begin_transaction()" in body
    assert "self.db.rollback_transaction()" in body
    assert "graph counts changed after rollback" in body
    # "the same number of nodes and edges": the counts compared are exactly these two.
    assert "GraphCounts(self.db.node_count(), self.db.relationship_count())" in body
    assert "Runs inside the transaction for that death." in read("cypher/write_shares.cypher")


def test_every_client_runs_the_same_cypher_folder() -> None:
    text = section()
    assert "The web page, both phone apps and the CLI run the same files from" in text
    assert "      - path: ../cypher" in read("ios/project.yml")
    gradle = read("android/app/build.gradle.kts")
    assert 'rootDir.resolve("../cypher")' in gradle and 'include("*.cypher")' in gradle
    assert "new URL('../cypher/', import.meta.url)" in read("web/vite.config.ts")
    assert 'Path("cypher/holdings.cypher")' in read("src/everyheir/explain.py")


def test_the_section_says_what_python_does_instead() -> None:
    text = section()
    assert (
        "What I didn't need the graph for: Python takes the one Georgia rule era a death falls"
        " under and applies the statute to work out that death's split." in text
    )
    table = ENGINE_DOC.read_text(encoding="utf-8")
    assert "| Takes the one era, refuses when the range crosses two" in table


def test_the_readme_points_at_the_section() -> None:
    readme = read("README.md")
    assert "[docs/engine.md](docs/engine.md#could-a-table-do-this)" in readme
