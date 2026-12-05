"""Every share in the committed exports cites a clause of the rule era that settled its death,
and the clause fits the kind of share: the spouse line for a spouse, the children line for a
descendant. A share whose quote id the era doesn't hold would print with no statute line."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_committed_share_cites_a_clause_of_its_own_era() -> None:
    rules = json.loads((ROOT / "rules" / "georgia.json").read_text(encoding="utf-8"))
    eras = rules["eras"] if isinstance(rules, dict) else rules
    held = {era["id"]: {q["id"] for q in era["quotes"]} for era in eras}
    checked = 0
    for path in sorted((ROOT / "data" / "export").glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if "deaths" not in doc:
            continue
        spouses = {frozenset((m["a"], m["b"])) for m in doc["facts"].get("married", [])}
        for death in doc["deaths"]:
            for share in death.get("shares", []):
                checked += 1
                where = (path.name, death["person"], share["heir"])
                assert share["quote_id"] in held[death["era"]], where
                married = frozenset((death["person"], share["heir"])) in spouses
                assert (share["quote_id"] == "spouse-and-descendants") == married, where
    # Reed alone settles two deaths and five shares, so a walk that read nothing fails here.
    assert checked >= 20, checked
