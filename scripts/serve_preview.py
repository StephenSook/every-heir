"""Serve the built page for the Docker preview with the headers vercel.json sets.

python -m http.server sends no Content-Security-Policy or Referrer-Policy, so a preview served
that way would lack the protections the hosted page has. This serves a folder with the
standard library and adds, to each response, every header vercel.json sets for that path.
Like the hosted page, it serves only files inside the folder, never lists a folder, and tells a
cache to check before reusing a file that no rule covers.

    python scripts/serve_preview.py --directory web/dist --bind 0.0.0.0 --port 8080
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import urllib.parse
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

VERCEL = Path(__file__).resolve().parents[1] / "vercel.json"
# Vercel's Cache-Control for a file no rule covers: a cache must check before reusing it.
REVALIDATE = "public, max-age=0, must-revalidate"

Rules = list[tuple[re.Pattern[str], list[tuple[str, str]]]]


def vercel_pattern(source: str) -> re.Pattern[str]:
    """A vercel.json source as a whole-path pattern. Text outside parentheses is literal, so the
    dot in "/sw.js" matches only a dot. A group in parentheses, such as "(.*)", is a regular
    expression."""
    parts = re.split(r"(\([^)]*\))", source)
    return re.compile("".join(p if p.startswith("(") else re.escape(p) for p in parts))


def header_rules(config: Path = VERCEL) -> Rules:
    """vercel.json's header rules as (path pattern, headers), in the file's order."""
    rules = json.loads(config.read_text(encoding="utf-8"))["headers"]
    return [
        (vercel_pattern(rule["source"]), [(h["key"], h["value"]) for h in rule["headers"]])
        for rule in rules
    ]


def clean_path(raw: str) -> str:
    """The request path the way the handler finds its file: the query and fragment dropped,
    percent escapes decoded, and dot and empty segments removed, as translate_path does. A
    header rule matches this, so /sw%2Ejs and //sw.js get the headers /sw.js gets."""
    path = raw.split("?", 1)[0].split("#", 1)[0]
    path = urllib.parse.unquote(path, errors="surrogatepass")
    trailing = path.endswith("/")
    words = [w for w in posixpath.normpath(path).split("/") if w and w not in (".", "..")]
    clean = "/" + "/".join(words)
    return clean + "/" if trailing and clean != "/" else clean


class PreviewHandler(SimpleHTTPRequestHandler):
    rules: ClassVar[Rules] = []

    def send_head(self) -> Any:
        # Serve only what is inside the folder: a symlink that leads out of it isn't found.
        root = Path(self.directory).resolve()
        target = Path(self.translate_path(self.path)).resolve()
        if target != root and root not in target.parents:
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        return super().send_head()

    def list_directory(self, path: Any) -> None:
        # The hosted page never lists a folder's files, so the preview doesn't either.
        self.send_error(HTTPStatus.NOT_FOUND, "File not found")
        return None

    def end_headers(self) -> None:
        # A bad request line is answered before the path is read, so there may be none.
        raw = getattr(self, "path", None)
        cache = False
        if raw is not None:
            path = clean_path(raw)
            for pattern, headers in self.rules:
                if pattern.fullmatch(path):
                    for key, value in headers:
                        self.send_header(key, value)
                        cache = cache or key.lower() == "cache-control"
        if not cache:
            self.send_header("Cache-Control", REVALIDATE)
        super().end_headers()


def preview_server(directory: Path, bind: str, port: int) -> ThreadingHTTPServer:
    handler = type("Handler", (PreviewHandler,), {"rules": header_rules()})
    return ThreadingHTTPServer((bind, port), partial(handler, directory=str(directory)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--directory", type=Path, default=Path("web/dist"))
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    server = preview_server(args.directory, args.bind, args.port)
    print(f"serving {args.directory} on http://{args.bind}:{args.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
