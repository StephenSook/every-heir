"""Fail CI when the repo is public without the hackathon's topics.

CI passes the repo's visibility from the event as REPO_PRIVATE ("true" or "false"), the repo as
GITHUB_REPOSITORY and the job's token as GITHUB_TOKEN. While the repo is private, it says so and
passes. Once the repo is public, it reads the repo's topics from the GitHub API and fails unless
every required topic is there, so going public without them turns CI red.

    REPO_PRIVATE=false GITHUB_REPOSITORY=owner/repo GITHUB_TOKEN=... \
        uv run python -I scripts/publish_guard.py

With no REPO_PRIVATE at all (a run outside that CI step), it passes and says so. An empty
REPO_PRIVATE means CI ran the step without the event's visibility, and it fails.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from collections.abc import Callable, Mapping

REQUIRED = ("relate", "relate-neo4j-hackathon")


def missing_topics(topics: list[str]) -> list[str]:
    return [topic for topic in REQUIRED if topic not in topics]


def fetch_topics(repo: str, token: str) -> list[str]:
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/topics",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "every-heir-publish-guard",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        names = json.load(response)["names"]
    return [str(name) for name in names]


def check(
    env: Mapping[str, str], fetch: Callable[[str, str], list[str]] = fetch_topics
) -> tuple[int, str]:
    """The exit code and the line to print."""
    private = env.get("REPO_PRIVATE")
    if private is None:
        return 0, "PASS: no REPO_PRIVATE given. CI passes it, and checks topics once public."
    if private == "true":
        return 0, "PASS: the repo is private. Its topics are checked once it's public."
    if private != "false":
        return 1, f"FAIL: REPO_PRIVATE is {private!r}, not true or false."
    repo = env.get("GITHUB_REPOSITORY", "")
    if not repo:
        return 1, "FAIL: the repo is public, but GITHUB_REPOSITORY isn't set."
    try:
        topics = fetch(repo, env.get("GITHUB_TOKEN", ""))
    except (OSError, ValueError, KeyError) as error:
        return 1, f"FAIL: the repo is public, and its topics couldn't be read: {error}"
    missing = missing_topics(topics)
    if missing:
        return 1, f"FAIL: the repo is public without the topics {', '.join(missing)}."
    return 0, f"PASS: the repo is public with the topics {', '.join(REQUIRED)}."


def main() -> int:
    code, line = check(os.environ)
    print(line, file=sys.stderr if code else sys.stdout)
    return 1 if code else 0


if __name__ == "__main__":
    sys.exit(main())
