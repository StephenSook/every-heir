"""Share the engine's release checks with the browser without a Python runtime there."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    from everyheir.rules import load_rules

    book = load_rules(ROOT)
    checks = {
        rule.id: {"verified": rule.verified, "person_checked": rule.person_checked}
        for rule in (*book.eras, *book.survivorship)
    }
    readings = {
        f"{era.id}/{quote.id}": quote.reading_text for era in book.eras for quote in era.quotes
    }
    readings.update(
        {f"{rule.id}/{rule.quote.id}": rule.quote.reading_text for rule in book.survivorship}
    )
    output = ROOT / "web/src/engine/rule-checks.json"
    data = (
        json.dumps(
            {"rules_sha256": book.sha256, "checks": checks, "reading_text": readings}, indent=2
        )
        + "\n"
    )
    if args.check:
        if output.read_text(encoding="utf-8") != data:
            parser.exit(1, "Regenerate web rule checks with web/scripts/generate-rule-checks.py.\n")
    else:
        output.write_text(data, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
