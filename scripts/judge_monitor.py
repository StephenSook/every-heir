"""The check a judge would make by hand, run daily through judging by
.github/workflows/judge-monitor.yml.

The live page must open with its title, and every link in the README and examples to this project's
own surfaces (the page, the repo, its raw files, the app listing) must answer without a temporary
redirect, a 401 or a 403: those are what a login wall or a private repo look like. A permanent
redirect is followed.
Links to other sites are reported but never fail the run, since some refuse CI runners.

It prints one PASS, FAIL or NOTE line each, then "judge monitor: PASS (0 failed)" or the number
that failed, and exits 1 if any failed. After 2026-12-18 it checks nothing and exits 0.

    python3 -I scripts/judge_monitor.py            # the README's live demo
    PAGE_URL=https://example.invalid/ python3 -I scripts/judge_monitor.py   # must fail
"""

from __future__ import annotations

import os
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
RETIRE_AFTER = date(2026, 12, 18)
LINK = re.compile(r"https?://[^\s)<>\"`\]]+")
LIVE = re.compile(r"^Live demo \(no install\): (\S+)$", re.MULTILINE)
TITLE = re.compile(r"<title>[^<]*Every Heir", re.IGNORECASE)
PERMANENT = {301, 308}
HOPS = 5

# status, Location header, body
Fetch = Callable[[str], tuple[int, str, str]]


def judge_docs(root: Path) -> str:
    return "\n".join(
        (root / path).read_text(encoding="utf-8")
        for path in ("README.md", "docs/try-it.md", "docs/relate-notes.md")
    )


def readme_links(readme: str) -> list[str]:
    """Every http(s) link in the given text, once each, without local addresses."""
    links = (match.rstrip(".,;:") for match in LINK.findall(readme))
    return [
        link
        for link in dict.fromkeys(links)
        if urlsplit(link).hostname not in ("127.0.0.1", "localhost")
    ]


def is_own(link: str) -> bool:
    parts = urlsplit(link)
    host, path = parts.hostname or "", parts.path
    return (
        host == "every-heir.vercel.app"
        or (host == "github.com" and path.startswith("/StephenSook/every-heir"))
        or (host == "raw.githubusercontent.com" and path.startswith("/StephenSook/every-heir/"))
        or (host == "apps.apple.com" and path.endswith("/id6841860270"))
    )


def _follow(url: str, fetch: Fetch) -> tuple[str | None, str]:
    """The problem with a URL, or None, and the body it ended on."""
    for _ in range(HOPS):
        status, location, body = fetch(url)
        if status == 0:
            return f"could not connect ({body})", ""
        if status in PERMANENT and location:
            url = urljoin(url, location)
            continue
        if 200 <= status < 300:
            return None, body
        if 300 <= status < 400:
            return f"{status} to {location}", ""
        return str(status), ""
    return "too many redirects", ""


def link_problem(url: str, fetch: Fetch) -> str | None:
    return _follow(url, fetch)[0]


def page_problem(url: str, fetch: Fetch) -> str | None:
    problem, body = _follow(url, fetch)
    if problem is None and not TITLE.search(body):
        return "the page has no Every Heir title"
    return problem


def run(page: str, fetch: Fetch, *, today: date, readme: str) -> int:
    if today > RETIRE_AFTER:
        print(f"judge monitor: retired after {RETIRE_AFTER.isoformat()}, nothing checked")
        return 0
    failed = 0
    problem = page_problem(page, fetch)
    print(f"FAIL page {page}: {problem}" if problem else f"PASS page {page}")
    failed += problem is not None
    for link in readme_links(readme):
        problem = link_problem(link, fetch)
        if problem is None:
            print(f"PASS link {link}")
        elif is_own(link):
            print(f"FAIL link {link}: {problem}")
            failed += 1
        else:
            print(f"NOTE link {link}: {problem} (another site, not failed)")
    print(f"judge monitor: {'FAIL' if failed else 'PASS'} ({failed} failed)")
    return 1 if failed else 0


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def _fetch(url: str) -> tuple[int, str, str]:
    opener = urllib.request.build_opener(_NoRedirect)
    request = urllib.request.Request(url, headers={"User-Agent": "every-heir-judge-monitor"})
    try:
        with opener.open(request, timeout=30) as response:
            body = response.read(200_000).decode("utf-8", "replace")
            return response.status, response.headers.get("Location", ""), body
    except urllib.error.HTTPError as error:
        return error.code, (error.headers.get("Location", "") if error.headers else ""), ""
    except (urllib.error.URLError, OSError) as error:
        return 0, "", type(error).__name__


def main() -> int:
    readme = judge_docs(ROOT)
    live = LIVE.search(readme)
    page = os.environ.get("PAGE_URL") or (live[1] if live else "")
    if not page:
        print("judge monitor: no page URL (README has no 'Live demo (no install):' line)")
        return 1
    return run(page, _fetch, today=datetime.now(UTC).date(), readme=readme)


if __name__ == "__main__":
    sys.exit(main())
