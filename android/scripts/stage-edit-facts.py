"""Stage only the starting facts behind the Swift core's recorded edit vectors."""

import json
import runpy
import sys
from pathlib import Path

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[2]
generator = runpy.run_path(str(root / "ios/EveryHeirCore/Tests/Vectors/make_edit_vectors.py"))
output = Path(sys.argv[1]) / "vectors" / "edit-facts.json"
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(
    json.dumps([family for family, _ in generator["test_families"]()]) + "\n",
    encoding="utf-8",
)
