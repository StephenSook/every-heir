"""The browser's copy of the rule checks matches the rule book and sources/manifest.json.

web/src/engine/rule-checks.json holds each rule's release check, each quote's reading text and,
for each file a rule quotes, its source id, URL and SHA-256 from sources/manifest.json. The page
reads only that file, so a manifest or rule book change must regenerate it with
web/scripts/generate-rule-checks.py. This runs the script's own --check without node.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "web" / "scripts" / "generate-rule-checks.py"


def test_the_web_rule_checks_match_the_rule_book_and_the_source_manifest() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr or result.stdout
