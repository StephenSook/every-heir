"""The Docker preview server serves only the built folder, the way the hosted page does.

It must not follow a symlink out of the folder, list a directory, match a header rule on a
different spelling of a path than the file it serves, leave a file without a cache rule, or
drop an early error's response.
"""

from __future__ import annotations

import importlib.util
import json
import socket
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REVALIDATE = "public, max-age=0, must-revalidate"


def load() -> Any:
    spec = importlib.util.spec_from_file_location(
        "serve_preview", ROOT / "scripts" / "serve_preview.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def serving(folder: Path) -> Iterator[int]:
    server = load().preview_server(folder, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def get(port: int, path: str) -> tuple[int, dict[str, list[str]], bytes]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}") as reply:
            status, headers, body = reply.status, reply.headers, reply.read()
    except urllib.error.HTTPError as error:
        status, headers, body = error.code, error.headers, error.read()
    found: dict[str, list[str]] = {}
    for key, value in headers.items():
        found.setdefault(key.lower(), []).append(value)
    return status, found, body


def site(tmp_path: Path) -> Path:
    folder = tmp_path / "site"
    (folder / "assets").mkdir(parents=True)
    for name in ("index.html", "sw.js", "swXjs", "assets/app.js", "data.json"):
        (folder / name).write_text("x", encoding="utf-8")
    return folder


def test_a_symlink_out_of_the_folder_is_not_served(tmp_path: Path) -> None:
    folder = site(tmp_path)
    secret = tmp_path / "family.json"
    secret.write_text('{"name": "a relative"}', encoding="utf-8")
    (folder / "handout.json").symlink_to(secret)
    with serving(folder) as port:
        status, _, body = get(port, "/handout.json")
    assert status == 404
    assert b"a relative" not in body


def test_a_directory_is_never_listed(tmp_path: Path) -> None:
    folder = site(tmp_path)
    with serving(folder) as port:
        status, _, body = get(port, "/assets/")
    assert status == 404
    assert b"Directory listing" not in body and b"app.js" not in body


def test_header_rules_match_the_file_served_whatever_the_spelling(tmp_path: Path) -> None:
    folder = site(tmp_path)
    with serving(folder) as port:
        for path in ("/sw.js", "/sw%2Ejs", "//sw.js"):
            status, headers, _ = get(port, path)
            assert status == 200, path
            assert headers.get("cache-control") == ["no-cache"], path
            assert headers.get("service-worker-allowed") == ["/"], path
        _, other, _ = get(port, "/swXjs")
    assert "service-worker-allowed" not in other
    assert other.get("cache-control") == [REVALIDATE]


def test_a_file_with_no_cache_rule_gets_vercels_default(tmp_path: Path) -> None:
    folder = site(tmp_path)
    with serving(folder) as port:
        for path in ("/index.html", "/data.json"):
            _, headers, _ = get(port, path)
            assert headers.get("cache-control") == [REVALIDATE], path
        _, assets, _ = get(port, "/assets/app.js")
    assert assets.get("cache-control") == ["public, max-age=31536000, immutable"]
    rules = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))["headers"]
    csp = next(h["value"] for h in rules[0]["headers"] if h["key"] == "Content-Security-Policy")
    assert assets.get("content-security-policy") == [csp]


def test_an_early_error_still_gets_its_response(tmp_path: Path) -> None:
    folder = site(tmp_path)
    with serving(folder) as port, socket.create_connection(("127.0.0.1", port)) as conn:
        conn.sendall(b"GET /a b HTTP/1.1\r\nHost: x\r\n\r\n")
        conn.settimeout(5)
        reply = conn.recv(4096)
    assert reply.startswith(b"HTTP/1.") and b" 400 " in reply.split(b"\r\n", 1)[0]


def test_a_symlinked_index_out_of_the_folder_is_not_served(tmp_path: Path) -> None:
    folder = site(tmp_path)
    secret = tmp_path / "family.html"
    secret.write_text("a relative", encoding="utf-8")
    (folder / "index.html").unlink()
    (folder / "index.html").symlink_to(secret)
    with serving(folder) as port:
        status, _, body = get(port, "/")
    assert status == 404
    assert b"a relative" not in body


def test_odd_bytes_in_a_path_still_get_a_full_404_with_the_security_headers(tmp_path: Path) -> None:
    folder = site(tmp_path)
    with serving(folder) as port:
        for path in ("/caf%E9.html", "/assets/missing%0Afile.js", "/note%00.txt"):
            status, headers, _ = get(port, path)
            assert status == 404, path
            assert "content-security-policy" in headers, path
            assert headers.get("referrer-policy") == ["no-referrer"], path


def test_vercel_patterns_translate_or_fail_loudly() -> None:
    """The preview reads the forms vercel.json uses: literal text and a regular expression in
    balanced parentheses. Any other path-to-regexp form is refused at load with a clear
    message, never half-translated."""
    preview = load()
    feedback = preview.vercel_pattern("/feedback/((?!general).*)")
    assert feedback.fullmatch("/feedback/x") and not feedback.fullmatch("/feedback/general")
    assert not preview.vercel_pattern("/sw.js").fullmatch("/swXjs")
    assert preview.vercel_pattern("/(.*)").fullmatch("/a\nb")
    for bad in ("/:path*", "/posts/:id(\\d+)", "/english\\(default\\)/x", "/a{b}", "/(unclosed"):
        try:
            preview.vercel_pattern(bad)
        except ValueError as error:
            assert "this preview" in str(error), bad
            continue
        raise AssertionError(f"{bad} should be refused")
    # Every rule vercel.json has today loads.
    assert len(preview.header_rules()) >= 3


def test_a_folder_path_without_its_slash_is_served_without_a_redirect(tmp_path: Path) -> None:
    """Vercel serves a folder's index under either spelling. A 301 to the slashed spelling
    would send a client on to a 404 where the folder has no index."""
    import http.client

    folder = site(tmp_path)
    (folder / "brand").mkdir()
    (folder / "brand" / "index.html").write_text("brand page", encoding="utf-8")
    with serving(folder) as port:
        for path, want in (("/brand?rev=1", 200), ("/assets", 404)):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", path)
            reply = conn.getresponse()
            assert reply.status == want, (path, reply.status, reply.getheader("Location"))
            if want == 200:
                assert reply.read() == b"brand page"
            conn.close()


def test_a_full_url_request_finds_the_same_file_and_headers(tmp_path: Path) -> None:
    folder = site(tmp_path)
    with serving(folder) as port, socket.create_connection(("127.0.0.1", port)) as conn:
        conn.sendall(
            b"GET http://preview.test/sw.js?build=1 HTTP/1.1\r\n"
            b"Host: preview.test\r\nConnection: close\r\n\r\n"
        )
        conn.settimeout(5)
        reply = b""
        while chunk := conn.recv(4096):
            reply += chunk
    head = reply.split(b"\r\n\r\n", 1)[0].lower()
    assert b" 200 " in head.split(b"\r\n", 1)[0]
    assert b"service-worker-allowed: /" in head and b"cache-control: no-cache" in head
