"""Record a new rules hash and its reason in rules/current.json.

The held-out seal keeps the hash in rules/frozen.json.

    uv run python scripts/freeze_rules.py "why the rules changed"
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules" / "georgia.json"
FROZEN = ROOT / "rules" / "frozen.json"
CURRENT = ROOT / "rules" / "current.json"


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print('usage: freeze_rules.py "reason"', file=sys.stderr)
        return 2
    digest = hashlib.sha256(RULES.read_bytes()).hexdigest()
    previous = CURRENT if CURRENT.exists() else FROZEN
    frozen = json.loads(previous.read_text(encoding="utf-8"))
    if frozen["sha256"] == digest:
        print("Rules match the last freeze.")
        return 0
    history = frozen.get("history", [])
    history.append(
        {"sha256": frozen["sha256"], "frozen_on": frozen["frozen_on"], "reason": frozen["reason"]}
    )
    record = {
        "file": "rules/georgia.json",
        "sha256": digest,
        "frozen_on": date.today().isoformat(),
        "reason": sys.argv[1].strip(),
        "note": "This hash identifies the current rules. The held-out seal uses rules/frozen.json.",
        "history": history,
    }
    CURRENT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"froze {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
