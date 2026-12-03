"""Every read path leaves the committed stores byte for byte as they were.

holdings, explain, each what-if question and the entry tools work a family out in memory or
open the committed store read-only. This hashes data/every-heir.rl and data/rules-only.rl, and
lists data/, before and after running each one.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from everyheir import cli
from everyheir.modeltest import tools
from everyheir.rules import REPO_ROOT, load_rules

DATA = REPO_ROOT / "data"
STORES = ("every-heir.rl", "rules-only.rl")
REED = ["--family", "reed-v-norman"]
COMMANDS = [
    ["holdings", *REED, "--asof", "1920-12-31"],
    ["explain"],
    ["what-if", *REED, "--death", "jj-reed", "--era", "ga-1969-widow-takes"],
    ["what-if", *REED, "--both-orders", "jj-reed"],
    ["what-if", *REED, "--dies-tomorrow", "jc-reed", "--tract", "reed-premises"],
]


def snapshot(folder: Path = DATA) -> tuple[dict[str, str], list[str]]:
    hashes = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in STORES}
    return hashes, sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


@pytest.mark.parametrize("argv", COMMANDS, ids=lambda argv: " ".join(argv[:3]))
def test_a_command_leaves_the_committed_stores_unchanged(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    before = snapshot()
    code = cli.main(argv)
    capsys.readouterr()
    assert code in {0, 1, 3}, argv
    assert snapshot() == before, argv


def test_the_entry_tools_leave_the_committed_stores_unchanged() -> None:
    before = snapshot()
    session = tools.Session(load_rules())
    try:
        undated = {"sex": None, "born_from": None, "born_to": None, "alive_on": None}
        person = {"id": "x", "name": "holder", **undated, "died_from": "2010-06-01",
                  "died_to": "2010-06-01"}  # fmt: skip
        assert session.call("add_person", person) == {"ok": True}
        owner = {"person": "x", "tract": "t", "tract_name": "t", "num": 1, "den": 1}
        assert session.call("set_first_owner", owner) == {"ok": True}
        session.call("settle_all", {"deaths": ["x"]})
        session.call("read_holdings", {"tract": "t", "as_of": "2011-01-01"})
    finally:
        session.close()
    assert snapshot() == before


def test_the_snapshot_sees_a_change(tmp_path: Path) -> None:
    """Control: the same check fails when a store's bytes change."""
    for name in STORES:
        (tmp_path / name).write_bytes((DATA / name).read_bytes())
    before = snapshot(tmp_path)
    with (tmp_path / STORES[0]).open("ab") as store:
        store.write(b"\0")
    assert snapshot(tmp_path) != before
