"""Check the README's read-only Bolt server on the committed store."""

from __future__ import annotations

import base64
import hashlib
import os
import re
import shlex
import socket
import subprocess
import time
from pathlib import Path

from everyheir import store
from everyheir.rules import REPO_ROOT

BROWSER_ORIGIN = "https://browser.neo4j.io"
QUERY = "MATCH p = (:Person)-[:PASSED_TO]->(:Person {id: 'jc-reed'}) RETURN p"
LOOPBACK = "127.0.0.1"
BOLT_HANDSHAKE = bytes.fromhex("60 60 B0 17  00 08 08 05  00 00 00 00  00 00 00 00  00 00 00 00")


def data_hashes() -> dict[Path, str]:
    data = REPO_ROOT / "data"
    return {
        path.relative_to(data): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in data.rglob("*")
        if path.is_file()
    }


def wait_for_bolt(server: subprocess.Popen[str], port: int) -> socket.socket:
    deadline = time.monotonic() + 10
    while (remaining := deadline - time.monotonic()) > 0:
        assert server.poll() is None, f"relate serve exited with {server.returncode}"
        try:
            return socket.create_connection((LOOPBACK, port), timeout=min(0.25, remaining))
        except ConnectionRefusedError:
            time.sleep(min(0.05, remaining))
    raise AssertionError(f"relate serve did not listen on {LOOPBACK}:{port} within 10 seconds")


def websocket_status(port: int, origin: str) -> bytes:
    request = (
        "GET / HTTP/1.1\r\n"
        f"Host: {LOOPBACK}:{port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode('ascii')}\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        f"Origin: {origin}\r\n\r\n"
    )
    with socket.create_connection((LOOPBACK, port), timeout=5) as connection:
        connection.sendall(request.encode("ascii"))
        with connection.makefile("rb") as response:
            return response.readline(4096)


def test_the_readme_command_serves_bolt_read_only() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.partition("\n### Ask the store yourself\n")[2]
    section = section.partition("\n### Rebuild the data\n")[0]
    fences = re.findall(r"^```([^\n]*)\n(.*?)^```$", section, re.MULTILINE | re.DOTALL)
    commands = [body.splitlines() for language, body in fences if language == "bash"]
    bolt_commands = [line for block in commands for line in block if "--bolt 7687" in line]
    assert len(bolt_commands) == 1, "The README must have one fenced Bolt command"
    assert [bolt_commands[0]] in commands, "The Bolt command must have its own bash fence"
    assert [body for language, body in fences if language == "cypher"] == [QUERY + "\n"]

    args = shlex.split(bolt_commands[0])
    assert args[:3] == ["DO_NOT_TRACK=1", "relate", "serve"]
    for option, value in (
        ("--database", ":memory:"),
        ("--load", "data/every-heir.rl"),
        ("--bolt", "7687"),
        ("--auth", "none"),
        ("--ws-allow-origin", BROWSER_ORIGIN),
    ):
        assert args.count(option) == 1, option
        index = args.index(option)
        assert args[index + 1 : index + 2] == [value]
    assert not any(arg == "--host" or arg.startswith("--host=") for arg in args)

    with socket.socket() as listener:
        listener.bind((LOOPBACK, 0))
        port = int(listener.getsockname()[1])
    args[args.index("--bolt") + 1] = str(port)
    env = os.environ.copy()
    env.pop("RELATE_PREVIEW", None)
    env["DO_NOT_TRACK"] = "1"

    before = data_hashes()
    assert Path("every-heir.rl") in before
    server = subprocess.Popen(
        [store.relate_cli(), *args[2:]],
        cwd=REPO_ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        with wait_for_bolt(server, port) as connection:
            connection.settimeout(5)
            connection.sendall(BOLT_HANDSHAKE)
            with connection.makefile("rb") as response:
                version = response.read(4)
        assert len(version) == 4 and version[-1] == 5, version.hex(" ")

        for origin, code in ((BROWSER_ORIGIN, b"101"), ("https://evil.example", b"403")):
            status = websocket_status(port, origin)
            assert status.split(maxsplit=2)[:2] == [b"HTTP/1.1", code], (origin, status)
    finally:
        server.terminate()
        try:
            _, stderr = server.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()
            _, stderr = server.communicate()
        assert data_hashes() == before
    assert "loaded the store into memory" in stderr, stderr
    assert "every write fails" in stderr, stderr
