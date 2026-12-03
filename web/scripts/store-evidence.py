"""Read the constraint count and hash from the committed source store."""

import hashlib
import json
from pathlib import Path

from everyheir.store import constraints

# This checkout's store, from the script's own path, not wherever the installed package points.
store = Path(__file__).resolve().parents[2] / "data/every-heir.rl"
count = len(constraints(store))
if count == 0:
    raise SystemExit("The source store has no constraints.")
sha256 = hashlib.sha256(store.read_bytes()).hexdigest()
print(json.dumps({"sha256": sha256, "constraints": count}, indent=2))
