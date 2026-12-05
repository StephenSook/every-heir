"""Run the served check against Python's static HTTP server."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verify_served.py"
PAGE = (
    '<!doctype html><html><head><base href="/assets/">'
    '<script type="module" src="app.js?v=1#script"></script>'
    '<link rel="preload" as="script" href="app.js?v=1#preload">'
    '<link rel="modulepreload" href="chunk.js">'
    '<link rel="stylesheet" href="theme.css">'
    '<script src="http://127.0.0.1:1/offsite.js"></script>'
    "</head><body>PAGE_MARKER<!--" + "padding " * 70 + "--></body></html>"
)


@pytest.fixture
def static_site(tmp_path: Path) -> Iterator[tuple[Path, str]]:
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "app.js").write_text('console.log("APP_MARKER")', encoding="utf-8")
    (assets / "chunk.js").write_text('console.log("CHUNK_MARKER")', encoding="utf-8")
    (assets / "theme.css").write_text(".CSS_MARKER {}", encoding="utf-8")
    (tmp_path / "index.html").write_text(PAGE, encoding="utf-8")
    handler = partial(SimpleHTTPRequestHandler, directory=tmp_path)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield tmp_path, f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()


def check(url: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), url, *args],
        capture_output=True,
        text=True,
        timeout=15,
    )


def test_literal_failures_and_matches(static_site: tuple[Path, str]) -> None:
    _, url = static_site
    missing = check(url, "--want", "NO_SUCH_MARKER", "--not", "OLD")
    assert missing.returncode == 1
    assert "missing --want 'NO_SUCH_MARKER'" in missing.stderr

    forbidden = check(url, "--want", "APP_MARKER", "--not", "OLD", "--not", "CSS_MARKER")
    assert forbidden.returncode == 1
    assert f"found --not 'CSS_MARKER': {url}assets/theme.css" in forbidden.stderr

    control = check(
        url,
        "--want",
        "PAGE_MARKER",
        "--want",
        "APP_MARKER",
        "--want",
        "CHUNK_MARKER",
        "--want",
        "CSS_MARKER",
        "--not",
        "OLD",
    )
    assert control.returncode == 0, control.stderr
    assert "Fetched 3 JS/CSS assets (2 nonempty JS)" in control.stdout
    for marker, path in zip(
        ("PAGE", "APP", "CHUNK", "CSS"),
        ("", "assets/app.js?v=1", "assets/chunk.js", "assets/theme.css"),
        strict=True,
    ):
        assert f"PASS want '{marker}_MARKER': {url}{path}" in control.stdout


@pytest.mark.parametrize(
    ("replacement", "problem"),
    [
        ("", "HTML under 500 bytes (0 bytes)"),
        ("<html>PAGE_MARKER<!--" + "padding " * 70 + "--></html>", "no nonempty same-origin"),
        (PAGE.replace("theme.css", "missing.css"), "HTTP Error 404"),
        (PAGE.replace("app.js?v=1", ".."), "HTML in place of a JS or CSS asset"),
    ],
    ids=["empty-page", "no-js", "missing-asset", "html-instead-of-js"],
)
def test_http_guards_then_pass(
    static_site: tuple[Path, str], replacement: str, problem: str
) -> None:
    root, url = static_site
    index = root / "index.html"
    index.write_text(replacement, encoding="utf-8")
    failed = check(url, "--want", "PAGE_MARKER", "--not", "OLD")
    assert failed.returncode == 1
    assert problem in failed.stderr

    index.write_text(PAGE, encoding="utf-8")
    passed = check(url, "--want", "PAGE_MARKER", "--not", "OLD")
    assert passed.returncode == 0, passed.stderr
