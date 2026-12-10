"""The web page's sample GEDCOM file, made from the Reed v. Norman court family.

    uv run python -I web/scripts/reed-gedcom.py
    uv run python -I web/scripts/reed-gedcom.py --check

The page's "Try a sample GEDCOM file" button opens web/src/gedcom/sample/reed-v-norman.ged. Every
person, date, marriage and child link in it comes from data/export/reed-v-norman.json, the facts the
engine settles for Reed v. Norman, 157 Ga. 183 (1924). The people are long dead and named in that
public opinion. GEDCOM has no place for the land, its share or the widow's election, so the page
asks for the land and share, and the form asks for the election.
"""

from __future__ import annotations

import argparse
import calendar
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EXPORT = ROOT / "data" / "export" / "reed-v-norman.json"
SAMPLE = ROOT / "web" / "src" / "gedcom" / "sample" / "reed-v-norman.ged"
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def day(value: str) -> str:
    year, month, date = value.split("-")
    return f"{int(date)} {MONTHS[int(month) - 1]} {int(year)}"


def span(start: str, end: str) -> str:
    """A GEDCOM date for the days from start to end, both ISO dates, losing nothing."""
    if start == end:
        return day(start)
    first_year, first_month, first_day = (int(part) for part in start.split("-"))
    last_year, last_month, last_day = (int(part) for part in end.split("-"))
    whole_years = (first_month, first_day, last_month, last_day) == (1, 1, 12, 31)
    if whole_years:
        return str(first_year) if first_year == last_year else f"BET {first_year} AND {last_year}"
    month_end = calendar.monthrange(last_year, last_month)[1]
    if (first_year, first_month, first_day) == (last_year, last_month, 1) and last_day == month_end:
        return f"{MONTHS[first_month - 1]} {first_year}"
    return f"BET {day(start)} AND {day(end)}"


def name(full: str) -> str:
    """The name with its last word marked as the surname, unless it is a role, not a name."""
    if full[:1].islower():
        return full
    given, _, surname = full.rpartition(" ")
    return f"{given} /{surname}/" if given else f"/{surname}/"


def xref(person_id: str) -> str:
    return "@" + person_id.upper() + "@"


def sample() -> str:
    export = json.loads(EXPORT.read_text(encoding="utf-8"))
    facts: dict[str, Any] = export["facts"]
    people: list[dict[str, Any]] = facts["people"]
    sex = {person["id"]: person["sex"] for person in people}
    cites = {person["cite"] for person in people}
    if len(cites) != 1:
        raise SystemExit("Expected one court opinion for the Reed family.")
    (cite,) = cites

    # One family for each marriage and one for each other set of parents, with its children.
    parents: dict[str, list[str]] = {}
    for link in facts["child_of"]:
        parents.setdefault(link["child"], []).append(link["parent"])
    couples = [tuple(sorted((pair["a"], pair["b"]))) for pair in facts["married"]]
    parent_sets = sorted({tuple(sorted(found)) for found in parents.values()} - set(couples))
    families = [(f"@F{index}@", couple) for index, couple in enumerate(couples + parent_sets, 1)]
    if len({members for _, members in families}) != len(families):
        raise SystemExit("Two families have the same parents.")
    married = set(couples)

    lines = [
        "0 HEAD",
        "1 SOUR EVERY_HEIR",
        "2 NAME Every Heir",
        "1 GEDC",
        "2 VERS 5.5.1",
        "2 FORM LINEAGE-LINKED",
        "1 CHAR UTF-8",
        f"1 NOTE A sample family from {cite}, a public court opinion.",
        "2 CONT Made by web/scripts/reed-gedcom.py from data/export/reed-v-norman.json.",
        "2 CONT GEDCOM has no place for the land, its share or the widow's election.",
    ]
    for person in people:
        pid = person["id"]
        lines += [f"0 {xref(pid)} INDI", f"1 NAME {name(person['name'])}"]
        if person["sex"]:
            lines.append(f"1 SEX {person['sex']}")
        if person["born_from"]:
            lines += ["1 BIRT", f"2 DATE {span(person['born_from'], person['born_to'])}"]
        if person["died_from"]:
            lines += ["1 DEAT", f"2 DATE {span(person['died_from'], person['died_to'])}"]
        if person["alive_on"]:
            lines += ["1 EVEN", "2 TYPE Known alive", f"2 DATE {day(person['alive_on'])}"]
        lines.append(f"1 NOTE {person['quote']}")
        for family, members in families:
            if tuple(sorted(parents.get(pid, []))) == members:
                lines.append(f"1 FAMC {family}")
        lines += [f"1 FAMS {family}" for family, members in families if pid in members]
    for family, members in families:
        lines.append(f"0 {family} FAM")
        for member in members:
            role = {"M": "HUSB", "F": "WIFE"}.get(sex[member] or "")
            if role is None:
                raise SystemExit(f"{member} needs a recorded sex to be a parent in GEDCOM.")
            lines.append(f"1 {role} {xref(member)}")
        lines += [
            f"1 CHIL {xref(child)}"
            for child, found in parents.items()
            if tuple(sorted(found)) == members
        ]
        if members in married:
            lines.append("1 MARR")
    lines.append("0 TRLR")
    if any(len(line) > 255 for line in lines):
        raise SystemExit("A GEDCOM line is longer than 255 characters.")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the committed file differs")
    args = parser.parse_args()
    text = sample()
    if args.check:
        if not SAMPLE.exists() or SAMPLE.read_text(encoding="utf-8") != text:
            sys.exit(f"{SAMPLE.relative_to(ROOT)} is out of date. Run web/scripts/reed-gedcom.py.")
        return
    SAMPLE.parent.mkdir(parents=True, exist_ok=True)
    SAMPLE.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
