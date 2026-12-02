"""Build the store the iPhone contract tests open, from the committed court family.

    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures
    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures --record
    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures --check

It uses only the engine's public API (build_graph, settle, holdings) and runs no Cypher of its
own. It writes into the folder:

- court.rl: the family entered and its deaths settled in order, as the engine settles them.
- court-ontology.rl: the same store with `preview: [ontology]` stored in the file, written by
  a writable Relate open with relate.yaml beside it.
- court.json: what the engine says about that store (settlements and holdings), which the
  tests compare with what the phone reads.

It prints the SHA-256 of each file, and --record writes them to
ios/EveryHeirCore/Tests/Vectors/fixture-store.sha256. Relate names a store's node segments with
random ids (nodes/0-262144-<random hex>), so two builds of court.rl differ in those names and
hash differently; court.json is the same every time. So --check does not rebuild the folder:
it checks that the folder holds exactly the recorded files, then builds again in a temporary
folder and checks that the engine still writes the recorded court.json. It exits 1 if either
differs.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

import relate

from everyheir.engine import Refusal, Settlement
from everyheir.families import build_graph, date_range, family_paths, load_family
from everyheir.rules import load_rules

REPO = Path(__file__).resolve().parents[2]
RECORD = REPO / "ios/EveryHeirCore/Tests/Vectors/fixture-store.sha256"
FILES = ("court.rl", "court-ontology.rl", "court.json")
# The "today" the holdings are read at. Fixed, so the fixture does not change with the clock.
TODAY = date(2026, 12, 2)
ONTOLOGY_CONFIG = "version: 1\npreview: [ontology]\n"


def build_court(out: Path) -> dict[str, Any]:
    paths = family_paths()
    if len(paths) != 1:
        raise SystemExit(f"expected one committed family, found {[p.name for p in paths]}")
    raw = load_family(paths[0])
    graph = build_graph(raw, load_rules(), development=True, path=out / "court.rl")

    outcomes: list[dict[str, Any]] = []
    settlements: list[dict[str, Any]] = []
    for person in raw["deaths"]:
        result = graph.settle(person)
        outcomes.append({"death": person, "refused": isinstance(result, Refusal)})
        if isinstance(result, Refusal):
            break
        assert isinstance(result, Settlement)
        settlements.append(
            {
                "x": person,
                "rule": result.era_id,
                "shares": sorted(
                    (
                        {"heir": s.heir, "num": s.num, "den": s.den, "quote": s.quote_id}
                        for s in result.shares
                    ),
                    key=lambda s: s["heir"],
                ),
            }
        )

    tracts = sorted({h["tract"] for h in raw["holdings"]})
    first_death = next(p for p in raw["people"] if p["id"] == raw["deaths"][0])
    span = date_range(first_death["died"])
    if span is None:
        raise SystemExit(f"{first_death['id']} has no date of death")
    owners: dict[str, Any] = {}
    for tract in tracts:
        for label, when in (("today", TODAY), ("between", span[1])):
            held = graph.holdings(tract, when)
            owners[f"{tract}@{label}"] = {
                "as_of": when.isoformat(),
                "owners": [
                    {
                        "owner": o.owner,
                        "num": str(o.num),
                        "den": str(o.den),
                        "paths": o.paths,
                        "died_unsettled": o.died_unsettled,
                    }
                    for o in held.owners
                ],
            }
    graph.flush()
    graph.close()
    return {
        "family": paths[0].name,
        "tracts": tracts,
        "outcomes": outcomes,
        "owners": owners,
        "settlements": settlements,
    }


def store_ontology_config(out: Path) -> None:
    """Copy court.rl and store the ontology opt-in inside the copy: a writable open reads the
    relate.yaml beside the file and keeps it in the store."""
    with tempfile.TemporaryDirectory() as stage_dir:
        stage = Path(stage_dir)
        shutil.copyfile(out / "court.rl", stage / "court-ontology.rl")
        (stage / "relate.yaml").write_text(ONTOLOGY_CONFIG, encoding="utf-8")
        relate.Database(str(stage / "court-ontology.rl")).close()
        shutil.copyfile(stage / "court-ontology.rl", out / "court-ontology.rl")


def build(out: Path) -> dict[str, str]:
    out.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        (out / name).unlink(missing_ok=True)
    fixture = build_court(out)
    store_ontology_config(out)
    (out / "court.json").write_text(json.dumps(fixture, indent=2) + "\n", encoding="utf-8")
    return {name: digest(out / name) for name in FILES}


def recorded() -> dict[str, str]:
    lines = RECORD.read_text(encoding="utf-8").splitlines()
    return {name: digest for digest, name in (line.split("  ", 1) for line in lines if line)}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "missing"


def check(out: Path) -> int:
    want = recorded()
    held = {name: digest(out / name) for name in FILES}
    differ = sorted(n for n in FILES if want.get(n) != held[n])
    for name in FILES:
        print(f"{held[name]}  {name} in {out}")
    with tempfile.TemporaryDirectory() as fresh:
        rebuilt = build(Path(fresh))["court.json"]
    print(f"{rebuilt}  court.json from a fresh build")
    if rebuilt != want.get("court.json"):
        differ.append("court.json from a fresh build")
    if differ:
        print(f"differs from {RECORD.relative_to(REPO)}: {', '.join(differ)}", file=sys.stderr)
        return 1
    print(f"matches {RECORD.relative_to(REPO)}")
    return 0


def main(argv: list[str]) -> int:
    if (
        len(argv) < 2
        or (len(argv) == 3 and argv[2] not in ("--record", "--check"))
        or len(argv) > 3
    ):
        print(__doc__, file=sys.stderr)
        return 2
    out = Path(argv[1])
    mode = argv[2] if len(argv) == 3 else None
    if mode == "--check":
        return check(out)
    digests = build(out)
    for name, value in digests.items():
        print(f"{value}  {name}")
    if mode == "--record":
        RECORD.write_text("".join(f"{d}  {n}\n" for n, d in digests.items()), encoding="utf-8")
        print(f"recorded in {RECORD.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
