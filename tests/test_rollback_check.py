"""Check the rollback proof and its README output."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from typing import Any

import pytest

from everyheir import store
from everyheir.rules import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "rollback_check.py"


def run() -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("RELATE_PREVIEW", None)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )


def test_rollback_restores_counts_and_preserves_the_committed_file() -> None:
    result = run()
    assert result.returncode == 0, result.stdout + result.stderr
    counts = store.counts(store.STORE)
    nodes, relationships = counts["nodes"], counts["relationships"]
    original = f"{nodes} nodes, {relationships} relationships"
    created = f"{nodes + 1} nodes, {relationships} relationships"
    assert result.stdout.splitlines() == [
        f"committed store data/every-heir.rl: {original}",
        f"copy opened for writing: {original}",
        f"after one CREATE inside the transaction: {created}",
        f"after rollback_transaction: {original}, no rollback-probe node",
        "data/every-heir.rl SHA-256 unchanged and equal to data/MANIFEST.sha256",
    ]


def test_a_commit_in_place_of_rollback_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RELATE_PREVIEW", raising=False)
    spec = importlib.util.spec_from_file_location("rollback_check", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    database = module.relate.Database
    nodes = store.counts(store.STORE)["nodes"]

    class CommitInsteadOfRollback:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.db = database(*args, **kwargs)

        def __getattr__(self, name: str) -> Any:
            return getattr(self.db, name)

        def rollback_transaction(self) -> None:
            self.db.commit_transaction()

    monkeypatch.setattr(module.relate, "Database", CommitInsteadOfRollback)
    message = f"after rollback_transaction: found {nodes + 1} nodes"
    with pytest.raises(module.Failed, match=message):
        module.check(store.STORE)


def test_readme_shows_the_scripts_output() -> None:
    result = run()
    assert result.returncode == 0, result.stdout + result.stderr
    readme = (REPO_ROOT / "docs/engine.md").read_text(encoding="utf-8")
    section = readme.split("`scripts/rollback_check.py` copies", 1)[1].split(
        "\n`uv run python -m everyheir.fromempty`", 1
    )[0]
    block = re.search(r"(?m)^It prints:\n\n```text\n(.*?)^```$", section, re.DOTALL)
    assert block is not None
    assert block.group(1) == result.stdout
