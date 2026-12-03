"""The browser's wire types are generated from data/export/schema.json. CI's web job never runs
the generator, so a schema change it can't read, or a stale export-types.ts, is caught here."""

from __future__ import annotations

import subprocess
import sys

from everyheir.rules import REPO_ROOT


def test_the_generated_export_types_match_the_schema() -> None:
    done = subprocess.run(
        [sys.executable, "-I", "web/scripts/generate-export-types.py", "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, (done.stdout + done.stderr)[-600:]
