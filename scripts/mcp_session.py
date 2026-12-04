"""Write docs/mcp-session.md: one MCP session against the committed store, run by the scripted
client in scripts/mcp_client.py with the README's server config. No model picks the calls.

    uv run python scripts/mcp_session.py            # run the session, write the page
    uv run python scripts/mcp_session.py --check    # run it again, exit 1 if the page differs

Exit 0 when the page is written or matches, 1 when it differs, 2 when the session itself fails
(a reply that isn't what the page says it shows, or a store that changed).
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, TextIO

from everyheir import store
from everyheir.cypher import query

REPO = Path(__file__).resolve().parent.parent
PAGE = REPO / "docs" / "mcp-session.md"
CLIENT = Path(__file__).with_name("mcp_client.py")
# Keys a read_cypher reply carries that change from run to run, or that only describe how the
# query ran. The page leaves them out and names them.
TIMING = ("_ms", "plan", "plan_cache", "stats", "notifications")
WRITE = "MATCH (p:Person {id: 'jc-reed'}) SET p.name = 'Someone else' RETURN p.name AS name"


class Failed(Exception):
    pass


class Tee:
    """Stands in for the server's stdin and keeps every line the client writes to it."""

    def __init__(self, stream: TextIO) -> None:
        self.stream = stream
        self.lines: list[str] = []

    def write(self, text: str) -> int:
        self.lines.append(text.rstrip("\n"))
        return self.stream.write(text)

    def flush(self) -> None:
        self.stream.flush()

    def close(self) -> None:
        self.stream.close()


def load_client() -> ModuleType:
    spec = importlib.util.spec_from_file_location("mcp_client", CLIENT)
    if spec is None or spec.loader is None:
        raise Failed(f"can't load {CLIENT.name}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def fence(language: str, body: str) -> str:
    return f"```{language}\n{body}\n```"


def pretty(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


def parsed(reply: dict[str, Any]) -> tuple[dict[str, Any], Any]:
    """The reply with content[0].text left as a marker, and that text parsed from JSON."""
    result = reply.get("result", reply)
    content = result["content"]
    if len(content) != 1 or content[0]["type"] != "text":
        raise Failed(f"expected one text item, got {content!r}")
    body = json.loads(content[0]["text"])
    shown = json.loads(json.dumps(reply))
    target = shown.get("result", shown)
    target["content"][0]["text"] = "<the JSON below>"
    return shown, body


def is_timing(key: str) -> bool:
    return any(key == t or (t.startswith("_") and key.endswith(t)) for t in TIMING)


def session() -> str:
    """Run the session and return the page."""
    module = load_client()
    store_file = REPO / "data" / "every-heir.rl"
    if not store_file.is_file():
        raise Failed(store.missing(store_file, REPO))
    before = hashlib.sha256(store_file.read_bytes()).hexdigest()
    holdings = query("holdings")
    client: Any = module.Session(module.readme_server())
    tee = Tee(client.process.stdin)
    client.process.stdin = tee
    steps: list[str] = []
    try:
        hello = client.send(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "every-heir-docs", "version": "0"},
            },
        )
        if hello["result"]["serverInfo"] != {"name": "relate-mcp", "version": "1.5.0"}:
            raise Failed(f"server {hello['result']['serverInfo']!r}")
        steps.append(
            "## 1. Initialize\n\n"
            + fence("json", pretty(json.loads(tee.lines[-1])))
            + "\n\nReply:\n\n"
            + fence("json", pretty(hello))
        )

        client.notify("notifications/initialized")
        steps.append(
            "## 2. Say the client is ready\n\nA notification, so the server sends no reply.\n\n"
            + fence("json", pretty(json.loads(tee.lines[-1])))
        )

        tools = client.send("tools/list")
        names = sorted(t["name"] for t in tools["result"]["tools"])
        if names != ["get_schema", "read_cypher"]:
            raise Failed(f"tools {names!r}")
        steps.append(
            "## 3. List the tools\n\n"
            + fence("json", pretty(json.loads(tee.lines[-1])))
            + "\n\nReply: two tools, both marked read-only.\n\n"
            + fence("json", pretty(tools))
        )

        schema = client.send("tools/call", {"name": "get_schema", "arguments": {}})
        shown, body = parsed(schema)
        steps.append(
            "## 4. Read the schema\n\n"
            + fence("json", pretty(json.loads(tee.lines[-1])))
            + "\n\nReply:\n\n"
            + fence("json", pretty(shown))
            + "\n\nThe text, parsed:\n\n"
            + fence("json", pretty(body))
        )

        held = client.read(holdings, {"tract": "reed-premises", "as_of": "1920-12-31"})
        if held.get("isError"):
            raise Failed(f"holdings refused: {held!r}")
        request = json.loads(tee.lines[-1])
        if request["params"]["arguments"]["statement"] != holdings:
            raise Failed("the statement sent is not cypher/holdings.cypher")
        request["params"]["arguments"]["statement"] = "<cypher/holdings.cypher, above>"
        shown, body = parsed({"result": held})
        left_out = sorted(k for k in body if is_timing(k))
        kept = {k: v for k, v in body.items() if k not in left_out}
        owners = {r["owner"]: (r["num"], r["den"], r["paths"]) for r in kept["rows"]}
        if owners.get("jc-reed") != ("5", "8", 2) or kept["error"] is not None:
            raise Failed(f"J. C. Reed's row is {owners.get('jc-reed')!r}")
        steps.append(
            "## 5. Ask who owns the Reed land on 1920-12-31\n\n"
            "The statement is `cypher/holdings.cypher`, the same file the CLI and the apps run:\n\n"
            + fence("cypher", holdings)
            + "\n\nThe request, with that statement's string shown as a marker:\n\n"
            + fence("json", pretty(request))
            + "\n\nReply:\n\n"
            + fence("json", pretty(shown["result"]))
            + "\n\nThe text, parsed. J. C. Reed holds 5/8 through 2 paths. Left out here because"
            " they change from run to run or only describe how the query ran: "
            + ", ".join(f"`{k}`" for k in left_out)
            + ".\n\n"
            + fence("json", pretty(kept))
        )

        refused = client.read(WRITE)
        if refused.get("isError") is not True:
            raise Failed(f"the write was not refused: {refused!r}")
        steps.append(
            "## 6. Try to write\n\n"
            + fence("json", pretty(json.loads(tee.lines[-1])))
            + "\n\nReply: refused, because `read_cypher` rejects write statements. The server also"
            " opened the store read-only, as its log says.\n\n" + fence("json", pretty(refused))
        )
    finally:
        log: str = client.close()
    if "opened the store read-only" not in log:
        raise Failed("the server did not say it opened the store read-only")
    if hashlib.sha256(store_file.read_bytes()).hexdigest() != before:
        raise Failed("the store's bytes changed during the session")
    config = pretty({"mcpServers": {"every-heir": module.readme_server()}})
    head = (
        "# An MCP session against the committed store\n\n"
        "Scripted client, no model. `scripts/mcp_session.py` sends each request below, in this"
        " order, to the server config the README prints. The client is the `Session` class in"
        " `scripts/mcp_client.py`. No language model chooses the calls.\n\n"
        + fence("json", config)
        + "\n\nEach request is the line the client wrote to the server's stdin, shown indented."
        " Each tool reply's `content[0].text` is a JSON string, so the page shows it parsed"
        " under the reply. The script also checks that the store's SHA-256 is the same before and"
        " after the session.\n\n"
        "To run it again and compare with this page:\n\n"
        + fence("bash", "uv run python scripts/mcp_session.py --check")
    )
    return "\n\n".join([head, *steps]) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0] if __doc__ else None)
    parser.add_argument("--check", action="store_true", help="exit 1 if the page differs")
    parser.add_argument("--path", type=Path, default=PAGE, help="the page (default docs/)")
    args = parser.parse_args(argv)
    try:
        page = session()
    except (Failed, store.StoreError, KeyError, ValueError, OSError) as error:
        print(f"mcp_session: the session failed: {error}", file=sys.stderr)
        return 2
    path: Path = args.path
    if not args.check:
        path.write_text(page, encoding="utf-8")
        print(f"mcp_session: wrote {path.name}")
        return 0
    have = path.read_text(encoding="utf-8") if path.is_file() else ""
    if have == page:
        print(f"mcp_session: {path} matches a fresh session")
        return 0
    diff = difflib.unified_diff(
        have.splitlines(), page.splitlines(), str(path), "a fresh session", lineterm="", n=1
    )
    print("\n".join(list(diff)[:60]))
    print(f"mcp_session: {path} differs from a fresh session", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
