"""The issues I filed on Relate, as GitHub lists them, and the docs that count them.

docs/relate-issues.json holds what this command printed when it was last read:

    gh issue list -R relatedb/relate --author StephenSook --state all --limit 200 \\
        --json number,title,state,stateReason

With no argument, or with --check, it reads only committed files and fails when the docs drift
from that list: docs/relate-notes.md must have one table row per issue, each "Open" exactly when
GitHub says open and "Merged upstream" exactly when GitHub closed it as completed, and the count
words in the notes and the README must match. Nothing here is typed by hand twice.

    uv run python scripts/relate_issues.py            # check the docs against the saved list
    uv run python scripts/relate_issues.py --live     # also read GitHub and compare the saved list
    uv run python scripts/relate_issues.py --write    # read GitHub and save the list
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "docs" / "relate-issues.json"
NOTES = ROOT / "docs" / "relate-notes.md"
README = ROOT / "README.md"
REPO = "relatedb/relate"
AUTHOR = "StephenSook"
COMMAND = [
    "gh", "issue", "list", "-R", REPO, "--author", AUTHOR, "--state", "all",
    "--limit", "200", "--json", "number,title,state,stateReason",
]  # fmt: skip
WORDS = {
    1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
    9: "nine", 10: "ten", 11: "eleven", 12: "twelve",
}  # fmt: skip
ROW = re.compile(
    r"^\| \[#(?P<n>\d+)\]\(https://github\.com/relatedb/relate/issues/(?P=n)\) \| .+ \|"
    r" (?P<status>.+) \|$"
)


def word(n: int) -> str:
    if n not in WORDS:
        raise ValueError(f"no word for {n}")
    return WORDS[n]


def read_github() -> list[dict[str, Any]]:
    """The issues as `gh issue list` prints them, sorted by number."""
    out = subprocess.run(COMMAND, check=True, capture_output=True, text=True)
    raw = json.loads(out.stdout)
    if not isinstance(raw, list):
        raise ValueError("gh issue list didn't print a list")
    issues = [
        {
            "number": int(i["number"]),
            "title": str(i["title"]),
            "state": str(i["state"]),
            "state_reason": str(i.get("stateReason") or ""),
        }
        for i in raw
    ]
    return sorted(issues, key=lambda i: i["number"])


def load(path: Path = SNAPSHOT) -> dict[str, Any]:
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("command") != " ".join(COMMAND) or not doc.get("issues"):
        raise ValueError(f"{path.name} wasn't written by this script's command")
    return doc


def merged(issue: dict[str, Any]) -> bool:
    return bool(issue["state"] == "CLOSED" and issue["state_reason"] == "COMPLETED")


def problems(snapshot: dict[str, Any], notes: str, readme: str) -> list[str]:
    """Where the docs and the saved list disagree. Empty means they match."""
    issues = {i["number"]: i for i in snapshot["issues"]}
    found: list[str] = []
    for i in issues.values():
        if i["state"] not in ("OPEN", "CLOSED") or (i["state"] == "CLOSED" and not merged(i)):
            found.append(f"#{i['number']} is {i['state']}/{i['state_reason']}, not open or merged")
    section = notes.split("## Issues I filed on Relate\n", 1)
    if len(section) != 2:
        return [*found, "docs/relate-notes.md has no Issues I filed on Relate section"]
    body = section[1].split("\n## ", 1)[0]
    rows = {}
    for line in body.splitlines():
        row = ROW.match(line)
        if row:
            rows[int(row.group("n"))] = row.group("status")
    if sorted(rows) != sorted(issues):
        found.append(f"the notes list {sorted(rows)}, GitHub lists {sorted(issues)}")
    for n, status in rows.items():
        if n not in issues:
            continue
        if merged(issues[n]) != status.startswith("Merged upstream in "):
            found.append(f"#{n} says {status!r}, GitHub says {issues[n]['state']}")
        if not merged(issues[n]) and status != "Open":
            found.append(f"#{n} is open on GitHub, so its status must be Open, not {status!r}")
    total, done = len(issues), sum(merged(i) for i in issues.values())
    flat = " ".join(body.split())
    if done == total:
        said = f"All {word(total)} are merged upstream."
    else:
        said = f"{word(done).capitalize()} of the {word(total)} are merged upstream."
    if said not in flat:
        found.append(f"the notes must say {said!r}")
    if f"the {word(total)} issues I filed on Relate" not in " ".join(readme.split()):
        found.append(f"the README must say 'the {word(total)} issues I filed on Relate'")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="check the docs (the default)")
    mode.add_argument("--live", action="store_true", help="also compare the saved list to GitHub")
    mode.add_argument("--write", action="store_true", help="read GitHub and save the list")
    args = parser.parse_args(argv)
    if args.write:
        issues = read_github()
        doc = {
            "command": " ".join(COMMAND),
            "read_on": datetime.now(UTC).date().isoformat(),
            "issues": issues,
        }
        SNAPSHOT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {SNAPSHOT.name}: {len(issues)} issues")
        return 0
    snapshot = load()
    found = problems(
        snapshot, NOTES.read_text(encoding="utf-8"), README.read_text(encoding="utf-8")
    )
    if args.live:
        live = read_github()
        saved = [(i["number"], i["state"], i["state_reason"]) for i in snapshot["issues"]]
        now = [(i["number"], i["state"], i["state_reason"]) for i in live]
        if saved != now:
            found.append(f"GitHub now lists {now}, the saved list has {saved}")
    for line in found:
        print(f"relate issues: {line}", file=sys.stderr)
    if found:
        return 1
    n = len(snapshot["issues"])
    print(f"relate issues: the docs match the {n} issues read on {snapshot['read_on']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
