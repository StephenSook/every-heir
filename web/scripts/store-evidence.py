"""Read the constraint count and hash from the committed source store."""

import hashlib
import json

from everyheir.rules import REPO_ROOT
from everyheir.store import constraints

store = REPO_ROOT / "data/every-heir.rl"
count = len(constraints(store))
if count == 0:
    raise SystemExit("The source store has no constraints.")
sha256 = hashlib.sha256(store.read_bytes()).hexdigest()
print(json.dumps({"sha256": sha256, "constraints": count}, indent=2))
