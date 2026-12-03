"""The Dockerfile's web stage copies every file the page build reads from outside web/.

CI builds the page from a full checkout, so a file the Dockerfile forgets only breaks the
README's `docker compose up --build`. This test reads the web code's relative imports and the
build script's commands, and checks each file they reach is copied to the same path under
/app as it has in the repo, since the page code reaches it by a relative path from /app/web.
"""

from __future__ import annotations

import json
import posixpath
import re
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
TEST_FILE = re.compile(r"(^|/)tests?/|\.(test|spec)\.[a-z]+$")


DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")


def web_stage(text: str = DOCKERFILE) -> list[tuple[list[str], str]]:
    """(sources, destination) for each COPY in the web build stage, sources repo-relative and
    each destination made absolute against the stage's WORKDIR."""
    stage = text.split("FROM ", 2)[1]
    workdir = "/"
    copies = []
    for line in stage.splitlines():
        if line.startswith("WORKDIR "):
            workdir = posixpath.join(workdir, line.split()[1])
        if line.startswith("COPY ") and "--from" not in line:
            *sources, dest = line.split()[1:]
            absolute = posixpath.normpath(posixpath.join(workdir, dest))
            copies.append((sources, absolute + ("/" if dest.endswith("/") else "")))
    return copies


def image_path(path: str, text: str = DOCKERFILE) -> str | None:
    """Where a repo-relative file (or folder, ending in /) lands in the web stage, if anywhere.
    A later COPY of the same file wins, as in Docker."""
    landed = None
    for sources, dest in web_stage(text):
        for source in sources:
            if source.endswith("/") and path.startswith(source):
                landed = posixpath.join(dest, path[len(source) :])
            elif path == source:
                into = dest.endswith("/") or len(sources) > 1
                landed = posixpath.join(dest, posixpath.basename(path)) if into else dest
    return landed


def copied(path: str, text: str = DOCKERFILE) -> bool:
    """Copied to the same place under /app as it sits in the repo, so the web code's relative
    paths reach it."""
    return image_path(path, text) == f"/app/{path}"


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


def test_a_file_copied_to_the_wrong_place_is_caught() -> None:
    """Vite imports ../vercel.json from /app/web, so it must land at /app/vercel.json."""
    assert "COPY vercel.json /app/\n" in DOCKERFILE and copied("vercel.json")
    moved = DOCKERFILE.replace("COPY vercel.json /app/\n", "COPY vercel.json /app/web/\n")
    assert not copied("vercel.json", moved)
    renamed = DOCKERFILE.replace("COPY cypher/ /app/cypher/", "COPY cypher/ /app/queries/")
    assert renamed != DOCKERFILE and not copied("cypher/holdings.cypher", renamed)
