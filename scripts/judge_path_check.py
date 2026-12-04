"""Check what the README's quick start printed, as CI's judge-path job does on a fresh clone.

The output must hold the README's expected line, and with the relate CLI on PATH it must end with
the README's "The last lines it prints" block, J. C. Reed's row included.

    bash scripts/judge-demo.sh > demo.txt
    python3 -I scripts/judge_path_check.py demo.txt
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = "<!-- JUDGE-EXPECTED:START -->\n```text\n"
LAST = "The last lines it prints:"


def _fence_after(readme: str, marker: str) -> str:
    tail = readme[readme.index(marker) :]
    match = re.search(r"(?m)^```[a-z]*\n(.*?)^```$", tail, flags=re.DOTALL)
    if match is None:
        raise ValueError(f"README.md has no fenced block after {marker!r}")
    return match[1]


def problems(readme: str, output: str, *, relate_on_path: bool) -> list[str]:
    found = []
    expected = readme.split(EXPECTED)[1].split("\n")[0]
    if expected not in output.splitlines():
        found.append("the output has no line equal to the README's expected line")
    if relate_on_path and not output.endswith(_fence_after(readme, LAST)):
        found.append("the output doesn't end with the README's 'The last lines it prints' block")
    return found


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: judge_path_check.py OUTPUT_FILE", file=sys.stderr)
        return 2
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    output = Path(argv[0]).read_text(encoding="utf-8")
    found = problems(readme, output, relate_on_path=shutil.which("relate") is not None)
    for problem in found:
        print(f"FAIL {problem}")
    print(f"judge path: {'FAIL' if found else 'PASS'}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
