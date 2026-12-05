#!/usr/bin/env python3
"""Match each literal in the README CLAIMS block (its Relate primitives table) to an application
source file, then check the claims ledger, claims/claims.yml.

Each ledger row names a claim a judge reads: the surface it's on, its exact wording, the
technology, a proof literal and the files that must hold it, and a status. A WIRED row's wording
must be on its surface and its proof in one of its files. A BLOCKED row needs a reason, and its
wording must not be on its surface yet. A WIRED row also names the test that checks it, as
`path::name`, and that file must define a test of that name; a claim no test can check (a store
record, a run on a real phone) says why in `untested` instead. Every literal in the README's
CLAIMS block needs a WIRED row with that proof. Values are JSON strings or arrays, so any YAML
1.2 reader reads the file the same way; only `id` and `status` may be bare words.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

EXTENSIONS = (
    "py",
    "rs",
    "js",
    "mjs",
    "cjs",
    "jsx",
    "ts",
    "tsx",
    "vue",
    "svelte",
    "go",
    "java",
    "kt",
    "rb",
    "cs",
    "swift",
    "sh",
    "sql",
    "cypher",
    "cql",
)
EXCLUDES = (
    "node_modules",
    "vendor",
    "dist",
    "build",
    "docs",
    "research",
    "test",
    "tests",
    "__tests__",
    "fixtures",
    "scripts/claims_grep.py",
    "scripts/check_main_green.py",
    "scripts/clean_clone_smoke.sh",
    "scripts/no_ai_trailers.sh",
    "scripts/relate_version_assert.py",
    "scripts/research_leak_guard.sh",
    "scripts/store_opens.py",
)


DIVIDER = re.compile(r"\|(?:\s*:?-+:?\s*\|)+")


def _literal(found: str, line: str) -> str:
    if not found.strip() or "REPLACE_ME" in found:
        raise ValueError(f"Expected one exact code literal per claim: {line!r}")
    return found


def read_claims(readme: Path) -> list[str]:
    """The code literals between the README's CLAIMS markers. The block is either a list, one
    `- `literal`` line per claim, or a table: a header row, a divider, then body rows whose first
    cell holds one or more literals in backticks. The README's block is its Relate primitives
    table, so the table a judge reads is the list this script checks."""
    text = readme.read_text()
    start = "<!-- CLAIMS:START -->"
    end = "<!-- CLAIMS:END -->"
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError("README needs exactly one ordered CLAIMS block")
    lines = text.split(start)[1].split(end)[0].strip().splitlines()
    table = [line for line in lines if line.startswith("|")]
    if table and (len(table) < 3 or not DIVIDER.fullmatch(table[1].strip())):
        raise ValueError("A CLAIMS table needs a header row, a divider and at least one row")
    claims: list[str] = []
    for line in lines:
        if line.startswith("|"):
            if line in table[:2]:
                continue
            first = line.strip().strip("|").split(" | ", 1)[0]
            found = re.findall(r"`([^`]+)`", first)
            if not found:
                raise ValueError(f"Expected a code literal in the row's first cell: {line!r}")
            claims.extend(_literal(literal, line) for literal in found)
            continue
        match = re.fullmatch(r"- `([^`]+)`", line)
        if not match:
            raise ValueError(f"Expected one exact code literal per claim: {line!r}")
        claims.append(_literal(match[1], line))
    if not claims or len(claims) != len(set(claims)):
        raise ValueError("CLAIMS needs at least one literal and no duplicates")
    return claims


LEDGER = Path("claims") / "claims.yml"
FIELDS = ("id", "surface", "says", "technology", "proof", "in", "status")
OPTIONAL = ("reason", "test", "untested")
# How each kind of test file defines a test named NAME. A ci-local script's `check NAME ...` line
# is a named check that its script runs and reports.
TEST_DEFINITIONS = {
    ".py": r"^\s*(?:async\s+)?def NAME\(",
    ".swift": r"^\s*func NAME\(",
    ".kt": r"^\s*fun NAME\(",
    ".ts": r"^\s*(?:test|it)\(\s*['\"]NAME['\"]",
    ".sh": r"^\s*check NAME\s",
}
STATUSES = ("WIRED", "BLOCKED")
LINE = re.compile(r"(- |  )([a-z_]+): (.+)")
BARE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def _value(key: str, raw: str, where: str) -> object:
    raw = raw.strip()
    if raw[:1] in ('"', "["):
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{where}: {key} is not a JSON value: {raw!r} ({exc})") from exc
        if key == "in":
            if not isinstance(value, list) or not value:
                raise ValueError(f"{where}: in must be a JSON array of file paths")
            if not all(isinstance(v, str) and v for v in value):
                raise ValueError(f"{where}: in must hold only non-empty strings")
            return value
        if not isinstance(value, str) or not value:
            raise ValueError(f"{where}: {key} must be a non-empty JSON string")
        return value
    if key in ("id", "status") and BARE.fullmatch(raw):
        return raw
    raise ValueError(f"{where}: {key} must be a JSON string, not {raw!r}")


def parse_ledger(text: str) -> list[dict[str, object]]:
    """The rows of a ledger written as JSON-valued YAML: `- key: value` starts a row, `  key:
    value` continues it, and a line starting with # is a comment."""
    rows: list[dict[str, object]] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        match = LINE.fullmatch(line)
        if not match:
            raise ValueError(f"line {number}: not `- key: value` or `  key: value`: {line!r}")
        start, key, raw = match.groups()
        if start == "- ":
            rows.append({})
        elif not rows:
            raise ValueError(f"line {number}: a field before the first row")
        row = rows[-1]
        if key not in FIELDS + OPTIONAL:
            raise ValueError(f"line {number}: unknown field {key!r}")
        if key in row:
            raise ValueError(f"line {number}: {key} given twice in one row")
        row[key] = _value(key, raw, f"line {number}")
    for index, row in enumerate(rows, 1):
        name = row.get("id", f"row {index}")
        for field in FIELDS:
            if field not in row:
                raise ValueError(f"{name}: missing {field}")
    return rows


def _flat(text: str) -> str:
    return " ".join(text.split())


def _in_repo(root: Path, name: str) -> bool:
    """Is the file there and not ignored? git check-ignore exits 0 for ignored, 1 for not, and
    anything else when git itself failed, which is an error here, never a missing file."""
    if not (root / name).is_file():
        return False
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "--", name], cwd=root, capture_output=True, text=True
    )
    if ignored.returncode not in (0, 1):
        raise ValueError(f"git check-ignore failed for {name!r}: {ignored.stderr.strip()}")
    return ignored.returncode == 1


def _holding(root: Path, proof: str, files: list[str]) -> list[str]:
    grep = ["git", "grep", "--untracked", "--exclude-standard", "-I", "-l", "-F", "-e", proof]
    result = subprocess.run(
        [*grep, "--", *files],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if result.returncode not in (0, 1):
        raise ValueError(f"git grep failed for {proof!r}: {result.stderr.strip()}")
    return result.stdout.splitlines()


def _test_problem(root: Path, rid: object, row: dict[str, object]) -> str | None:
    """Why a WIRED row's test field doesn't hold, or None when it does."""
    test, untested = row.get("test"), row.get("untested")
    if test and untested:
        return f"{rid}: give a test or an untested reason, not both"
    if untested:
        return None
    if not test:
        return f'{rid}: name its test (test: "path::name") or say why none can (untested: "...")'
    path, sep, name = str(test).partition("::")
    if not sep or not path or not name:
        return f"{rid}: test {test!r} is not path::name"
    if not _in_repo(root, path):
        return f"{rid}: test file {path} is not in the repo"
    pattern = TEST_DEFINITIONS.get(Path(path).suffix)
    if pattern is None:
        return f"{rid}: no test syntax is known for {Path(path).suffix or path} files"
    text = (root / path).read_text(encoding="utf-8")
    if not re.search(pattern.replace("NAME", re.escape(name)), text, re.MULTILINE):
        return f"{rid}: {path} defines no test named {name!r}"
    return None


def ledger_problems(root: Path, ledger: Path, readme: Path) -> tuple[list[str], list[str]]:
    """What's wrong with the ledger at `ledger`, and one line per row that holds."""
    if not ledger.is_file():
        return [f"{ledger} is missing"], []
    rows = parse_ledger(ledger.read_text(encoding="utf-8"))
    problems: list[str] = []
    lines: list[str] = []
    seen: set[object] = set()
    tested = untested = 0
    for row in rows:
        rid, surface, says = row["id"], str(row["surface"]), str(row["says"])
        if rid in seen:
            problems.append(f"{rid}: id used twice")
            continue
        seen.add(rid)
        if row["status"] not in STATUSES:
            problems.append(f"{rid}: status must be WIRED or BLOCKED, not {row['status']!r}")
            continue
        if not _in_repo(root, surface):
            problems.append(f"{rid}: surface {surface} is not in the repo")
            continue
        text = _flat((root / surface).read_text(encoding="utf-8"))
        if row["status"] == "BLOCKED":
            if not row.get("reason"):
                problems.append(f"{rid}: a BLOCKED row needs a reason")
            elif _flat(says) in text:
                problems.append(f"{rid}: BLOCKED, but {surface} already says {says!r}")
            else:
                lines.append(f"{rid}: BLOCKED ({row['reason']})")
            continue
        if _flat(says) not in text:
            problems.append(f"{rid}: {surface} does not say {says!r}")
            continue
        files = [str(f) for f in row["in"]]  # type: ignore[attr-defined]
        missing = [f for f in files if not _in_repo(root, f)]
        if missing:
            problems.append(f"{rid}: {', '.join(missing)} is not in the repo")
            continue
        proof = str(row["proof"])
        hits = _holding(root, proof, files)
        if not hits:
            problems.append(f"{rid}: {proof!r} is in none of {', '.join(files)}")
            continue
        problem = _test_problem(root, rid, row)
        if problem:
            problems.append(problem)
            continue
        checked = f"tested by {row['test']}" if row.get("test") else f"untested ({row['untested']})"
        lines.append(f"{rid}: WIRED, {proof} in {', '.join(hits)}, {checked}")
        tested += bool(row.get("test"))
        untested += not row.get("test")
    lines.append(f"WIRED rows: {tested} name their test, {untested} say why no test can check them")
    name = readme.resolve().relative_to(root.resolve()).as_posix()
    # A row whose status was already reported still counts here, so one fault is named once.
    proofs = {r["proof"] for r in rows if r["status"] != "BLOCKED" and r["surface"] == name}
    for literal in read_claims(readme):
        if literal not in proofs:
            problems.append(f"{name} CLAIMS literal {literal!r} has no WIRED row with that proof")
    return problems, lines


def check(readme: Path, sources: list[str] | None) -> None:
    code = sources or [f":(glob)**/*.{extension}" for extension in EXTENSIONS]
    exclusions = [f":(exclude,glob)**/{name}" for name in EXCLUDES]
    exclusions.extend(
        [
            ":(exclude,glob)**/test_*.py",
            ":(exclude,glob)**/*_test.py",
            ":(exclude,glob)**/*.test.*",
            ":(exclude,glob)**/*.spec.*",
            ":(exclude,glob)**/*.md",
            ":(exclude,glob)**/*.mdx",
        ]
    )
    missing: list[str] = []
    for claim in read_claims(readme):
        result = subprocess.run(
            [
                "git",
                "grep",
                "--untracked",
                "--exclude-standard",
                "-I",
                "-l",
                "-F",
                "-e",
                claim,
                "--",
                *code,
                *exclusions,
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode == 1:
            missing.append(claim)
        elif result.returncode or not result.stdout.strip():
            raise ValueError(f"git grep failed for {claim!r}: {result.stderr.strip()}")
        else:
            print(f"{claim}: {', '.join(result.stdout.splitlines())}")
    if missing:
        raise ValueError(f"No application code hit for: {', '.join(missing)}")


def selftest() -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        subprocess.run(["git", "init", "-q", directory], check=True)
        (root / "README.md").write_text(
            "<!-- CLAIMS:START -->\n- `db.execute(`\n<!-- CLAIMS:END -->\n"
        )
        (root / "src").mkdir()
        (root / "src" / "app.py").write_text("db.execute('MATCH (n) RETURN n')\n")
        (root / "src" / "test_app.py").write_text("def test_app():\n    db.execute('TEST')\n")
        (root / "claims").mkdir()
        row = (
            '- id: app\n  surface: "README.md"\n  says: "CLAIMS"\n  technology: "x"\n'
            '  proof: "db.execute("\n  in: ["src/app.py"]\n  test: "src/test_app.py::test_app"\n'
            "  status: WIRED\n"
        )
        (root / "claims" / "claims.yml").write_text(row)
        command = [sys.executable, str(Path(__file__).resolve())]
        good = subprocess.run(command, cwd=root, check=True, capture_output=True, text=True)
        if good.stdout.splitlines() != [
            "db.execute(: src/app.py",
            "app: WIRED, db.execute( in src/app.py, tested by src/test_app.py::test_app",
            "WIRED rows: 1 name their test, 0 say why no test can check them",
        ]:
            raise ValueError(f"Unexpected code match: {good.stdout!r}")
        print("PASS application-code hit on an untracked file, and its ledger row")
        (root / "claims" / "claims.yml").write_text(row.replace('"CLAIMS"', '"not on the page"'))
        bad = subprocess.run(command, cwd=root, capture_output=True, text=True)
        if bad.returncode != 1 or "does not say" not in bad.stderr:
            raise ValueError(f"Unexpected ledger result: {bad.returncode} {bad.stderr}")
        print(
            f"PASS rejected a ledger row whose wording isn't on its surface (exit {bad.returncode})"
        )
        (root / "claims" / "claims.yml").write_text(row)
        (root / "src" / "app.py").unlink()
        bad = subprocess.run(command, cwd=root, capture_output=True, text=True)
        if bad.returncode != 1 or "No application code hit" not in bad.stderr:
            raise ValueError(f"Unexpected docs-and-tests result: {bad.returncode} {bad.stderr}")
        print(f"PASS rejected a docs-and-tests-only claim (exit {bad.returncode})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readme", type=Path, default=Path("README.md"))
    parser.add_argument("--source", action="append", help="application Git pathspec, repeatable")
    parser.add_argument("--ledger", type=Path, default=LEDGER, help="the claims ledger")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    try:
        if args.selftest:
            selftest()
        else:
            check(args.readme, args.source)
            problems, lines = ledger_problems(Path.cwd(), args.ledger, args.readme)
            print("\n".join(lines))
            if problems:
                raise ValueError("\n".join(problems))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
