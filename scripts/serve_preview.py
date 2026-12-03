"""Serve the built page for the Docker preview with the headers vercel.json sets.

python -m http.server sends no Content-Security-Policy or Referrer-Policy, so a preview served
that way would lack the protections the hosted page has. This serves a folder with the
standard library and adds, to each response, every header vercel.json sets for that path.

    python scripts/serve_preview.py --directory web/dist --bind 0.0.0.0 --port 8080
"""

from __future__ import annotations

import argparse
import json
import re
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

VERCEL = Path(__file__).resolve().parents[1] / "vercel.json"


def header_rules(config: Path = VERCEL) -> list[tuple[re.Pattern[str], list[tuple[str, str]]]]:
    """vercel.json's header rules as (path pattern, headers), in the file's order. Each source
    is a whole-path regular expression, such as "/(.*)" or "/assets/(.*)"."""
    rules = json.loads(config.read_text(encoding="utf-8"))["headers"]
    return [
        (re.compile(rule["source"]), [(h["key"], h["value"]) for h in rule["headers"]])
        for rule in rules
    ]


class PreviewHandler(SimpleHTTPRequestHandler):
    rules: ClassVar[list[tuple[re.Pattern[str], list[tuple[str, str]]]]] = []

    def end_headers(self) -> None:
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        for pattern, headers in self.rules:
            if pattern.fullmatch(path):
                for key, value in headers:
                    self.send_header(key, value)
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
