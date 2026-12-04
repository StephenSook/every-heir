"""web/tests/fixtures/family-file-roundtrip.json: the court-example preset saved as the page's
family file (every-heir-family.json), written from the Reed export.

The page saves one person's form as every-heir-family.json and opens it again
(web/src/ui/family-file.ts, format in docs/family-format.md). An heir who died can carry
died_to, the last day the death could fall on, so a death known only as a range survives a save
and an open. This writes the saved file for the court-example preset, where Rachel Norman Reed
died in 1920 with the day unknown, and one file the page must refuse, with its message.

    uv run python -I web/tests/fixtures/family-file-roundtrip.py           # write the fixture
    uv run python -I web/tests/fixtures/family-file-roundtrip.py --check   # exit 1 if it is stale
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from typing import Any

from everyheir.rules import REPO_ROOT

OUT = REPO_ROOT / "web" / "tests" / "fixtures" / "family-file-roundtrip.json"
EXPORT = REPO_ROOT / "data" / "export" / "reed-v-norman.json"
NOTE = (
    "Test fixture, not evidence. The court-example preset from Reed v. Norman (1924), saved as the"
    " page's family file. Opening `file` and saving it again must give the same file. Opening"
    " each `refused` file must fail with its message."
)


def saved_file() -> dict[str, Any]:
    """The preset's family, in the page's family-file format, each death range kept."""
    facts = json.loads(EXPORT.read_text(encoding="utf-8"))["facts"]
    people = {p["id"]: p for p in facts["people"]}
    held = facts["held"][0]
    holder = people[held["person"]]
    first = holder["id"]
    pairs = [(m["a"], m["b"]) for m in facts["married"]]
    spouses = [b if a == first else a for a, b in pairs if first in (a, b)]
    children = [c["child"] for c in facts["child_of"] if c["parent"] == first]
    heir_ids = list(dict.fromkeys(spouses + children))
    heirs: list[dict[str, Any]] = []
    for heir in heir_ids:
        person = people[heir]
        if person.get("died_from"):
            row: dict[str, Any] = {"name": person["name"], "evidence": "died"}
            row["day"] = person["died_from"]
            if person["died_to"] != person["died_from"]:
                row["died_to"] = person["died_to"]
        else:
            row = {"name": person["name"], "evidence": "alive", "day": person["alive_on"]}
        heirs.append(row)
    number = {heir: i + 1 for i, heir in enumerate(heir_ids)}
    answer = holder.get("spouse_election") or ""
    # The widows the answer is for: the first holder's wives who outlived the last day he died.
    widows = [
        number[s]
        for s in spouses
        if people[s]["sex"] == "F" and (people[s].get("died_from") or "9999") > holder["died_to"]
    ]
    death = holder["died_from"]
    if holder["died_to"] != death:
        death = f"{death} to {holder['died_to']}"
    return {
        "format": "every-heir-family",
        "version": 1,
        "holder": holder["name"],
        "tract": next(t["name"] for t in facts["tracts"] if t["id"] == held["tract"]),
        "share": f"{held['num']}/{held['den']}",
        "death": death,
        "heirs": heirs,
        "marriages": [{"spouse": number[s], "sex": people[s]["sex"]} for s in spouses],
        # The preset fills Yes from the court record for each of the holder's children.
        "children": [
            {"child": number[c], "parent": "first-holder", "eligible": "yes"} for c in children
        ],
        "electionAnswer": answer,
        **({"electionFor": widows} if answer else {}),
    }


def document() -> dict[str, Any]:
    good = saved_file()
    ranged = next(i for i, h in enumerate(good["heirs"]) if "died_to" in h)
    backwards = copy.deepcopy(good)
    row = backwards["heirs"][ranged]
    row["died_to"] = f"{int(row['day'][:4]) - 1}{row['day'][4:]}"
    return {
        "note": NOTE,
        "label": "test fixture, not evidence",
        "file": good,
        "refused": [
            {
                "file": backwards,
                "message": f"Heir {ranged + 1}'s death range must start with the earlier date.",
            }
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args(argv)
    text = json.dumps(document(), indent=2, ensure_ascii=False) + "\n"
    if args.check:
        current = OUT.is_file() and OUT.read_text(encoding="utf-8") == text
        print(f"{OUT.name} is current" if current else f"{OUT.name} is stale")
        return 0 if current else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
