"""Extend the Georgia graph schema only inside a new state partition."""

import json
from typing import Any

from everyheir.cypher import ONTOLOGY, query

ALABAMA_PERSON_FACTS = ("alabama_parents_complete", "alabama_survival_confirmed")


def apply_state_ontology(db: Any, jurisdiction: str) -> dict[str, Any]:
    # Let Relate read its own ontology format. A JSON round trip retains the keys,
    # constraints and relationship endpoints of the base schema.
    db.execute(query("ontology_set"), {"ontology": ONTOLOGY.read_text(encoding="utf-8")})
    schema = json.loads(db.execute("CALL db.ontology.get('json')").data[0]["ontology"])
    schema.update(
        id="every-heir-state", name="Every Heir state land", description="Land in one state."
    )
    nodes = schema["nodes"]
    nodes["Tract"]["properties"].update(
        state={"type": "STRING"},
        homestead_yes={"type": "LIST<STRING>"},
        homestead_no={"type": "LIST<STRING>"},
    )
    nodes["Person"]["properties"]["descendants_complete"] = {"type": "BOOLEAN"}
    nodes["Person"]["properties"]["special_rights_resolved"] = {"type": "BOOLEAN"}
    if jurisdiction == "AL":
        for fact in ALABAMA_PERSON_FACTS:
            nodes["Person"]["properties"][fact] = {"type": "BOOLEAN"}
    nodes["Rule"]["description"] = "A dated intestacy rule for this state's land."
    nodes["Rule"]["properties"]["jurisdiction"] = {"type": "STRING"}
    schema["relationships"]["PASSED_TO"]["properties"]["jurisdiction"] = {"type": "STRING"}
    db.execute(query("ontology_set"), {"ontology": json.dumps(schema)})
    applied: dict[str, Any] = db.execute(query("ontology_apply")).data[0]
    return applied
