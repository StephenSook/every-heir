"""The Dockerfile's web stage copies every file the page build reads from outside web/.

CI builds the page from a full checkout, so a file the Dockerfile forgets only breaks the
README's `docker compose up --build`. This test reads the web code's relative imports and the
build script's commands, and checks each file they reach is under a COPY of the web stage.
"""

from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
TEST_FILE = re.compile(r"(^|/)tests?/|\.(test|spec)\.[a-z]+$")


def web_stage() -> list[tuple[list[str], str]]:
    """(sources, destination) for each COPY in the web build stage, sources repo-relative."""
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    stage = text.split("FROM ", 2)[1]
    copies = []
    for line in stage.splitlines():
        if line.startswith("COPY ") and "--from" not in line:
            *sources, dest = line.split()[1:]
            copies.append((sources, dest))
    return copies


def copied(path: str) -> bool:
    for sources, _ in web_stage():
        for source in sources:
            if path == source.rstrip("/") or (source.endswith("/") and path.startswith(source)):
                return True
    return False


def reached_from_web() -> set[str]:
    """Repo-relative files outside web/ that non-test web code imports by a relative path."""
    found: set[str] = set()
    files = [*WEB.joinpath("src").rglob("*.ts*"), *WEB.joinpath("plugins").rglob("*.ts")]
    for file in [*files, WEB / "vite.config.ts"]:
        rel = file.relative_to(ROOT).as_posix()
        if TEST_FILE.search(rel):
            continue
        for spec in re.findall(r"['\"]((?:\.\./)+[\w./-]+)(?:\?\w+)?['\"]", file.read_text()):
            target = PurePosixPath(rel).parent.joinpath(spec)
            parts: list[str] = []
            for part in target.parts:
                if part == "..":
                    parts.pop()
                elif part != ".":
                    parts.append(part)
            path = "/".join(parts)
            # An empty path is the repo root itself, a base URL, not a file to copy.
            if path and not path.startswith("web/") and (ROOT / path).exists():
                found.add(path + ("/" if (ROOT / path).is_dir() else ""))
    # Build-time code also reads repo-root paths against a base URL, like new URL(path, repo).
    for file in [*WEB.joinpath("plugins").rglob("*.ts"), WEB / "vite.config.ts"]:
        for path in re.findall(
            r"['\"]((?:data|docs|rules|sources|cypher|families|vectors)/[\w./-]+)['\"]",
            file.read_text(),
        ):
            if (ROOT / path).is_file():
                found.add(path)
    return found


def test_the_walk_finds_the_files_outside_web() -> None:
    reached = reached_from_web()
    assert {
        "data/MANIFEST.sha256",
        "data/every-heir.rl",
        "rules/georgia.json",
        "cypher/",
    } <= reached


def test_every_file_the_page_imports_from_outside_web_is_copied() -> None:
    missing = sorted(path for path in reached_from_web() if not copied(path))
    assert not missing


def test_every_script_the_build_runs_is_copied() -> None:
    build = json.loads((WEB / "package.json").read_text(encoding="utf-8"))["scripts"]["build"]
    scripts = [f"web/{s}" for s in re.findall(r"\bnode (\S+)", build)]
    assert scripts
    for script in scripts:
        assert copied(script), script


def test_a_forgotten_copy_is_caught() -> None:
    assert copied("data/export/reed-v-norman.json")
    assert not copied("data/rules-only.rl")
