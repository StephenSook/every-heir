#!/usr/bin/env python3
"""Match each literal in the README CLAIMS block to an application source file."""

import argparse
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


def read_claims(readme: Path) -> list[str]:
    text = readme.read_text()
    start = "<!-- CLAIMS:START -->"
    end = "<!-- CLAIMS:END -->"
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) >= text.index(end):
        raise ValueError("README needs exactly one ordered CLAIMS block")
    claims: list[str] = []
    for line in text.split(start)[1].split(end)[0].strip().splitlines():
        match = re.fullmatch(r"- `([^`]+)`", line)
        if not match or not match[1].strip() or "REPLACE_ME" in match[1]:
            raise ValueError(f"Expected one exact code literal per claim: {line!r}")
        claims.append(match[1])
    if not claims or len(claims) != len(set(claims)):
        raise ValueError("CLAIMS needs at least one literal and no duplicates")
    return claims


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
        (root / "src" / "test_app.py").write_text("db.execute('TEST')\n")
        command = [sys.executable, str(Path(__file__).resolve())]
        good = subprocess.run(command, cwd=root, check=True, capture_output=True, text=True)
        if good.stdout.strip() != "db.execute(: src/app.py":
            raise ValueError(f"Unexpected code match: {good.stdout!r}")
        print("PASS application-code hit on an untracked file")
        (root / "src" / "app.py").unlink()
        bad = subprocess.run(command, cwd=root, capture_output=True, text=True)
        if bad.returncode != 1 or "No application code hit" not in bad.stderr:
            raise ValueError(f"Unexpected docs-and-tests result: {bad.returncode} {bad.stderr}")
        print(f"PASS rejected a docs-and-tests-only claim (exit {bad.returncode})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readme", type=Path, default=Path("README.md"))
    parser.add_argument("--source", action="append", help="application Git pathspec, repeatable")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    try:
        if args.selftest:
            selftest()
        else:
            check(args.readme, args.source)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
