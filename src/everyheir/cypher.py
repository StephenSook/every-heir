"""Load the shared Cypher files under cypher/. The web page reads the same files."""

from __future__ import annotations

import re
from functools import cache

from everyheir.rules import REPO_ROOT

CYPHER_DIR = REPO_ROOT / "cypher"
# The graph's schema: set and applied by db.ontology.set and db.ontology.apply() (relate-db
# 1.5.0), which needs the "ontology" preview. A store's relate.yaml turns it on in-band.
ONTOLOGY = REPO_ROOT / "ontology" / "every-heir.yaml"
PREVIEW = "ontology"
IN_BAND_CONFIG = "version: 1\npreview: [ontology]\n"


@cache
def statements(name: str) -> tuple[str, ...]:
    """The statements in cypher/<name>.cypher, split on a semicolon that ends a line."""
    text = (CYPHER_DIR / f"{name}.cypher").read_text(encoding="utf-8")
    parts = [part.strip() for part in re.split(r";[ \t]*(?:\n|$)", text)]
    return tuple(part for part in parts if _has_code(part))


def query(name: str) -> str:
    found = statements(name)
    if len(found) != 1:
        raise ValueError(f"cypher/{name}.cypher holds {len(found)} statements, expected 1")
    return found[0]


def _has_code(part: str) -> bool:
    return any(line.strip() and not line.strip().startswith("//") for line in part.splitlines())
