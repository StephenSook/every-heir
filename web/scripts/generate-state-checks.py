"""Export the Python release verdicts and the rule data used by the state worksheet."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT / "src"))
    from everyheir.states.rules import load_rules

    # The statute lines a state share can cite (StateGraph._plan). The page shows only these, so
    # the browser receives only these. A share that cites another line is refused as unverified.
    # The first three are engine.py's SPOUSE_ALONE, SPOUSE_WITH_DESCENDANTS and DESCENDANTS. This
    # script runs without Relate installed, so it cannot import the engine.
    share_quotes = {
        "spouse-alone",
        "spouse-and-descendants",
        "children-first-degree",
        "spouse-nonshared-decedent",
        "spouse-nonshared-spouse",
        "spouse-multiple-lines",
        "descendants-multiple-lines",
        "descendants-with-spouse",
    }
    book = load_rules(ROOT)
    files = [
        *(ROOT / "rules").glob("*.json"),
        *(ROOT / "docs/states/sources").rglob("*"),
        ROOT / "src/everyheir/rules.py",
        ROOT / "src/everyheir/quotes.py",
        ROOT / "src/everyheir/states/rules.py",
    ]
    data = {
        "inputs": {
            path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(files)
            if path.is_file()
        },
        "states": {
            state: [
                {
                    "id": era.id,
                    "title": era.title,
                    "start": era.start.isoformat(),
                    "end_before": era.end.isoformat() if era.end else None,
                    "verified": era.verified,
                    "person_checked": era.person_checked,
                    "problems": list(era.problems),
                    "person_problems": list(era.person_problems),
                    "gap_code": era.gap_code,
                    "gap_reason": era.gap_reason or "",
                    "spouse_mode": era.spouse.mode,
                    "descendants": era.descendants,
                    "quotes": [
                        {
                            "id": q.id,
                            "key": f"{era.id}/{q.id}",
                            "file": q.file,
                            "cite": q.cite,
                            "text": q.text,
                            "reading_text": q.reading_text,
                            "url": q.url,
                            "sha256": q.sha256,
                        }
                        for q in era.quotes
                        if q.id in share_quotes
                    ],
                }
                for era in book.eras_for(state)
            ]
            for state in sorted(book.state_eras)
        },
    }
    # The page's state picker reads only this list, so its bundle leaves out the rule text.
    release = {
        "released": [
            state
            for state in sorted(book.state_eras)
            if any(
                e.verified and e.person_checked and e.gap_code is None for e in book.eras_for(state)
            )
        ]
    }
    outputs = {
        ROOT / "web/src/engine/state-checks.json": data,
        ROOT / "web/src/engine/state-release.json": release,
    }
    for output, value in outputs.items():
        text = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
        if args.check:
            if not output.is_file() or output.read_text(encoding="utf-8") != text:
                raise SystemExit(
                    "Regenerate the web state checks with web/scripts/generate-state-checks.py."
                )
        else:
            output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
