"""Write docs/refusals.json: every refusal code the engine can raise, with one plain reason and
one fix each, for the page and both phones. With --check, exit 1 if the committed file is not
what a fresh build gives.

    uv run python scripts/write_refusals.py [--check]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from everyheir import refusals  # noqa: E402


def main() -> int:
    path = ROOT / refusals.OUTPUT
    text = refusals.render(ROOT)
    if sys.argv[1:] == ["--check"]:
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            print(f"{refusals.OUTPUT} is stale: run scripts/write_refusals.py", file=sys.stderr)
            return 1
        print(f"{refusals.OUTPUT} is current")
        return 0
    if sys.argv[1:]:
        print("usage: write_refusals.py [--check]", file=sys.stderr)
        return 2
    path.write_text(text, encoding="utf-8")
    print(f"wrote {refusals.OUTPUT} ({len(refusals.table())} codes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
