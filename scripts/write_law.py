"""Write docs/law.md from rules/georgia.json. With --check, write nothing and exit 1 if the
committed page is not what a fresh build gives.

    uv run python scripts/write_law.py [--check] [--path FILE]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from everyheir import law  # noqa: E402
from everyheir.rules import load_rules  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="write_law.py")
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    parser.add_argument("--path", type=Path, default=ROOT / law.OUTPUT, help="the page")
    args = parser.parse_args(argv)
    text = law.render(load_rules())
    if args.check:
        if not args.path.is_file() or args.path.read_text(encoding="utf-8") != text:
            print(f"{args.path.name} is stale: run scripts/write_law.py", file=sys.stderr)
            return 1
        print(f"{args.path.name} is current")
        return 0
    args.path.write_text(text, encoding="utf-8")
    print(f"wrote {law.OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
