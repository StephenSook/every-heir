"""Export the Python release verdicts, the state worksheet's rules and its worked example."""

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

    # The statute lines a state share can cite and the method lines StateGraph._settle adds.
    # The browser receives only these. A missing required quote is refused as unverified.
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
        "per-capita",
        "representation",
    }
    book = load_rules(ROOT)
    files = [
        *(ROOT / "rules").glob("*.json"),
        *(ROOT / "docs/states/sources").rglob("*"),
        ROOT / "src/everyheir/rules.py",
        ROOT / "src/everyheir/quotes.py",
        ROOT / "src/everyheir/states/rules.py",
        ROOT / "vectors/states.json",
    ]
    # The hash of every input, as a record of what the files below were made from. The app never
    # reads it, so it sits in its own file.
    receipt = {
        "inputs": {
            path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(files)
            if path.is_file()
        },
    }
    data = {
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
    # The page reads only which states it may offer, so it doesn't carry every quote. A state is
    # released when one of its eras passed both checks and has no gap (state-rules.ts releasedEra).
    released = {
        "released": [
            state
            for state, eras in data["states"].items()
            if any(
                era["verified"] and era["person_checked"] and era["gap_code"] is None
                for era in eras
            )
        ]
    }
    # The page's worked example is one Python vector, so the page doesn't carry every state's.
    vectors = json.loads((ROOT / "vectors/states.json").read_text(encoding="utf-8"))
    worked = next(e for e in vectors["examples"] if e["id"] == "ga-fl-shared-child")
    example = {key: worked[key] for key in ("id", "as_of", "basis", "family")}
    engine = ROOT / "web/src/engine"
    outputs = {
        engine / "state-checks.json": data,
        engine / "state-inputs.json": receipt,
        engine / "state-release.json": released,
        engine / "state-worked-example.json": example,
    }
    for output, payload in outputs.items():
        text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        if args.check:
            if not output.is_file() or output.read_text(encoding="utf-8") != text:
                raise SystemExit(
                    f"{output.relative_to(ROOT).as_posix()} is stale. Regenerate the web state"
                    " checks with web/scripts/generate-state-checks.py."
                )
        else:
            output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
