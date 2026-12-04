"""Every read path leaves the committed stores byte for byte as they were.

holdings, explain, each what-if question and the entry tools work a family out in memory or
open the committed store read-only. This hashes data/every-heir.rl and data/rules-only.rl, and
lists data/, before and after running each one. Each run must reach its read: a command that
stopped early would prove nothing.

No court family has a living owner with heirs or a death recorded as simultaneous, so the
both-orders and dies-tomorrow questions run on small graphs built in memory, through the same
engine call the command makes.
"""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

import pytest

from everyheir import cli
from everyheir.engine import Graph, Settlement
from everyheir.modeltest import tools
from everyheir.rules import REPO_ROOT, load_rules

DATA = REPO_ROOT / "data"
STORES = ("every-heir.rl", "rules-only.rl")
REED = ["--family", "reed-v-norman"]
# Each command, and a line its output holds only when it reached the read.
COMMANDS = [
    (["holdings", *REED, "--asof", "1920-12-31"], "  jc-reed       5/8    J. C. Reed\n"),
    (["explain"], "Relate's own PROFILE plan for cypher/holdings.cypher"),
    (
        ["what-if", *REED, "--death", "jj-reed", "--era", "ga-1969-widow-takes"],
        "hypothetical: jc-reed receives 1/2",
    ),
]
DAY = date(2015, 2, 3)


def snapshot(folder: Path = DATA) -> tuple[dict[str, str], list[str]]:
    hashes = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in STORES}
    return hashes, sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))


@pytest.mark.parametrize(
    ("argv", "reached"), COMMANDS, ids=lambda v: " ".join(v[:3]) if isinstance(v, list) else ""
)
def test_a_command_leaves_the_committed_stores_unchanged(
    argv: list[str], reached: str, capsys: pytest.CaptureFixture[str]
) -> None:
    before = snapshot()
    code = cli.main(argv)
    out = capsys.readouterr().out
    assert code == 0, out
    assert reached in out
    assert snapshot() == before


def test_both_orders_and_dies_tomorrow_leave_the_committed_stores_unchanged() -> None:
    before = snapshot()
    pair = Graph.new()
    day = date(1982, 10, 31)
    for p in ("parent", "child"):
        pair.add_person(p, p, died=(day, day), alive_on=day)
    for p in ("sibling", "grandchild"):
        pair.add_person(p, p, alive_on=DAY)
    pair.add_child("child", "parent")
    pair.add_child("sibling", "parent")
    pair.add_child("grandchild", "child")
    pair.add_simultaneous_death("parent", "child")
    owners = Graph.new()
    owners.add_person("original", "original holder", died=(date(2010, 1, 1), date(2010, 1, 1)))
    owners.add_person("owner", "owner", alive_on=date(2013, 1, 1))
    owners.add_person("child", "child", alive_on=date(2021, 1, 1))
    owners.add_child("owner", "original")
    owners.add_child("child", "owner")
    owners.add_holding("original", "land", "land", 1, 1)
    try:
        assert isinstance(owners.settle("original"), Settlement)
        orders = pair.what_if(both_orders="parent").scenarios
        assert len(orders) == 2 and all(s.settlements and s.refusal is None for s in orders)
        (tomorrow,) = owners.what_if(dies_tomorrow="owner", tract="land", on=DAY).scenarios
        assert tomorrow.refusal is None and tomorrow.holdings is not None
    finally:
        pair.close()
        owners.close()
    assert snapshot() == before


def test_the_entry_tools_leave_the_committed_stores_unchanged() -> None:
    before = snapshot()
    session = tools.Session(load_rules())
    try:
        undated = {"sex": None, "born_from": None, "born_to": None, "alive_on": None}
        holder = {"id": "x", "name": "holder", **undated, "died_from": "2010-06-01",
                  "died_to": "2010-06-01"}  # fmt: skip
        child = {"id": "y", "name": "child", **undated, "alive_on": "2011-01-01",
                 "died_from": None, "died_to": None}  # fmt: skip
        assert session.call("add_person", holder) == {"ok": True}
        assert session.call("add_person", child) == {"ok": True}
        assert session.call("add_child_link", {"child": "y", "parent": "x"}) == {"ok": True}
        owner = {"person": "x", "tract": "t", "tract_name": "t", "num": 1, "den": 1}
        assert session.call("set_first_owner", owner) == {"ok": True}
        settled = session.call("settle_all", {"deaths": ["x"]})
        assert [d["settled"] for d in settled["deaths"]] == [True], settled
        read = session.call("read_holdings", {"tract": "t", "as_of": "2011-01-01"})
        assert read["ok"] and [row["owner"] for row in read["owners"]] == ["y"], read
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
