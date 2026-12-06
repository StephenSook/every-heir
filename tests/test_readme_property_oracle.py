"""The README's property-test line names the oracle and its example count as the test sets them."""

from __future__ import annotations

import ast

from everyheir import split_check
from everyheir.rules import REPO_ROOT

PROPERTIES = REPO_ROOT / "tests" / "test_properties.py"
ORACLE = "test_the_graph_engine_matches_a_plain_recursive_split"


def max_examples() -> int:
    """max_examples on the oracle test's @settings, read from its source."""
    tree = ast.parse(PROPERTIES.read_text(encoding="utf-8"))
    (fn,) = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == ORACLE]
    (count,) = [
        kw.value.value
        for d in fn.decorator_list
        if isinstance(d, ast.Call) and isinstance(d.func, ast.Name) and d.func.id == "settings"
        for kw in d.keywords
        if kw.arg == "max_examples" and isinstance(kw.value, ast.Constant)
    ]
    assert isinstance(count, int)
    return count


def test_the_readme_gives_the_oracles_example_count_and_command() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    n = max_examples()
    assert n == 60
    assert split_check.COUNT == 1000
    line = (
        "A property test checks the engine against a second method:"
        " [src/everyheir/split_check.py](src/everyheir/split_check.py) works out each split with"
        " a plain recursive walk of the family tree in Python, without the graph."
        f" `uv run python scripts/split_check.py` settles {split_check.COUNT:,} generated"
        " families through the graph and prints how many match the walk, as the results table"
        " above shows. Both the shares the engine returns and the owners `cypher/holdings.cypher`"
        " reads back from the graph must equal the walk's, and a run takes a few minutes."
        " [tests/test_properties.py](tests/test_properties.py) draws"
        f" {n} more trees with Hypothesis on every test run, the same {n} in CI."
    )
    assert line in readme
    # The test and the command use the one walk, which compares exact fractions and never opens
    # the graph.
    assert "from everyheir.split_check import" in PROPERTIES.read_text(encoding="utf-8")
    walk = (REPO_ROOT / "src/everyheir/split_check.py").read_text(encoding="utf-8")
    assert "def expected(spouse: bool, children: list[Node]" in walk
    assert "return shares is not None and shares == want == owners" in walk
    assert 'held = g.holdings(f"{tag}t", ALIVE)' in walk
