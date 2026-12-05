"""Check literal strings in a served page and its same-origin JS and CSS."""

from __future__ import annotations

import argparse
import re
import sys
from html.parser import HTMLParser
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urldefrag, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, OpenerDirector, build_opener


class AssetLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.base: str | None = None
        self.assets: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        href = attributes.get("href")
        src = attributes.get("src")
        if tag == "base" and self.base is None and href is not None:
            self.base = href
        elif tag == "script" and src:
            self.assets.append((src, "script"))
        elif tag == "link" and href:
            rel = (attributes.get("rel") or "").lower().split()
            kind = (attributes.get("as") or "").lower()
            if "stylesheet" in rel or ("preload" in rel and kind == "style"):
                self.assets.append((href, "style"))
            if "modulepreload" in rel or ("preload" in rel and kind == "script"):
                self.assets.append((href, "script"))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def origin(url: str) -> tuple[str, str, int] | None:
    parts = urlsplit(url)
    defaults = {"http": 80, "https": 443}
    if parts.scheme not in defaults or parts.hostname is None:
        return None
    port = parts.port if parts.port is not None else defaults[parts.scheme]
    return parts.scheme, parts.hostname, port


def fetch(opener: OpenerDirector, url: str, *, page: bool = False) -> str:
    with opener.open(url, timeout=15) as response:
        if response.status != 200:
            raise ValueError(f"{url} returned HTTP {response.status}.")
        body: bytes = response.read()
        content_type = response.headers.get_content_type()
        charset = response.headers.get_content_charset() or "utf-8"
    if page and len(body) < 500:
        raise ValueError(f"{url} returned HTML under 500 bytes ({len(body)} bytes).")
    html_prefix = re.match(rb"\s*(?:<!doctype\s+html|<html\b)", body, re.IGNORECASE)
    if not page and (content_type in {"text/html", "application/xhtml+xml"} or html_prefix):
        raise ValueError(f"{url} returned HTML in place of a JS or CSS asset.")
    return body.decode(charset, errors="replace")


def verify(url: str, wanted: list[str], forbidden: list[str]) -> bool:
    url, _ = urldefrag(url)
    page_origin = origin(url)
    if page_origin is None:
        raise ValueError("Expected an absolute HTTP or HTTPS page URL.")
    opener = build_opener(NoRedirect())
    html = fetch(opener, url, page=True)
    parser = AssetLinks()
    parser.feed(html)
    parser.close()
    base = urljoin(url, parser.base or "")
    assets: dict[str, set[str]] = {}
    for reference, kind in parser.assets:
        asset, _ = urldefrag(urljoin(base, reference))
        if origin(asset) == page_origin:
            assets.setdefault(asset, set()).add(kind)

    served = {url: html}
    scripts = 0
    for asset, kinds in assets.items():
        body = served[asset] = fetch(opener, asset)
        scripts += "script" in kinds and bool(body.strip())
    if scripts < 1:
        raise ValueError(f"{url} served no nonempty same-origin JavaScript assets.")
    print(f"Fetched {len(assets)} JS/CSS assets ({scripts} nonempty JS) from {url}")

    passed = True
    for marker in wanted:
        matches = [asset for asset, body in served.items() if marker in body]
        for asset in matches:
            print(f"PASS want {marker!r}: {asset}")
        if not matches:
            print(f"FAIL missing --want {marker!r}", file=sys.stderr)
            passed = False
    for marker in forbidden:
        for asset, body in served.items():
            if marker in body:
                print(f"FAIL found --not {marker!r}: {asset}", file=sys.stderr)
                passed = False
    return passed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="page URL to fetch")
    parser.add_argument("--want", action="append", required=True, help="required literal string")
    parser.add_argument(
        "--not", dest="forbidden", action="append", required=True, help="forbidden literal string"
    )
    args = parser.parse_args(argv)
    if not all(args.want) or not all(args.forbidden):
        parser.error("--want and --not strings must be nonempty")
    try:
        return 0 if verify(args.url, args.want, args.forbidden) else 1
    except HTTPError as error:
        print(f"verify_served: {error.url}: {error}", file=sys.stderr)
        return 1
    except (OSError, HTTPException, ValueError, LookupError) as error:
        print(f"verify_served: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
