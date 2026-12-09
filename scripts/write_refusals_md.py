"""Write docs/refusals.md from docs/refusals.json: every refusal code, grouped by when it can
happen, with the reason the page and the phones show and what to add or change. With --check,
exit 1 if the committed page is not what a fresh run gives.

    uv run python scripts/write_refusals_md.py [--check]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from everyheir.cli import HOLDINGS_EXITS  # noqa: E402
from everyheir.states.refusals import WORDING as STATE_WORDING  # noqa: E402

SOURCE = ROOT / "docs" / "refusals.json"
OUTPUT = ROOT / "docs" / "refusals.md"
# Each value `when` takes, in the order a family meets them, with its heading.
GROUPS = (
    ("phone_store", "When the app checks its data"),
    ("entry", "While you enter the family"),
    ("settle", "When a death is settled"),
    ("holdings", "When shares are read for a date"),
    ("court_check", "When the shares are checked against a court"),
    ("model_tool", "When a model calls a tool"),
)


def cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def render(data: dict[str, Any]) -> str:
    refusals: list[dict[str, Any]] = data["refusals"]
    known = {name for name, _ in GROUPS}
    for row in refusals:
        unknown = set(row["when"]) - known
        if unknown or not row["when"]:
            raise ValueError(f"{row['code']}: when {row['when']!r}")
    out = [
        "# Refusals",
        "",
        f"The Georgia worksheet has {len(refusals)} refusal codes. The Python worksheet has"
        f" {len(STATE_WORDING)} additional codes for Florida and New York.",
        "",
        "`scripts/write_refusals_md.py` builds this page from `docs/refusals.json` and"
        " `src/everyheir/states/refusals.py`. Not legal advice.",
        "",
        "A death is checked in steps. A missing death date, a problem with its rule era, or a"
        " family deeper than 30 generations is reported first and alone. The reasons about the"
        " heirs show once that is fixed.",
    ]
    for name, heading in GROUPS:
        rows = sorted((r for r in refusals if name in r["when"]), key=lambda r: r["code"])
        if not rows:
            continue
        out += ["", f"## {heading}", "", "| Code | Why | What to do |", "| --- | --- | --- |"]
        out += [f"| `{r['code']}` | {cell(r['reason'])} | {cell(r['fix'])} |" for r in rows]
    out += ["", "## Florida and New York land", ""]
    for code, (reason, fix) in sorted(STATE_WORDING.items()):
        out += [f"- **`{code}`** {reason} {fix}"]
    out += [
        "",
        "## Exit codes of everyheir holdings",
        "",
        "Each verdict has its own exit code, so a script can tell them apart.",
        "",
        "| Exit | Meaning |",
        "| --- | --- |",
    ]
    out += [f"| {code} | {cell(meaning)} |" for code, meaning in HOLDINGS_EXITS]
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    text = render(json.loads(SOURCE.read_text(encoding="utf-8")))
    target = OUTPUT
    if argv[:1] == ["--path"] and len(argv) >= 2:
        target, argv = Path(argv[1]), argv[2:]
    if argv == ["--check"]:
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            print(f"{target.name} is stale: run scripts/write_refusals_md.py", file=sys.stderr)
            return 1
        print(f"{target.name} is current")
        return 0
    if argv:
        print("usage: write_refusals_md.py [--path FILE] [--check]", file=sys.stderr)
        return 2
    target.write_text(text, encoding="utf-8")
    print(f"wrote {target.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
