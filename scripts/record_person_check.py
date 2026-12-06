"""Record that a person checked some of a rule era's quotes, bound to the quotes' current text
and to the era's executable values (rule_digest), so a later edit to either voids the check.
A survivorship rule (rules/georgia.json "survivorship") is checked the same way, by its id.

The words field holds the checker's own words, verbatim. A delegated check also holds, verbatim,
the words of the person who delegated it. Nothing here is inferred.

    uv run python scripts/record_person_check.py --era ga-ocga-53-2-1 --by "Name" \\
        --words "their exact words" --method "how they checked" --date 2026-12-02 \\
        --quotes id1,id2
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from everyheir.quotes import manifest_files
from everyheir.rules import quotes_digest, rule_digest

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules" / "georgia.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--era", required=True)
    parser.add_argument("--by", required=True)
    parser.add_argument("--words", help="the checker's own words, verbatim")
    parser.add_argument("--delegation-words", help="the delegating person's words, verbatim")
    parser.add_argument("--method", required=True)
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--quotes", required=True, help="comma-separated quote ids")
    args = parser.parse_args()
    if not (args.words or args.delegation_words):
        parser.error("give --words or --delegation-words")
    data = json.loads(RULES.read_text(encoding="utf-8"))
    rules = [*data["eras"], *data.get("survivorship", [])]
    era = next((e for e in rules if e["id"] == args.era), None)
    if era is None:
        parser.error(f"no era or survivorship rule {args.era}")
    ids = [q.strip() for q in args.quotes.split(",") if q.strip()]
    if not ids:
        parser.error("give at least one quote id")
    if len(set(ids)) != len(ids):
        parser.error("give each quote id once: the check counts each quote once")
    held = {q["id"] for q in era["quotes"]}
    for quote_id in ids:
        if quote_id not in held:
            parser.error(f"no quote {quote_id} in {args.era}")
    check: dict[str, object] = {"checked_by": args.by}
    if args.words:
        check["words"] = args.words
    if args.delegation_words:
        check["delegation_words"] = args.delegation_words
    check.update(
        {
            "checked_at": args.date.isoformat(),
            "method": args.method,
            "quotes": ids,
            "quotes_sha256": quotes_digest(era["quotes"], ids),
            "rule_sha256": rule_digest(era, manifest_files(ROOT)),
        }
    )
    era.setdefault("person_checks", []).append(check)
    RULES.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"recorded a check by {args.by} on {len(ids)} quotes of {args.era}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
