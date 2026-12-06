"""docs/try-it.md "Read the store's counts without opening it" and docs/JUDGES.md step 3: the
`relate info --json` line runs as printed on the committed store, its output starts with the
fields the page shows, the counts the pages state are the ones it prints, and the store's bytes
and its folder are unchanged."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess

from everyheir import store
from everyheir.rules import REPO_ROOT

TRY_IT = REPO_ROOT / "docs" / "try-it.md"
JUDGES = REPO_ROOT / "docs" / "JUDGES.md"
LINE = "DO_NOT_TRACK=1 relate info --database data/every-heir.rl --json"


def section() -> str:
    text = TRY_IT.read_text(encoding="utf-8")
    return text.split("\n### Read the store's counts without opening it\n", 1)[1].split("\n### ")[0]


def test_the_line_prints_what_the_page_shows_and_leaves_the_store_alone() -> None:
    (command,) = re.findall(r"(?ms)^```bash\n(.*?)^```$", section())
    (shown,) = re.findall(r"(?ms)^```text\n(.*?)^```$", section())
    assert command.strip() == LINE
    before = hashlib.sha256(store.STORE.read_bytes()).hexdigest()
    files = sorted(p.name for p in store.STORE.parent.iterdir())
    # Only what a plain shell has, as tests/test_relate_cli_block.py runs its block.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG") if k in os.environ}
    run = subprocess.run(
        ["bash", "-euo", "pipefail", "-c", LINE],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout.count("\n") == 1
    assert run.stdout.startswith(shown.strip())
    info = json.loads(run.stdout)
    assert (info["node_count"], info["rel_count"]) == (94, 97)
    assert [i["name"] for i in info["indexes"]] == [
        "id_Person_key",
        "id_Quote_key",
        "id_Rule_key",
        "id_SurvivorshipRule_key",
        "id_Tract_key",
        "quote_text",
    ]
    assert len(info["constraints"]) == 100
    assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before
    assert sorted(p.name for p in store.STORE.parent.iterdir()) == files


def judges_step_3_commands() -> list[str]:
    """The lines in docs/JUDGES.md step 3's bash block, as a judge copies them."""
    text = JUDGES.read_text(encoding="utf-8")
    step = text.split("\n## 3. Ask the store yourself", 1)[1].split("\n## ", 1)[0]
    (block,) = re.findall(r"(?ms)^```bash\n(.*?)^```$", step)
    return [str(line) for line in block.splitlines()]


def test_the_pages_state_the_counts_it_prints() -> None:
    text = " ".join(section().split())
    assert text.startswith(
        "`relate info` reads a store file's own metadata and counts without opening the store."
    )
    assert (
        "6 indexes (an id key for each of the five node labels, and the full-text index"
        " `quote_text`) and its 100 constraints."
    ) in text
    assert LINE in judges_step_3_commands()
    judges = JUDGES.read_text(encoding="utf-8")
    flat = " ".join(judges.split())
    said = '`"node_count":94,"rel_count":97`, then the store\'s 6 indexes and 100 constraints.'
    assert said in flat
