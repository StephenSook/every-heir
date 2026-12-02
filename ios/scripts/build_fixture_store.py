"""Build the store the iPhone contract tests open, from the committed court family.

    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures
    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures --record
    uv run python ios/scripts/build_fixture_store.py ios/build/fixtures --check

It uses only the engine's public API (build_graph, settle, holdings, Graph.open) and the pinned
Relate CLI's `relate clone`, and runs no Cypher of its own. It writes into the folder:

- court: the Reed v. Norman family entered and its deaths settled in order, as the engine
  settles them, in a Relate store folder written by Graph.new(path=...). The engine puts the
  ontology's preview opt-in in the store's own relate.yaml and applies the ontology, so the
  store carries its constraints with it.
- court.rl: the same store as one file, made from the folder by `relate clone`, the step that
  makes data/every-heir.rl. This is the form the app bundles. The builder opens it read-only
  through the engine and stops unless it reads back the same holdings as the folder.
- court.json: what the engine says about that store (settlements and holdings), which the
  tests compare with what the phone reads.

It prints a SHA-256 for each: for a file the file's own; for the court folder, the SHA-256 of
its listing, one line per file holding the file's SHA-256 and its path, in path order.
--record writes them to ios/EveryHeirCore/Tests/Vectors/fixture-store.sha256. Relate names a
store's segment files with random ids (nodes/0-262144-<random hex>.parquet) and its manifest
lists them, so two builds of the store differ and hash differently; court.json is the same every
time. So --check does not rebuild the folder: it checks that the folder holds exactly the
recorded store and file, then builds again in a temporary folder and checks that the engine
still writes the recorded court.json. It exits 1 if either differs.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from everyheir.engine import Graph, Refusal, Settlement
from everyheir.families import build_graph, date_range, family_paths, load_family
from everyheir.rules import load_rules

REPO = Path(__file__).resolve().parents[2]
RECORD = REPO / "ios/EveryHeirCore/Tests/Vectors/fixture-store.sha256"
FILES = ("court", "court.rl", "court.json")
RELATE_PIN = "Relate v1.5.0"
# The court family the contract tests read. Other committed families (the held-out court
# opinions) are covered by the core vectors.
COURT_FAMILY = "reed-v-norman.json"
# The "today" the holdings are read at. Fixed, so the fixture does not change with the clock.
TODAY = date(2026, 12, 2)


def build_court(out: Path) -> dict[str, Any]:
    paths = [p for p in family_paths() if p.name == COURT_FAMILY]
    if len(paths) != 1:
        raise SystemExit(f"expected the committed family {COURT_FAMILY}, found {paths}")
    raw = load_family(paths[0])
    graph = build_graph(raw, load_rules(), development=True, path=out / "court")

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
    owners = owners_of(graph, tracts, span[1])
    graph.flush()
    graph.close()
    return {
        "family": paths[0].name,
        "tracts": tracts,
        "outcomes": outcomes,
        "owners": owners,
        "settlements": settlements,
    }


def owners_of(graph: Graph, tracts: list[str], between: date) -> dict[str, Any]:
    """The holdings of each tract today and on the last day of the first death's range."""
    owners: dict[str, Any] = {}
    for tract in tracts:
        for label, when in (("today", TODAY), ("between", between)):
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
    return owners


def clone_to_file(out: Path, fixture: dict[str, Any]) -> None:
    """Make court.rl from the court folder with the pinned `relate clone`, then stop unless the
    engine, opening the file read-only, reads back the holdings the folder gave."""
    cli = shutil.which("relate")
    if cli is None:
        raise SystemExit("the relate CLI is not on PATH")
    version = subprocess.run([cli, "--version"], check=True, capture_output=True, text=True)
    found = (version.stdout.splitlines() or [""])[0].strip()
    if found != RELATE_PIN:
        raise SystemExit(f"expected {RELATE_PIN}, found {found!r}")
    subprocess.run(
        [cli, "clone", str(out / "court"), str(out / "court.rl")],
        check=True,
        capture_output=True,
        text=True,
    )
    tract = fixture["tracts"][0]
    between = date.fromisoformat(fixture["owners"][f"{tract}@between"]["as_of"])
    graph = Graph.open(out / "court.rl")
    try:
        read_back = owners_of(graph, fixture["tracts"], between)
    finally:
        graph.close()
    if read_back != fixture["owners"]:
        raise SystemExit("court.rl does not read back the holdings of the court folder")


def build(out: Path) -> dict[str, str]:
    out.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        path = out / name
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
    fixture = build_court(out)
    clone_to_file(out, fixture)
    (out / "court.json").write_text(json.dumps(fixture, indent=2) + "\n", encoding="utf-8")
    return {name: digest(out / name) for name in FILES}


def recorded() -> dict[str, str]:
    lines = RECORD.read_text(encoding="utf-8").splitlines()
    return {name: digest for digest, name in (line.split("  ", 1) for line in lines if line)}


def digest(path: Path) -> str:
    """A file's SHA-256, or a folder's: the SHA-256 of its listing (each file's SHA-256 and
    path, in path order)."""
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    if not path.is_dir():
        return "missing"
    files = sorted(f for f in path.rglob("*") if f.is_file())
    if not files:
        return "empty"
    listing = "".join(
        f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(path).as_posix()}\n"
        for f in files
    )
    return hashlib.sha256(listing.encode("utf-8")).hexdigest()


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
