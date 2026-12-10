"""docs/relate-notes.md: every behaviour it states about Relate 1.5.0 is measured again here, each
error text it quotes is the one Relate prints, the issues it lists are the ones the README
links, and its capability table is what scripts/relate_footprint.py finds."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from everyheir import store
from everyheir.cypher import IN_BAND_CONFIG, query
from everyheir.rules import REPO_ROOT
from test_readme import listed

NOTES = REPO_ROOT / "docs" / "relate-notes.md"
README = REPO_ROOT / "README.md"
# The issues as `gh issue list` printed them, saved by scripts/relate_issues.py --write.
ISSUES = tuple(
    i["number"]
    for i in json.loads((REPO_ROOT / "docs" / "relate-issues.json").read_text("utf-8"))["issues"]
)


def notes() -> str:
    return NOTES.read_text(encoding="utf-8")


def readme_issue_notes() -> str:
    readme = README.read_text(encoding="utf-8")
    section = readme.split("### Where Relate runs\n", 1)[1].split("\n### ", 1)[0]
    (target,) = re.findall(r"\]\((docs/relate-notes\.md)\)", section)
    text: str = (README.parent / target).read_text(encoding="utf-8")
    return text


def error_of(statement: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """What relate-db 1.5.0 raises for a statement on the committed store, opened read-only."""
    monkeypatch.delenv("RELATE_PREVIEW", raising=False)
    import relate

    db: Any = relate.Database(str(store.STORE), read_only=True)
    try:
        db.execute(statement)
    except Exception as error:
        return str(error)
    finally:
        db.close()
    raise AssertionError(f"{statement} ran")


def test_there_is_no_gcd_so_the_reads_run_euclid_in_93_rounds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    said = "UnknownFunction: unknown function gcd()"
    assert said in error_of("RETURN gcd(12, 18) AS g", monkeypatch)
    assert f"`{said}`" in notes()
    for name in ("holdings", "sum_shares"):
        assert "range(1, 93)" in query(name), name
    # Lamé: the slowest pair for Euclid below a bound is two consecutive Fibonacci numbers.
    fib = [0, 1]
    while fib[-1] < 2**63:
        fib.append(fib[-1] + fib[-2])
    a, b = fib[-2], fib[-3]
    steps = 0
    while b:
        a, b = b, a % b
        steps += 1
    assert steps == 90 < 93
    assert "takes 90." in notes()


LOCAL_GCD = (
    "DEFINE FUNCTION gcd(a :: INTEGER, b :: INTEGER) :: INTEGER {"
    " RETURN reduce(w = [a, b], i IN range(1, 93) |"
    " CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0] AS g LIMIT 1 }"
    " RETURN gcd(12, 18) AS x"
)


def test_local_functions_need_their_preview_and_the_store_turns_on_only_ontology(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    said = "preview feature 'local-callables' is not enabled"
    on = relate_run("--preview", "local-callables", "--mode", "jsonl", LOCAL_GCD)
    assert on.returncode == 0 and on.stdout.strip() == '{"x":6}', on.stdout + on.stderr
    assert said in error_of(LOCAL_GCD, monkeypatch)
    text = " ".join(notes().split())
    assert f"`{said}`" in text
    assert "`DEFINE FUNCTION gcd(a :: INTEGER, b :: INTEGER) :: INTEGER { ... }`" in text
    assert "returns 6 for 12 and 18" in text
    assert "With `--preview local-callables`, the relate CLI 1.5.0 runs" in text
    assert "`DEFINE FUNCTION` is a Relate preview clause" in text
    assert IN_BAND_CONFIG == "version: 1\npreview: [ontology]\n"
    for name in ("holdings", "sum_shares"):
        assert "DEFINE FUNCTION" not in query(name), name


def test_integers_stop_at_64_bits(monkeypatch: pytest.MonkeyPatch) -> None:
    said = "integer out of range"
    assert said in error_of("RETURN 9223372036854775807 + 1 AS n", monkeypatch)
    assert f"`{said}`" in notes()
    engine_test = (REPO_ROOT / "tests" / "test_engine.py").read_text(encoding="utf-8")
    named = "test_a_holding_relate_cannot_hold_is_refused_and_leaves_the_graph"
    assert f"def {named}(" in engine_test and named in notes()


def test_a_read_only_write_is_refused_and_the_bytes_stay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    said = "WriteOnReadOnlyAccessDatabase"
    write = "MATCH (p:Person {id: 'jc-reed'}) SET p.name = 'Someone else' RETURN p.name AS name"
    assert said in error_of(write, monkeypatch)
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before
    assert f"`{said}`" in notes()


def test_safe_mode_refuses_the_holdings_query_and_the_readme_never_asks_for_it() -> None:
    def holdings(mode: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                store.relate_cli(),
                "--database",
                "data/every-heir.rl",
                "--read-only",
                mode,
                "--mode",
                "jsonl",
                "--max-rows",
                "0",
                "--param",
                "tract=reed-premises",
                "--param",
                'as_of="1920-12-31"',
                query("holdings"),
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            env={k: v for k, v in os.environ.items() if k != "RELATE_PREVIEW"}
            | {"DO_NOT_TRACK": "1"},
            timeout=60,
        )

    safe = holdings("--safe")
    assert safe.returncode == 6
    assert "SafeModeViolation" in safe.stdout + safe.stderr
    assert "unbounded read" in safe.stdout + safe.stderr
    off = holdings("--no-safe")
    assert off.returncode == 0 and len(off.stdout.splitlines()) == 8
    assert "exits 6 with `SafeModeViolation`" in notes()
    assert "--safe" not in README.read_text(encoding="utf-8")


def test_the_issues_listed_are_the_ones_the_readme_links() -> None:
    def linked(text: str) -> list[int]:
        found = re.findall(r"\(https://github\.com/relatedb/relate/issues/(\d+)\)", text)
        return sorted({int(n) for n in found})

    assert linked(notes()) == list(ISSUES)
    assert linked(readme_issue_notes()) == list(ISSUES)


def footprint_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "relate_footprint", REPO_ROOT / "scripts" / "relate_footprint.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def capability_rows(text: str) -> list[tuple[int, str, str]]:
    section = text.split("## What Every Heir uses", 1)[1]
    found = re.findall(r"(?m)^\| (\d+) \| (.+?) \| (yes|no) \|$", section)
    return [(int(n), name, used) for n, name, used in found]


def test_the_capability_table_is_what_the_footprint_finds() -> None:
    module = footprint_module()
    found, walked = module.footprint(REPO_ROOT)
    assert walked > 0
    want = [(f.number, f.name, "yes" if f.number in found else "no") for f in module.FAMILIES]
    assert len(want) == 24
    assert capability_rows(notes()) == want
    used = sum(1 for _, _, u in want if u == "yes")
    code = module.in_code(found)
    commands = [f.name for f in module.FAMILIES if f.number in found and f.number not in code]
    assert (
        f"{used} of the 24 are used: {len(code)} in the code, and {len(commands)} only in commands"
        f" a test runs, in the README or docs/try-it.md ({listed(commands)})."
    ) in notes()


def test_a_capability_table_that_drifts_is_caught() -> None:
    text = notes()
    planted = text.replace("| 8 | vector search | no |", "| 8 | vector search | yes |", 1)
    assert planted != text
    module = footprint_module()
    found, _ = module.footprint(REPO_ROOT)
    want = [(f.number, f.name, "yes" if f.number in found else "no") for f in module.FAMILIES]
    assert capability_rows(planted) != want


# Each issue's state, read from GitHub on 2026-12-10: the PR that fixed it and was merged upstream,
# or None while it is open. Nine fixes shipped in Relate 1.6.0 (2026-12-08): on that day GitHub's
# compare API put each fixing PR's merge commit behind the v1.6.0 tag, behind_by 0. PR #1726, for
# #1329, was merged on main on 2026-12-10, and v1.6.0...its merge commit compares ahead_by 232.
# The pull request that fixed each issue, or None while it's open. The list itself comes from
# GitHub, so an issue added there and not here fails the check below.
STATES = {
    1131: 1147,
    1132: 1149,
    1133: 1412,
    1134: 1430,
    1194: 1225,
    1195: 1231,
    1196: 1224,
    1329: 1726,
    1331: 1419,
    1332: 1416,
}


def test_the_fixing_prs_cover_exactly_the_issues_github_lists() -> None:
    assert sorted(STATES) == list(ISSUES)


def issue_link(name: str = "issue") -> str:
    """An issue link whose text number is its URL number."""
    return rf"\[#(?P<{name}>\d+)\]\(https://github\.com/relatedb/relate/issues/(?P={name})\)"


def pr_link(name: str = "pr") -> str:
    """A pull request link whose text number is its URL number."""
    return rf"\[PR #(?P<{name}>\d+)\]\(https://github\.com/relatedb/relate/pull/(?P={name})\)"


def notes_states(text: str) -> dict[int, int | None]:
    """Issue to fixing PR (None when open), from the status column of the notes' issue table."""
    section = text.split("## Issues I filed on Relate", 1)[1].split("\n## ", 1)[0]
    states: dict[int, int | None] = {}
    for line in section.splitlines():
        row = re.match(rf"^\| {issue_link()} \| .+ \| (?P<status>.+) \|$", line)
        if not row:
            continue
        status = row.group("status")
        fixed = re.fullmatch(rf"Merged upstream in {pr_link()}, 2026-12-\d\d", status)
        assert fixed or status == "Open", status
        states[int(row.group("issue"))] = int(fixed.group("pr")) if fixed else None
    return states


def test_the_readme_and_notes_give_each_issues_state_and_fixing_pr() -> None:
    readme = readme_issue_notes()
    assert notes_states(notes()) == STATES
    assert notes_states(readme) == STATES
    for text in (notes(), readme):
        assert "next release" not in text.lower()
        assert "none is in a release yet" not in text
        assert "Nine shipped in Relate 1.6.0, released on 2026-12-08" in text
        assert "merged on main on 2026-12-10, after 1.6.0, so no release holds it yet" in text
    front = README.read_text(encoding="utf-8")
    assert (
        "All ten are fixed upstream: nine shipped in Relate 1.6.0, released on 2026-12-08,"
        " and the tenth, a help text fix, was merged on main on 2026-12-10."
    ) in front


def test_a_state_that_drifts_is_caught() -> None:
    readme = readme_issue_notes()
    planted = readme.replace(
        "[PR #1231](https://github.com/relatedb/relate/pull/1231)",
        "[PR #1224](https://github.com/relatedb/relate/pull/1224)",
        1,
    )
    assert planted != readme
    with pytest.raises(AssertionError):
        assert notes_states(planted) == STATES


CAP_TEXT = (
    "`--logical-graph-size-limit` caps the graph and indexes Relate builds in memory. It stops a"
    " statement that builds data past the cap: creating 2,000 nodes in an in-memory store stops at"
    " a 20,000-byte cap with `capacity exceeded` and exit 1, and runs at 1 MB."
)


def relate_run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["relate", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "DO_NOT_TRACK": "1"},
    )


def test_the_size_cap_binds_when_a_statement_builds_data() -> None:
    assert CAP_TEXT in " ".join(notes().split())
    build = "UNWIND range(1, 2000) AS i CREATE (:N {i: i, s: 'some text to take up room'})"
    build += " RETURN count(*) AS c"
    small = relate_run("--logical-graph-size-limit", "20000", "--mode", "jsonl", build)
    assert small.returncode == 1 and "capacity exceeded" in small.stdout + small.stderr
    roomy = relate_run("--logical-graph-size-limit", "1mb", "--mode", "jsonl", build)
    assert roomy.returncode == 0 and roomy.stdout.strip() == '{"c":2000}'


def test_the_size_cap_does_not_bind_when_relate_only_reads(tmp_path: Path) -> None:
    """A read-only open and a --load read the committed file under a 1-byte cap and give every
    owner, and an import runs under a 2,000-byte cap. So the project sets no cap."""
    holdings = (REPO_ROOT / "cypher" / "holdings.cypher").read_text(encoding="utf-8")
    params = ["--param", "tract=reed-premises", "--param", 'as_of="1920-12-31"']
    for opened in (
        ["--database", "data/every-heir.rl", "--read-only"],
        ["--load", "data/every-heir.rl"],
    ):
        run = relate_run(
            *opened, "--logical-graph-size-limit", "1", "--mode", "jsonl", "--max-rows", "0",
            *params, holdings,
        )  # fmt: skip
        assert run.returncode == 0, run.stderr
        assert len(run.stdout.splitlines()) == 8, opened
    csv = "data/csv/reed-v-norman"
    run = relate_run(
        "--logical-graph-size-limit", "2000", "import", "--database", str(tmp_path / "reed.rl"),
        "--nodes", f"Person={csv}/people.csv", "--nodes", f"Tract={csv}/tracts.csv",
        "--relationships", f"HELD={csv}/held.csv",
        "--relationships", f"PASSED_TO={csv}/passed_to.csv",
    )  # fmt: skip
    assert run.returncode == 0, run.stderr
    flat = " ".join(notes().split())
    assert "It doesn't apply when Relate only reads." in flat
    assert "so the project sets no cap" in flat


def test_push_stops_on_the_graph_types_endpoint_constraints(tmp_path: Path) -> None:
    """The notes' #1332 section, run on the committed store: 16 endpoint constraints whose
    properties column is null, and a push that stops on them before it plans anything."""
    flat = " ".join(notes().split())
    assert "I filed it as [#1332](https://github.com/relatedb/relate/issues/1332)." in flat
    assert "8 `RELATIONSHIP_SOURCE_LABEL` and 8 `RELATIONSHIP_TARGET_LABEL` constraints" in flat
    shown = relate_run(
        "--database", "data/every-heir.rl", "--read-only", "--mode", "jsonl", "--max-rows", "0",
        "SHOW CONSTRAINTS",
    )  # fmt: skip
    assert shown.returncode == 0, shown.stderr
    rows = [json.loads(line) for line in shown.stdout.splitlines() if line.startswith("{")]
    kinds = sorted(row["type"] for row in rows if row["properties"] is None)
    assert kinds == ["RELATIONSHIP_SOURCE_LABEL"] * 8 + ["RELATIONSHIP_TARGET_LABEL"] * 8
    # The dry run never connects, so the address is a placeholder on this machine.
    creds = tmp_path / "unused.env"
    creds.write_text(
        "NEO4J_URI=http://127.0.0.1:9\nNEO4J_USERNAME=none\nNEO4J_PASSWORD=none\n",
        encoding="utf-8",
    )
    creds.chmod(0o600)
    # Push takes the store's writer lock, a dry run included, so it runs on a copy: on the
    # committed file it fails with "storage locked" whenever another test has it open.
    copy = tmp_path / "every-heir.rl"
    shutil.copyfile(REPO_ROOT / "data" / "every-heir.rl", copy)
    push = relate_run("push", "--to", str(creds), "--database", str(copy), "--dry-run")
    assert push.returncode == 1
    assert 'a SHOW CONSTRAINTS row is missing list column "properties"' in push.stdout + push.stderr
    assert "storage locked" not in push.stdout + push.stderr


def test_the_rows_recorded_on_aura_are_the_committed_stores() -> None:
    """The Aura run can't be repeated in CI, so its recorded rows are held to what the committed
    store gives for the same file and parameters: every owner and share, J. C. Reed's 2 paths,
    and died_unsettled false on every row."""
    section = notes().split("## The same Cypher file on Neo4j Aura\n", 1)[1].split("\n## ", 1)[0]
    assert "Neo4j Kernel `5.27-aura`, enterprise" in section
    assert ":param {tract: 'reed-premises', as_of: '1920-12-31'}" in section
    recorded = dict(re.findall(r"^\| `([a-z0-9-]+)` \| (\d+/\d+) \|$", section, re.MULTILINE))
    holdings = (REPO_ROOT / "cypher" / "holdings.cypher").read_text(encoding="utf-8")
    run = relate_run(
        "--database", "data/every-heir.rl", "--read-only", "--mode", "jsonl", "--max-rows", "0",
        "--param", "tract=reed-premises", "--param", 'as_of="1920-12-31"', holdings,
    )  # fmt: skip
    assert run.returncode == 0, run.stderr
    rows = [json.loads(line) for line in run.stdout.splitlines() if line.startswith("{")]
    assert recorded == {row["owner"]: f"{row['num']}/{row['den']}" for row in rows}
    assert len(recorded) == 8
    (reed,) = [row for row in rows if row["owner"] == "jc-reed"]
    assert reed["paths"] == 2 and "J. C. Reed's row has 2 paths" in section
    assert all(row["died_unsettled"] is False for row in rows)
    assert "every row has `died_unsettled` false" in section
