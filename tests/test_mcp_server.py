"""Exercise the family entry server through its stdio pipes."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path
from select import select
from typing import Any

import pytest

from everyheir import mcp_server

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = 15


class Client:
    def __init__(self, process: subprocess.Popen[str]) -> None:
        assert process.stdin is not None and process.stdout is not None
        self.stdin = process.stdin
        self.stdout = process.stdout
        self.next_id = 0

    def send(self, line: str) -> None:
        self.stdin.write(line + "\n")
        self.stdin.flush()

    def receive(self) -> dict[str, Any]:
        ready, _, _ = select([self.stdout], [], [], TIMEOUT)
        assert ready, "The MCP server did not send a reply in time."
        line = self.stdout.readline()
        assert line, "The MCP server closed stdout before sending a reply."
        reply: dict[str, Any] = json.loads(line)
        assert reply["jsonrpc"] == "2.0", reply
        return reply

    def request(self, method: str, params: Any = None) -> dict[str, Any]:
        self.next_id += 1
        message: dict[str, Any] = {"jsonrpc": "2.0", "id": self.next_id, "method": method}
        if params is not None:
            message["params"] = params
        self.send(json.dumps(message))
        reply = self.receive()
        assert reply["id"] == self.next_id, reply
        return reply

    def notify(self, method: str) -> None:
        self.send(json.dumps({"jsonrpc": "2.0", "method": method}))

    def initialize(self, requested: str = "2025-06-18") -> dict[str, Any]:
        result: dict[str, Any] = self.request(
            "initialize",
            {
                "protocolVersion": requested,
                "capabilities": {},
                "clientInfo": {"name": "test-client", "version": "1"},
            },
        )["result"]
        self.notify("notifications/initialized")
        return result

    def call(self, name: str, arguments: Any) -> tuple[dict[str, Any], bool]:
        result = self.request("tools/call", {"name": name, "arguments": arguments})["result"]
        [item] = result["content"]
        assert item["type"] == "text", item
        reply: dict[str, Any] = json.loads(item["text"])
        return reply, result["isError"]


@contextmanager
def start_server(*python_args: str) -> Iterator[Client]:
    with subprocess.Popen(
        [sys.executable, *(python_args or ("-m", "everyheir.cli", "mcp"))],
        cwd=ROOT,
        env=os.environ | {"DO_NOT_TRACK": "1"},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        encoding="utf-8",
    ) as process:
        client = Client(process)
        assert process.stderr is not None
        try:
            yield client
            client.stdin.close()
            assert process.wait(timeout=TIMEOUT) == 0, process.stderr.read()
            assert client.stdout.read() == ""
        except BaseException as error:
            process.kill()
            process.wait(timeout=TIMEOUT)
            error.add_note(process.stderr.read())
            raise


def store_hashes() -> dict[Path, str]:
    return {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (ROOT / "data").rglob("*.rl")
    }


@pytest.fixture(scope="module", autouse=True)
def stores_stay_unchanged() -> Iterator[None]:
    before = store_hashes()
    assert before, "Expected committed Relate stores under data/."
    yield
    assert store_hashes() == before


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        ("2025-06-18", "2025-06-18"),
        ("2025-03-26", "2025-03-26"),
        ("2024-11-05", "2024-11-05"),
        ("2099-01-01", "2025-06-18"),
    ],
)
def test_mcp_initialize(requested: str, expected: str) -> None:
    with start_server() as client:
        assert client.initialize(requested) == {
            "protocolVersion": expected,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "every-heir", "version": version("everyheir")},
            "instructions": "Georgia only, not legal advice. "
            + mcp_server.WORKFLOW_NOTICE
            + " "
            + mcp_server.DATA_NOTICE
            + " "
            + mcp_server.ENTRY_NOTICE,
        }


def test_mcp_lists_registered_tools() -> None:
    registered = json.loads((ROOT / "eval/prompts/arm-b-tools.json").read_text(encoding="utf-8"))
    with start_server() as client:
        client.initialize()
        assert client.request("tools/list")["result"] == {
            "tools": [
                {
                    "name": tool["name"],
                    "description": tool["description"],
                    "inputSchema": tool["input_schema"],
                }
                for tool in registered
            ]
        }


def without_entered_labels(reply: Any) -> tuple[Any, int]:
    """The reply with the entered-election labels taken out, and how many there were. The
    labels came after these runs were recorded; everything else must match."""
    if not isinstance(reply, dict):
        return reply, 0
    out = {k: v for k, v in reply.items() if k != "entered_by_caller"}
    count = int("entered_by_caller" in reply and reply["entered_by_caller"] is not None)
    if isinstance(out.get("deaths"), list):
        deaths = []
        for death in out["deaths"]:
            count += "entered_by_caller" in death
            deaths.append({k: v for k, v in death.items() if k != "entered_by_caller"})
        out["deaths"] = deaths
    return out, count


def test_mcp_replays_all_arm_b_runs() -> None:
    path = ROOT / "eval/records/2026-12-02-full/runs.json"
    runs = [run for run in json.loads(path.read_text(encoding="utf-8")) if run["arm"] == "B"]
    assert runs
    labelled = 0
    for run in runs:
        assert run["output"]
        entered = {
            c["input"]["decedent"]
            for c in run["output"]
            if c["tool"] == "record_election" and "refused" not in c["reply"]
        }
        with start_server() as client:
            client.initialize()
            for index, call in enumerate(run["output"], start=1):
                reply, is_error = client.call(call["tool"], call["input"])
                context = (run["family"], run["run"], index, call["tool"])
                bare, count = without_entered_labels(reply)
                assert bare == call["reply"], context
                assert is_error is ("refused" in call["reply"]), context
                if call["tool"] == "settle_all":
                    # A label only on a death whose election the caller entered (and only where
                    # it decided the outcome, which tests/test_entered_election_label.py checks).
                    deaths = {d["person"] for d in reply["deaths"] if "entered_by_caller" in d}
                    assert deaths <= entered, context
                labelled += count
    assert labelled > 0


def test_mcp_survives_an_array_then_bad_json_then_lists_the_tools() -> None:
    """A JSON array (empty, then a one-item batch), then a line that isn't JSON, each gets one
    error with a null id, and the same session still answers tools/list in full."""
    with start_server() as client:
        client.initialize()
        batch = json.dumps([{"jsonrpc": "2.0", "id": 1, "method": "ping"}])
        for line, code in (("[]", -32600), (batch, -32600), ("{not json", -32700)):
            client.send(line)
            reply = client.receive()
            assert reply["id"] is None and reply["error"]["code"] == code, (line, reply)
        names = [tool["name"] for tool in client.request("tools/list")["result"]["tools"]]
        assert names == list(mcp_server.SCHEMAS)


def test_mcp_handles_errors_and_notifications() -> None:
    with start_server() as client:
        client.initialize()
        client.notify("notifications/other")
        for line in ("not JSON", "NaN"):
            client.send(line)
            reply = client.receive()
            assert reply["id"] is None and reply["error"]["code"] == -32700
        client.send("[]")
        reply = client.receive()
        assert reply["id"] is None and reply["error"]["code"] == -32600
        assert client.request("ping")["result"] == {}
        assert client.request("unknown/method")["error"]["code"] == -32601
        assert client.request("tools/call", {"name": 42})["error"]["code"] == -32602

        person = {
            "id": "person",
            "name": "Test Person",
            "sex": None,
            "born_from": None,
            "born_to": None,
            "died_from": None,
            "died_to": None,
            "alive_on": None,
        }
        bad_calls = [
            ("read_holdings", {"tract": "tract"}),
            ("add_marriage", {"a": "a", "b": "b", "extra": True}),
            ("add_child_link", {"child": 1, "parent": "parent"}),
            ("add_person", {**person, "sex": "X"}),
            ("add_person", {**person, "born_from": 1900}),
            (
                "set_first_owner",
                {"person": "person", "tract": "t", "tract_name": "T", "num": True, "den": 1},
            ),
            ("settle_all", {"deaths": [None]}),
            ("settle_all", []),
        ]
        for name, arguments in bad_calls:
            reply, is_error = client.call(name, arguments)
            assert is_error is True, reply
            [refusal] = reply["refused"]
            assert refusal["code"] == "bad_arguments", refusal
            assert refusal["reason"] and refusal["fix"]

        reply, is_error = client.call("unknown_tool_name", {})
        assert is_error is True
        assert reply["refused"][0]["code"] == "unknown_tool"
        assert client.call("add_person", person) == ({"ok": True}, False)
        assert client.request("ping")["result"] == {}


def test_mcp_survives_an_unexpected_tool_exception() -> None:
    script = """
from unittest.mock import patch

from everyheir.cli import main

with patch('everyheir.modeltest.tools.Session.call', side_effect=RuntimeError):
    raise SystemExit(main(['mcp']))
"""
    with start_server("-c", script) as client:
        client.initialize()
        reply, is_error = client.call("settle_all", {"deaths": []})
        assert is_error is True
        assert "RuntimeError" in reply["refused"][0]["reason"]
        assert client.request("ping")["result"] == {}


def test_the_instructions_say_which_tool_to_call_first_and_what_to_tell_on_a_refusal() -> None:
    """A client that reads only the instructions learns the order (facts, then settle_all once,
    then read_holdings), the question to ask before each child link, where a refused death shows
    in settle_all's reply, and to name the missing fact."""
    assert mcp_server.WORKFLOW_NOTICE == (
        "To work out shares, enter the facts first: add_person for each person. Before each child"
        " link, ask whether the child is a birth child able to inherit from that parent: not"
        " adopted out, not born outside the marriage without proof, not the parent's killer. On a"
        " yes, call add_child_link. On a no, leave that link out and say no share passes to the"
        " child through that parent. If the person doesn't know, stop and say the link is"
        " unconfirmed. Then"
        " add_marriage for each marriage, record_election where the record states an election,"
        " and set_first_owner for each original share. Then call settle_all once, with every"
        " death in the order they died, and read_holdings for a tract and a date. A death"
        " settle_all refuses is listed in its reply's deaths with a refused list, though the"
        " reply is ok: tell the person the missing fact each refused reason names, and give no"
        " share for that death."
    )
    # The question is the one docs/family-format.md asks before every child link.
    asked = (ROOT / "docs/family-format.md").read_text(encoding="utf-8")
    assert (
        "not adopted out, not born outside the marriage without proof, not the parent's killer"
        in asked
    )
    assert (
        "not adopted out, not born outside the marriage without proof, not the parent's killer"
        in (mcp_server.WORKFLOW_NOTICE)
    )
    with start_server() as client:
        said = client.initialize()["instructions"]
        listed = {tool["name"] for tool in client.request("tools/list")["result"]["tools"]}
    named = set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", mcp_server.WORKFLOW_NOTICE))
    assert named == listed, (named, listed)
    order = ["add_person", "set_first_owner", "settle_all", "read_holdings"]
    assert [said.index(name) for name in order] == sorted(said.index(name) for name in order)


def test_read_holdings_refuses_a_tract_no_first_owner_holds() -> None:
    """An unknown tract once read back as owned by nobody, which a caller could take as an
    answer. It's refused by name, and a tract that was entered still reads."""
    person = {
        "id": "owner",
        "name": "Owner",
        "sex": None,
        "born_from": None,
        "born_to": None,
        "died_from": None,
        "died_to": None,
        "alive_on": "1900-01-01",
    }
    owner = {"person": "owner", "tract": "t1", "tract_name": "Tract", "num": 1, "den": 1}
    with start_server() as client:
        client.initialize()
        assert client.call("add_person", person) == ({"ok": True}, False)
        assert client.call("set_first_owner", owner) == ({"ok": True}, False)
        # Before settle_all the session's own refusal comes first, whatever the tract.
        early, is_error = client.call("read_holdings", {"tract": "t2", "as_of": "1900-01-01"})
        assert is_error is True and [r["code"] for r in early["refused"]] == ["settle_first"]
        assert client.call("settle_all", {"deaths": []})[1] is False
        reply, is_error = client.call("read_holdings", {"tract": "t1", "as_of": "1900-01-01"})
        assert is_error is False and [o["owner"] for o in reply["owners"]] == ["owner"], reply
        reply, is_error = client.call("read_holdings", {"tract": "t2", "as_of": "1900-01-01"})
        assert is_error is True
        [refusal] = reply["refused"]
        reason, fix = mcp_server.ENTRY_CODES["unknown_tract"]
        assert refusal == {"code": "unknown_tract", "reason": reason, "fix": fix}
