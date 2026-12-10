"""claims/claims.yml: every claim a judge reads names the surface it's on, its exact wording, and
the file that does it. scripts/claims_grep.py checks each row: the wording is on the surface, a
WIRED row's proof is in the named files and its named test is defined, a BLOCKED row's wording is
on no surface yet, and every literal in the README's CLAIMS block has a row."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_claims_grep() -> Any:
    spec = importlib.util.spec_from_file_location(
        "claims_grep", ROOT / "scripts" / "claims_grep.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def cg() -> Any:
    return load_claims_grep()


README = (
    "# App\n\nIt opens the store read-only and pins relate-db 1.5.0.\n\n"
    "<!-- CLAIMS:START -->\n- `read_only=True`\n<!-- CLAIMS:END -->\n"
)
LEDGER = """# A test ledger.
- id: read-only
  surface: "README.md"
  says: "opens the store read-only"
  technology: "relate.Database"
  proof: "read_only=True"
  in: ["src/app.py"]
  test: "tests/test_app.py::test_reads_only"
  status: WIRED
- id: pin
  surface: "README.md"
  says: "pins relate-db 1.5.0"
  technology: "relate-db"
  proof: "relate-db==1.5.0"
  in: ["pyproject.toml"]
  untested: "a pin the package manager reads"
  status: WIRED
- id: later
  surface: "README.md"
  says: "a phone app"
  technology: "iOS"
  proof: "SwiftUI"
  in: ["ios/App.swift"]
  status: BLOCKED
  reason: "not built yet"
"""


def repo(tmp_path: Path, **files: str) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    base = {
        "README.md": README,
        "claims/claims.yml": LEDGER,
        "src/app.py": "db = relate.Database(path, read_only=True)\n",
        "pyproject.toml": 'dependencies = ["relate-db==1.5.0"]\n',
        "tests/test_app.py": "def test_reads_only():\n    assert True\n",
    }
    for name, text in (base | files).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def problems(cg: Any, root: Path) -> list[str]:
    found, _ = cg.ledger_problems(root, root / "claims" / "claims.yml", root / "README.md")
    return list(found)


def test_a_ledger_that_matches_its_surfaces_and_code_passes(cg: Any, tmp_path: Path) -> None:
    root = repo(tmp_path)
    found, lines = cg.ledger_problems(root, root / "claims/claims.yml", root / "README.md")
    assert found == []
    tested = "tested by tests/test_app.py::test_reads_only"
    assert f"read-only: WIRED, read_only=True in src/app.py, {tested}" in lines
    untested = "untested (a pin the package manager reads)"
    assert f"pin: WIRED, relate-db==1.5.0 in pyproject.toml, {untested}" in lines
    assert "WIRED rows: 1 name their test, 1 say why no test can check them" in lines
    assert "later: BLOCKED (not built yet)" in lines


def test_a_wired_claim_with_no_proof_in_its_files_fails(cg: Any, tmp_path: Path) -> None:
    root = repo(tmp_path, **{"src/app.py": "db = relate.Database(path)\n"})
    assert problems(cg, root) == ["read-only: 'read_only=True' is in none of src/app.py"]


def test_the_proof_must_be_in_the_named_files_not_anywhere(cg: Any, tmp_path: Path) -> None:
    root = repo(
        tmp_path,
        **{"src/app.py": "db = relate.Database(path)\n", "src/other.py": "read_only=True\n"},
    )
    assert problems(cg, root) == ["read-only: 'read_only=True' is in none of src/app.py"]


def test_a_named_file_that_does_not_exist_fails(cg: Any, tmp_path: Path) -> None:
    root = repo(tmp_path)
    (root / "pyproject.toml").unlink()
    assert problems(cg, root) == ["pin: pyproject.toml is not in the repo"]


def test_wording_that_is_not_on_its_surface_fails(cg: Any, tmp_path: Path) -> None:
    root = repo(tmp_path, **{"README.md": README.replace("pins relate-db", "uses relate-db")})
    assert problems(cg, root) == ["pin: README.md does not say 'pins relate-db 1.5.0'"]


def test_wording_matches_across_a_wrapped_line(cg: Any, tmp_path: Path) -> None:
    wrapped = README.replace("pins relate-db 1.5.0", "pins\nrelate-db   1.5.0")
    assert problems(cg, repo(tmp_path, **{"README.md": wrapped})) == []


def test_a_blocked_claim_already_on_its_surface_fails(cg: Any, tmp_path: Path) -> None:
    root = repo(tmp_path, **{"README.md": README + "\nThere's a phone app.\n"})
    assert problems(cg, root) == ["later: BLOCKED, but README.md already says 'a phone app'"]


def test_a_blocked_claim_needs_a_reason(cg: Any, tmp_path: Path) -> None:
    root = repo(
        tmp_path, **{"claims/claims.yml": LEDGER.replace('  reason: "not built yet"\n', "")}
    )
    assert problems(cg, root) == ["later: a BLOCKED row needs a reason"]


def test_a_readme_claim_with_no_ledger_row_fails(cg: Any, tmp_path: Path) -> None:
    readme = README.replace("- `read_only=True`\n", "- `read_only=True`\n- `begin_transaction`\n")
    root = repo(
        tmp_path, **{"README.md": readme, "src/app.py": "read_only=True\nbegin_transaction\n"}
    )
    assert problems(cg, root) == [
        "README.md CLAIMS literal 'begin_transaction' has no WIRED row with that proof"
    ]


TABLE_README = (
    "# App\n\n<!-- CLAIMS:START -->\n| Primitive | Where | What it does |\n| --- | --- | --- |\n"
    '| `read_only=True`, `[cli, "clone", str(folder)]` | app.py | Opens it read-only. |\n'
    "| `begin_transaction` | app.py | Settles a death. |\n<!-- CLAIMS:END -->\n"
)


def test_a_claims_table_gives_each_literal_in_its_first_cell(cg: Any, tmp_path: Path) -> None:
    """The README's block is its primitives table: every literal in a body row's first cell is a
    claim, in order, and a comma inside a literal stays in it."""
    readme = tmp_path / "README.md"
    readme.write_text(TABLE_README, encoding="utf-8")
    assert cg.read_claims(readme) == [
        "read_only=True",
        '[cli, "clone", str(folder)]',
        "begin_transaction",
    ]


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("| --- | --- | --- |\n", "", "header row, a divider"),
        ("| `begin_transaction` |", "| begin_transaction |", "code literal in the row's first"),
        ("| `begin_transaction` |", "| `read_only=True` |", "no duplicates"),
        ("| `begin_transaction` |", "| `REPLACE_ME` |", "one exact code literal"),
    ],
)
def test_a_claims_table_that_isnt_one_is_refused(
    cg: Any, tmp_path: Path, old: str, new: str, reason: str
) -> None:
    readme = tmp_path / "README.md"
    assert TABLE_README.count(old) == 1
    readme.write_text(TABLE_README.replace(old, new), encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        cg.read_claims(readme)


def test_a_wired_claim_names_its_test_or_says_why_none_can(cg: Any, tmp_path: Path) -> None:
    ledger = LEDGER.replace('  untested: "a pin the package manager reads"\n', "")
    assert problems(cg, repo(tmp_path, **{"claims/claims.yml": ledger})) == [
        'pin: name its test (test: "path::name") or say why none can (untested: "...")'
    ]


def test_a_claim_cannot_both_name_a_test_and_say_it_has_none(cg: Any, tmp_path: Path) -> None:
    both = '  untested: "a pin"\n  test: "tests/test_app.py::test_reads_only"\n'
    ledger = LEDGER.replace('  untested: "a pin the package manager reads"\n', both)
    assert problems(cg, repo(tmp_path, **{"claims/claims.yml": ledger})) == [
        "pin: give a test or an untested reason, not both"
    ]


def test_the_named_test_must_be_defined_in_its_file(cg: Any, tmp_path: Path) -> None:
    root = repo(tmp_path, **{"tests/test_app.py": "def test_reads_only_twice():\n    pass\n"})
    assert problems(cg, root) == [
        "read-only: tests/test_app.py defines no test named 'test_reads_only'"
    ]


def test_the_named_test_file_must_be_in_the_repo(cg: Any, tmp_path: Path) -> None:
    root = repo(tmp_path)
    (root / "tests" / "test_app.py").unlink()
    assert problems(cg, root) == ["read-only: test file tests/test_app.py is not in the repo"]


def test_a_test_is_a_path_and_a_name(cg: Any, tmp_path: Path) -> None:
    ledger = LEDGER.replace('"tests/test_app.py::test_reads_only"', '"tests/test_app.py"')
    assert problems(cg, repo(tmp_path, **{"claims/claims.yml": ledger})) == [
        "read-only: test 'tests/test_app.py' is not path::name"
    ]


@pytest.mark.parametrize(
    ("path", "text", "name"),
    [
        ("ios/AppTests.swift", "    func testReadsOnly() throws {\n", "testReadsOnly"),
        ("android/AppTest.kt", "    @Test\n    fun readsOnly() {\n", "readsOnly"),
        ("web/app.e2e.ts", "test('reads_only', async ({ page }) => {\n", "reads_only"),
        ("scripts/ci-local.sh", "check reads-only python3 -I guard.py\n", "reads-only"),
    ],
)
def test_each_kind_of_test_file_is_read_by_its_own_syntax(
    cg: Any, tmp_path: Path, path: str, text: str, name: str
) -> None:
    ledger = LEDGER.replace('"tests/test_app.py::test_reads_only"', json.dumps(f"{path}::{name}"))
    root = repo(tmp_path / "a", **{"claims/claims.yml": ledger, path: text})
    assert problems(cg, root) == []
    other = ledger.replace(f"::{name}", f"::{name}X")
    root = repo(tmp_path / "b", **{"claims/claims.yml": other, path: text})
    assert problems(cg, root) == [f"read-only: {path} defines no test named '{name}X'"]


def test_a_file_kind_with_no_known_test_syntax_is_refused(cg: Any, tmp_path: Path) -> None:
    ledger = LEDGER.replace('"tests/test_app.py::test_reads_only"', '"docs/notes.md::reads"')
    root = repo(tmp_path, **{"claims/claims.yml": ledger, "docs/notes.md": "reads\n"})
    assert problems(cg, root) == ["read-only: no test syntax is known for .md files"]


def test_ids_are_unique_and_statuses_known(cg: Any, tmp_path: Path) -> None:
    doubled = LEDGER.replace("- id: pin", "- id: read-only")
    assert "read-only: id used twice" in problems(
        cg, repo(tmp_path, **{"claims/claims.yml": doubled})
    )
    odd = LEDGER.replace("status: WIRED\n- id: pin", "status: DONE\n- id: pin")
    root = repo(tmp_path / "b", **{"claims/claims.yml": odd})
    assert problems(cg, root) == ["read-only: status must be WIRED or BLOCKED, not 'DONE'"]


@pytest.mark.parametrize(
    "line",
    [
        "  says: opens the store: read-only",
        "  says: 'single quotes'",
        "  in: [src/app.py]",
        '    nested: "x"',
        "  says: |",
    ],
)
def test_the_ledger_is_json_valued_yaml_and_nothing_else(cg: Any, line: str) -> None:
    text = LEDGER.replace('  says: "opens the store read-only"', line)
    with pytest.raises(ValueError):
        cg.parse_ledger(text)


def test_every_row_has_every_field(cg: Any) -> None:
    with pytest.raises(ValueError, match="read-only: missing proof"):
        cg.parse_ledger(LEDGER.replace('  proof: "read_only=True"\n', "", 1))


def test_the_repos_own_ledger_passes_and_covers_the_readme() -> None:
    run = subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts" / "claims_grep.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    cg = load_claims_grep()
    rows = cg.parse_ledger((ROOT / "claims" / "claims.yml").read_text(encoding="utf-8"))
    assert len(rows) >= 25
    surfaces = {r["surface"] for r in rows}
    assert {"README.md", "docs/JUDGES.md"} <= surfaces
    claims = cg.read_claims(ROOT / "README.md")
    proofs = {r["proof"] for r in rows if r["status"] == "WIRED" and r["surface"] == "README.md"}
    assert set(claims) <= proofs


def test_phone_apps_prose_and_feature_cells_match_the_ledger() -> None:
    """Check the phone claims in prose and in the platform cells that replaced it. The README's
    Phone apps section keeps the store lines, and docs/mobile.md's holds the feature table and
    the rest. Each prose sentence in either is a ledger row on that surface."""
    cg = load_claims_grep()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    mobile = (ROOT / "docs" / "mobile.md").read_text(encoding="utf-8")
    parts = {
        "README.md": readme.split("\n### Phone apps\n", 1)[1].split("\n### ", 1)[0],
        "docs/mobile.md": mobile.split("\n## Phone apps\n", 1)[1].split("\n## ", 1)[0],
    }
    rows = cg.parse_ledger((ROOT / "claims" / "claims.yml").read_text(encoding="utf-8"))
    places = ("The full record is in ",)
    # The README keeps its four store and build sentences, and docs/mobile.md the six or more
    # the README's section held before.
    floors = {"README.md": 4, "docs/mobile.md": 6}
    for surface, part in parts.items():
        says = {r["says"] for r in rows if r["status"] == "WIRED" and r["surface"] == surface}
        prose = " ".join(line for line in part.splitlines() if not line.startswith("|"))
        sentences = re.split(r"(?<=\.)\s+", " ".join(prose.split()))
        assert len(sentences) >= floors[surface], (surface, sentences)
        loose = [s for s in sentences if s not in says and not s.startswith(places)]
        assert not loose, (surface, loose)
    section = parts["docs/mobile.md"]

    # The table repeats in cells what the claimed sentences say: every feature is in all three.
    table = [line.strip("|").split(" | ") for line in section.splitlines() if line.startswith("|")]
    features = [tuple(cell.strip() for cell in row) for row in table[2:]]
    assert [row[0] for row in features] == [
        "Reed v. Norman, the court family",
        "A family you enter yourself",
        "All nine court families",
        "Search the law by its own words",
        "The will notice on the family form",
        "The worksheet's questions for a lawyer",
    ]
    assert all(row[1:] == ("Yes", "Yes", "Yes") for row in features), features


def test_only_claims_no_test_can_check_go_untested() -> None:
    """Every literal in the README's CLAIMS block names a test. The rows with none are store
    records (which App Store builds predate the phone worksheets' questions among them), runs on
    real phones, the Docker page, one guard branch with no planted control, the held-out agent's
    model, read from a session log, and the run on Neo4j Aura: adding another needs this list
    changed on purpose."""
    cg = load_claims_grep()
    rows = cg.parse_ledger((ROOT / "claims" / "claims.yml").read_text(encoding="utf-8"))
    literals = set(cg.read_claims(ROOT / "README.md"))
    named = [r for r in rows if r["surface"] == "README.md" and r["proof"] in literals]
    assert named and all(r.get("test") for r in named)
    untested = {str(r["id"]) for r in rows if r["status"] == "WIRED" and not r.get("test")}
    assert untested == {
        "docker-compose-page",
        "phone-ios-approved",
        "phone-ios-device",
        "phone-android-devices",
        "phone-apk-internet-fails",
        "ai-use-held-out-model",
        "phone-android-published",
        "phone-ios-on-store",
        "phone-ios-eight-states-in-review",
        "states-ny-court-no-florida",
        "states-phone-labels-no-ny-check",
        "phone-worksheet-questions-predate",
        "phone-court-families-search-will-predate",
        "aura-same-cypher-file",
    }


def test_a_git_failure_is_an_error_not_a_file_missing_from_the_repo(
    cg: Any, tmp_path: Path
) -> None:
    """In a container, git refuses a checkout another user owns ("dubious ownership") and
    exits 128. That once printed 131 claims as "is not in the repo". A folder git can't read
    gives the same exit, so the check has to say git failed instead."""
    (tmp_path / "README.md").write_text("# App\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"git check-ignore failed for 'README\.md'"):
        cg._in_repo(tmp_path, "README.md")
