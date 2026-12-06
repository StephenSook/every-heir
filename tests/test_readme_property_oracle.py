"""The README's property-test line names the oracle and its example count as the test sets them."""

from __future__ import annotations

import ast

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
    line = (
        "A property test checks the engine against a second method."
        " [tests/test_properties.py](tests/test_properties.py) makes"
        f" {n} random family trees, works out each split with a plain recursive walk of the tree"
        " in Python, without the graph, and the engine's answer has to match it exactly, share for"
        " share. Run it with `uv run pytest tests/test_properties.py`. CI runs the same"
        f" {n} trees every time."
    )
    assert line in readme
    # The oracle compares exact fractions with the walk's, and the walk never opens the graph.
    source = PROPERTIES.read_text(encoding="utf-8")
    assert "assert shares == want" in source
    assert "def expected(spouse: bool, children: list[Node])" in source
