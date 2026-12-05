"""What a one-level lookup misses, recomputed from the committed exports: the README sentence and
the FACTS keys behind it say the same as a fresh count."""

from __future__ import annotations

import importlib.util
import json
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
WRITER = ROOT / "scripts" / "write_readme_results.py"


def families() -> dict[str, dict[str, Any]]:
    """Each settled court family: its settled deaths, the first holder's own heirs with the share
    each takes, and the owners on the export's last date."""
    out: dict[str, dict[str, Any]] = {}
    for path in sorted((ROOT / "data" / "export").glob("*.json")):
        if path.name in ("schema.json", "rules-only.json"):
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        held = doc["facts"]["held"]
        settled = [d for d in doc["deaths"] if d.get("settled")]
        if not held or not doc["expected"] or not settled:
            continue
        first, tract = held[0]["person"], held[0]["tract"]
        base = Fraction(int(held[0]["num"]), int(held[0]["den"]))
        death = next(d for d in settled if d["person"] == first)
        one_level = {
            s["heir"]: base * Fraction(int(s["num"]), int(s["den"])) for s in death["shares"]
        }
        last = max(doc["expected"])
        owners = {r["owner"]: r for r in doc["expected"][last] if r["tract"] == tract}
        names = {p["id"]: p["name"] for p in doc["facts"]["people"]}
        out[doc["family_id"]] = {
            "settled": len(settled),
            "one_level": one_level,
            "owners": owners,
            "names": names,
        }
    return out


def test_the_facts_are_a_fresh_count_from_the_exports() -> None:
    found = families()
    reed = found.pop("reed-v-norman")
    (multi,) = [r for r in reed["owners"].values() if r["paths"] > 1]
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]

    def value(key: str) -> Any:
        return facts[key]["value"]

    assert value("flat.reed.owners") == len(reed["owners"]) == 8
    assert value("flat.reed.one_level_owners") == len(set(reed["owners"]) & set(reed["one_level"]))
    assert value("flat.reed.multi_path_owner") == reed["names"][multi["owner"]]
    assert value("flat.reed.multi_path_one_level_share") == str(reed["one_level"][multi["owner"]])
    assert value("flat.reed.multi_path_share") == f"{multi['num']}/{multi['den']}"
    assert value("flat.reed.multi_path_paths") == multi["paths"]
    assert found and all(f["settled"] == 1 for f in found.values())
    # A family can also hold a death the engine refused (Jones v. Alexander does), so the
    # sentence counts settled deaths, not every death.
    jones = json.loads(
        (ROOT / "data" / "export" / "jones-v-alexander.json").read_text(encoding="utf-8")
    )
    assert [d["settled"] for d in jones["deaths"]].count(False) >= 1
    assert value("flat.other_settled_families") == len(found)


def test_the_readme_sentence_is_rendered_from_the_facts() -> None:
    spec = importlib.util.spec_from_file_location("write_readme_results", WRITER)
    assert spec and spec.loader
    writer = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = writer
    spec.loader.exec_module(writer)
    facts, _, _ = writer.load()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert writer.render_flat_into(readme, facts) == readme
    assert (
        "In Reed v. Norman, a one-level lookup of the first holder's heirs finds 1 of the 8 owners"
        " and gives J. C. Reed 1/2. Following every death finds all 8 and gives him 5/8 by two"
        " paths. The other four settled court families have one settled death each, so one level"
        " is enough there."
    ) in " ".join(readme.split())
    section = readme.split("(docs/engine.md#what-relate-decides-what-python-decides)", 1)[1].split(
        "\n### ", 1
    )[0]
    assert writer.FLAT_START in section and writer.FLAT_END in section
