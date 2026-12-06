"""The README's excerpt of cypher/holdings.cypher is the file's own text: each run of lines
between elisions appears in the file, unchanged, contiguous and in order, and an elision
stands for lines the file really has."""

from __future__ import annotations

import re

from everyheir.rules import REPO_ROOT

ELISION = "// ... the fractions multiplied along each path and added up per owner"
FENCE = re.compile(r"```cypher\n(?P<body>.*?)```", re.S)


def excerpt() -> list[str]:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## How it uses Relate", 1)[1].split("\n## ", 1)[0]
    blocks = [m["body"] for m in FENCE.finditer(section) if "PASSED_TO" in m["body"]]
    assert len(blocks) == 1, "one cypher excerpt of the holdings query in How it uses Relate"
    return blocks[0].splitlines()


def test_the_readme_excerpt_is_the_holdings_querys_own_text() -> None:
    lines = excerpt()
    assert 6 <= len(lines) <= 10
    source = (REPO_ROOT / "cypher" / "holdings.cypher").read_text(encoding="utf-8").splitlines()
    runs: list[list[str]] = [[]]
    for line in lines:
        if line == ELISION:
            runs.append([])
        else:
            runs[-1].append(line)
    assert all(runs), "an elision never starts or ends the excerpt, and two never touch"
    at = 0
    for run in runs:
        starts = [i for i in range(at, len(source)) if source[i : i + len(run)] == run]
        assert starts, f"not in cypher/holdings.cypher in order: {run[0]!r}"
        if at:
            assert starts[0] > at, "an elision stands for at least one line of the file"
        at = starts[0] + len(run)
    assert lines[0].startswith("MATCH (t:Tract")
    assert any("MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)" in line for line in lines)
