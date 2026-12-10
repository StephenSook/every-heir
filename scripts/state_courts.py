"""The court check for land outside Georgia (everyheir.states.court), from the repo root.

    uv run python scripts/state_courts.py seal --answers-sha256 HEX   # before the answers exist
    uv run python scripts/state_courts.py compare                      # after they are added
    uv run python scripts/state_courts.py compare --write              # also record the result
    uv run python scripts/state_courts.py replay                       # does today's engine agree?

seal replays every family under state-courts/families in release mode and writes
state-courts/sealed.json and state-courts/answers.sha256. It refuses once a seal or
state-courts/answers.json exists. compare answers each figure in state-courts/answers.json from
the sealed predictions alone and prints one line per figure. It refuses a family file that
differs from the one the seal names. --write records the result in state-courts/comparison.json.
replay runs the families again on today's engine and says whether it still gives the sealed
predictions. Not legal advice.

Exit codes: 0 done, 1 a family, the seal or the answers can't be used (or replay differs),
2 usage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from everyheir.rules import REPO_ROOT
from everyheir.states import court


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def family_problems(root: Path) -> list[str]:
    """Each way the family files differ from the ones the seal names: compare answers from
    the sealed predictions but reads each family's dates and first holders from its file."""
    record = court.load_sealed(root)
    paths = {path.stem: path for path in court.family_paths(root)}
    problems = [
        f"{family_id}: in only one of {court.FAMILIES} and {court.SEALED}"
        for family_id in sorted(set(paths) ^ set(record["families"]))
    ]
    for family_id, path in sorted(paths.items()):
        sealed = record["families"].get(family_id)
        if sealed and sealed["file_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
            problems.append(f"{family_id}: the family file changed since the seal")
    return problems


def main(argv: list[str] | None = None, root: Path = REPO_ROOT) -> int:
    parser = argparse.ArgumentParser(prog="state_courts.py")
    commands = parser.add_subparsers(dest="command", required=True)
    sealing = commands.add_parser("seal", help="record the predictions before the answers")
    sealing.add_argument("--answers-sha256", required=True, help="SHA-256 of the answers file")
    comparing = commands.add_parser("compare", help="answer the revealed figures from the seal")
    comparing.add_argument("--write", action="store_true", help=f"write {court.COMPARISON}")
    commands.add_parser("replay", help="check today's engine against the seal")
    args = parser.parse_args(argv)
    try:
        if args.command == "seal":
            if (root / court.SEALED).exists():
                raise court.StateCourtError(f"{court.SEALED} exists; a seal is written once")
            record = court.seal(root, args.answers_sha256)
            write_json(root / court.SEALED, record)
            (root / court.ANSWERS_SHA256).write_text(
                f"{args.answers_sha256}  answers.json\n", encoding="utf-8"
            )
            print(f"sealed {len(record['families'])} families, engine {record['engine_sha256']}")
            for family_id, sealed in record["families"].items():
                outcomes = ", ".join(
                    f"{d['person']} " + ("settled" if d["settled"] else "/".join(d["codes"]))
                    for d in sealed["deaths"]
                )
                print(f"  {family_id} ({sealed['state']}): {outcomes or 'no death replayed'}")
            return 0
        if args.command == "replay":
            problems = court.replay_problems(root)
            for line in problems:
                print(line)
            if not problems:
                print("today's engine gives the sealed predictions for every family")
            return 1 if any("differs" in p or "no longer" in p for p in problems) else 0
        if problems := family_problems(root):
            raise court.StateCourtError("; ".join(problems))
        result = court.comparison_json(root)
    except court.StateCourtError as error:
        print(f"state court check refused: {error}", file=sys.stderr)
        return 1
    print("Every Heir court check outside Georgia, from the sealed predictions. Not legal advice.")
    for f in result["figures"]:
        engine = f["engine"] if f["engine"] is not None else "-"
        why = f" ({', '.join(f['codes'])})" if f["codes"] else ""
        kind = "decided" if f["decided"] else f["figure_kind"]
        print(
            f"  {f['family']} {f['state']} {f['tract']} {f['as_of']} {'+'.join(f['owners'])}:"
            f" court {f['court']}, engine {engine}, {f['verdict']}{why} [{kind}]"
        )
    s = result["summary"]
    figures = "figure" if s["decided"] == 1 else "figures"
    print(
        f"{s['decided']} {figures} a court decided in {s['families']} families:"
        f" {s['decided_matched']} matched, {s['decided_mismatched']} mismatched,"
        f" {s['decided_refused']} refused; {s['other_figures']} other figures"
    )
    if args.write:
        write_json(root / court.COMPARISON, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
