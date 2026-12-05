"""Share the engine's release checks with the browser without a Python runtime there.

It also writes the one part of sources/manifest.json the browser reads: for each file a rule
quotes, its source id, URL and SHA-256. The whole manifest stays out of the page's bundle.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def quoted_source_files(rules: dict, manifest: dict) -> dict[str, dict[str, str]]:
    """Source id, URL and SHA-256 for each file a rule book quote names, keyed by its path."""
    files = {}
    for source in manifest["sources"]:
        # A PDF source keeps only its text layer in the repo, so a quote's file hashes to the
        # source's text_sha256 rather than the PDF's own sha256.
        entries = source.get("extracts") or [
            {"path": source["path"], "sha256": source.get("text_sha256", source["sha256"])}
        ]
        for entry in entries:
            files[entry["path"]] = {
                "source": source["id"],
                "url": source["url"],
                "sha256": entry["sha256"],
            }
    quotes = [
        quote for rule in (*rules["eras"], *rules["survivorship"]) for quote in rule["quotes"]
    ]
    missing = sorted({quote["file"] for quote in quotes} - files.keys())
    if missing:
        raise SystemExit(f"Quoted files missing from sources/manifest.json: {', '.join(missing)}")
    return {path: files[path] for path in sorted({quote["file"] for quote in quotes})}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    from everyheir.rules import load_rules

    book = load_rules(ROOT)
    # The sentences engine.py writes on each Rule node beside the two flags, so a query the page
    # runs on its rules reads what the engine's store holds.
    checks = {
        rule.id: {
            "verified": rule.verified,
            "person_checked": rule.person_checked,
            "problems": list(rule.problems),
            "person_problems": list(rule.person_problems),
        }
        for rule in (*book.eras, *book.survivorship)
    }
    readings = {
        f"{era.id}/{quote.id}": quote.reading_text for era in book.eras for quote in era.quotes
    }
    readings.update(
        {f"{rule.id}/{rule.quote.id}": rule.quote.reading_text for rule in book.survivorship}
    )
    source_files = quoted_source_files(
        json.loads((ROOT / "rules/georgia.json").read_text(encoding="utf-8")),
        json.loads((ROOT / "sources/manifest.json").read_text(encoding="utf-8")),
    )
    output = ROOT / "web/src/engine/rule-checks.json"
    data = (
        json.dumps(
            {
                "rules_sha256": book.sha256,
                "checks": checks,
                "reading_text": readings,
                "source_files": source_files,
            },
            indent=2,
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
