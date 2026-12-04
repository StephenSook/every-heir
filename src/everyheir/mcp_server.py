"""Serve the model test's family entry tools over MCP stdio."""

from __future__ import annotations

import json
import math
import sys
from datetime import date
from importlib.metadata import version
from pathlib import Path
from typing import Any, Never

from everyheir.modeltest.tools import TOOLS, Session
from everyheir.rules import REPO_ROOT, load_rules

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
METHODS = {"initialize", "ping", "tools/list", "tools/call"}
SCHEMAS = {tool["name"]: tool["input_schema"] for tool in TOOLS}
JSON_TYPES = {str: "string", int: "integer", type(None): "null", list: "array"}


def _matches_schema(value: Any, schema: dict[str, Any]) -> bool:
    if "anyOf" in schema:
        return any(_matches_schema(value, option) for option in schema["anyOf"])
    allowed = schema["type"]
    if isinstance(allowed, str):
        allowed = [allowed]
    if JSON_TYPES.get(type(value)) not in allowed:
        return False
    if "enum" in schema and value not in schema["enum"]:
        return False
    if isinstance(value, list):
        return all(_matches_schema(item, schema["items"]) for item in value)
    return True


def _argument_problem(arguments: Any, schema: dict[str, Any]) -> str | None:
    if not isinstance(arguments, dict):
        return "The tool needs a JSON object for its arguments."
    if missing := sorted(set(schema["required"]) - arguments.keys()):
        return f"The tool needs these fields ({', '.join(missing)})."
    properties = schema["properties"]
    extra = arguments.keys() - properties.keys()
    if extra and not schema["additionalProperties"]:
        return f"The call has extra fields ({', '.join(map(repr, sorted(extra)))})."
    for name, field in properties.items():
        if name in arguments and not _matches_schema(arguments[name], field):
            return f"The value for {name!r} must match the tool schema."
    return None


def _tool_result(reply: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(reply)}], "isError": "refused" in reply}


def _refusal(code: str, reason: str, fix: str) -> dict[str, Any]:
    return _tool_result({"refused": [{"code": code, "reason": reason, "fix": fix}]})


def _label_entered(
    session: Session, name: str, arguments: dict[str, Any], reply: dict[str, Any]
) -> dict[str, Any]:
    """Mark an election entered through record_election, which no source quote backs, in its
    reply and in every reply that rests on it. The tools stay as the model test registered them;
    this door adds the label."""
    if name == "read_holdings" and session.graph is not None:
        try:
            as_of = date.fromisoformat(str(arguments.get("as_of")))
        except ValueError:
            return reply
        if "refused" in reply:
            labels = session.entered_in_stops(as_of)
        else:
            labels = session.entered_in_read(reply["tract"], as_of)
        return {**reply, "entered_by_caller": labels} if labels else reply
    if "refused" in reply:
        return reply
    if name == "record_election":
        return {**reply, "entered_by_caller": session.entered(arguments["decedent"])}
    if name == "settle_all":
        # Each entry with its own outcome: a listed death can repeat, and a repeat is refused.
        deaths = [
            {**death, "entered_by_caller": [label]}
            if (label := session.entered_for(outcome))
            else death
            for death, outcome in zip(reply["deaths"], session.outcomes, strict=True)
        ]
        return {**reply, "deaths": deaths}
    return reply


def _call_tool(session: Session, name: str, arguments: Any) -> dict[str, Any]:
    try:
        schema = SCHEMAS.get(name)
        if schema is not None and (problem := _argument_problem(arguments, schema)) is not None:
            return _refusal("bad_arguments", problem, "Use the tool schema from tools/list.")
        return _tool_result(_label_entered(session, name, arguments, session.call(name, arguments)))
    except Exception as error:
        return _refusal(
            "tool_error",
            f"The tool raised {type(error).__name__}.",
            "Start a new connection and enter the facts again.",
        )


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _handle_request(request: Any, session: Session) -> dict[str, Any] | None:
    if not isinstance(request, dict):
        return _error(None, -32600, "The request is invalid.")
    request_id = request.get("id")
    method = request.get("method")
    if (
        request.get("jsonrpc") != "2.0"
        or not isinstance(method, str)
        or type(request_id) not in (str, int, float, type(None))
        or (isinstance(request_id, float) and not math.isfinite(request_id))
    ):
        return _error(None, -32600, "The request is invalid.")
    if "id" not in request:
        return None

    if method not in METHODS:
        return _error(request_id, -32601, "The method is unknown.")
    params = request.get("params", {})
    if not isinstance(params, dict):
        return _error(request_id, -32602, "The method needs named parameters.")

    if method == "initialize":
        requested = params.get("protocolVersion", PROTOCOL_VERSIONS[0])
        if not isinstance(requested, str):
            return _error(request_id, -32602, "The protocol version must be a string.")
        protocol = requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
        result: dict[str, Any] = {
            "protocolVersion": protocol,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "every-heir", "version": version("everyheir")},
            "instructions": "Georgia only, not legal advice",
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {
            "tools": [
                {
                    "name": tool["name"],
                    "description": tool["description"],
                    "inputSchema": tool["input_schema"],
                }
                for tool in TOOLS
            ]
        }
    else:
        name = params.get("name")
        if not isinstance(name, str):
            return _error(request_id, -32602, "The tool name must be a string.")
        result = _call_tool(session, name, params.get("arguments", {}))
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _reject_constant(constant: str) -> Never:
    raise ValueError(constant)


def serve(root: Path = REPO_ROOT) -> int:
    """Run one session until the client closes stdin."""
    session = Session(load_rules(root))
    try:
        for line in sys.stdin.buffer:
            response: dict[str, Any] | None
            try:
                request = json.loads(line.decode("utf-8"), parse_constant=_reject_constant)
            except (ValueError, RecursionError):
                response = _error(None, -32700, "The line must be valid JSON.")
            else:
                response = _handle_request(request, session)
            if response is not None:
                sys.stdout.buffer.write((json.dumps(response) + "\n").encode("utf-8"))
                sys.stdout.buffer.flush()
    finally:
        session.close()
    return 0
