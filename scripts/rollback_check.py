"""Prove that rollback restores the copy's counts and preserves the committed store's bytes.

Run with uv run python scripts/rollback_check.py.
Exit 0 when all checks pass or 1 with a one-line reason when a check fails.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

# The store carries its own ontology.
os.environ.pop("RELATE_PREVIEW", None)
import relate

REPO = Path(__file__).resolve().parent.parent
STORE_NAME = "data/every-heir.rl"
MANIFEST_NAME = "data/MANIFEST.sha256"


class Failed(Exception):
    """A rollback check failed."""


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_sha256() -> str:
    for line in (REPO / MANIFEST_NAME).read_text(encoding="utf-8").splitlines():
        digest, _, name = line.partition("  ")
        if name == STORE_NAME:
            return digest
    raise Failed(f"{MANIFEST_NAME} lists no {STORE_NAME}")


def describe(counts: tuple[int, int]) -> str:
    nodes, relationships = counts
    return f"{nodes} nodes, {relationships} relationships"


def check_counts(stage: str, db: Any, expected: tuple[int, int]) -> str:
    found = db.node_count(), db.relationship_count()
    if found != expected:
        raise Failed(f"{stage}: found {describe(found)}, expected {describe(expected)}")
    return f"{stage}: {describe(found)}"


def check(path: Path) -> list[str]:
    from everyheir.store import missing

    if not path.is_file():
        raise Failed(missing(path, REPO))
    before = sha256(path)
    db = relate.Database(str(path), read_only=True)
    try:
        nodes, relationships = db.node_count(), db.relationship_count()
    finally:
        db.close()
    original = nodes, relationships

    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / path.name
        shutil.copyfile(path, copy)
        db = relate.Database(str(copy))
        try:
            opened = check_counts("copy opened for writing", db, original)
            db.begin_transaction()
            db.execute(
                "CREATE (p:Person {id: 'rollback-probe', name: 'Rollback probe'}) RETURN p.id AS id"
            )
            created = check_counts(
                "after one CREATE inside the transaction", db, (nodes + 1, relationships)
            )
            db.rollback_transaction()
            rolled_back = check_counts("after rollback_transaction", db, original)
            probe = db.execute("MATCH (p:Person {id: 'rollback-probe'}) RETURN count(p) AS n")
            if probe.data != [{"n": 0}]:
                raise Failed(
                    "after rollback_transaction: expected zero rollback-probe nodes, "
                    f"found {probe.data}"
                )
        finally:
            db.close()

    after = sha256(path)
    if after != before:
        raise Failed(f"{STORE_NAME} SHA-256 changed during the check")
    if after != manifest_sha256():
        raise Failed(f"{STORE_NAME} SHA-256 does not match {MANIFEST_NAME}")
    return [
        f"committed store {STORE_NAME}: {describe(original)}",
        opened,
        created,
        f"{rolled_back}, no rollback-probe node",
        f"{STORE_NAME} SHA-256 unchanged and equal to {MANIFEST_NAME}",
    ]


def main() -> int:
    try:
        lines = check(REPO / STORE_NAME)
    except (Failed, OSError, relate.RelateNativeError) as failure:
        print(" ".join(str(failure).splitlines()))
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
