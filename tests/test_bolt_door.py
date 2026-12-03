"""Check the README's read-only Bolt server on the committed store."""

from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

from everyheir import store
from everyheir.rules import REPO_ROOT

LOOPBACK = "127.0.0.1"
BOLT_HANDSHAKE = bytes.fromhex("60 60 B0 17  00 08 08 05  00 00 00 00  00 00 00 00  00 00 00 00")
WRITE_PROBE = """\
uv run --no-project --with neo4j==6.4.1 python - <<'PY'
from neo4j import GraphDatabase
from neo4j.exceptions import ClientError

try:
    with GraphDatabase.driver("bolt://localhost:7687", auth=None) as driver:
        driver.execute_query("MATCH (t:Tract {id: 'reed-premises'}) SET t.probe = 1 RETURN t.id")
except ClientError as error:
    print(error.message)
    raise SystemExit(1)
PY
"""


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


def run_driver(block: str, port: int, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-euo", "pipefail", "-c", block.replace("7687", str(port))],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def test_the_readme_command_serves_bolt_read_only() -> None:
    if shutil.which("uv") is None:
        if "CI" in os.environ:
            pytest.fail("uv is required to test the README's Bolt driver block in CI")
        pytest.skip("uv is required to run the README's Bolt driver block")

    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.partition("\n### Ask the store yourself\n")[2]
    section = section.partition("\n### Rebuild the data\n")[0]
    fences = re.findall(r"^```([^\n]*)\n(.*?)^```$", section, re.MULTILINE | re.DOTALL)
    bash_blocks = [body for language, body in fences if language == "bash"]
    bolt_commands = [
        line for block in bash_blocks for line in block.splitlines() if "--bolt 7687" in line
    ]
    assert len(bolt_commands) == 1, "The README must have one fenced Bolt command"
    assert bolt_commands[0] + "\n" in bash_blocks, "The Bolt command must have its own bash fence"

    driver_blocks = [block for block in bash_blocks if "neo4j==" in block]
    assert len(driver_blocks) == 1, "The README must have one fenced Neo4j driver block"
    after_driver = section.partition(driver_blocks[0])[2]
    expected = re.search(
        r"^It prints:\n\n```text\n(.*?)^```$", after_driver, re.MULTILINE | re.DOTALL
    )
    assert expected is not None, "The driver block must be followed by its expected output"

    args = shlex.split(bolt_commands[0])
    assert args[:3] == ["DO_NOT_TRACK=1", "relate", "serve"]
    for option, value in (
        ("--database", ":memory:"),
        ("--load", "data/every-heir.rl"),
        ("--bolt", "7687"),
        ("--auth", "none"),
    ):
        assert args.count(option) == 1, option
        index = args.index(option)
        assert args[index + 1 : index + 2] == [value]
    assert not {"--host", "--ws-allow-origin"}.intersection(arg.split("=", 1)[0] for arg in args)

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

        read = run_driver(driver_blocks[0], port, env)
        assert read.returncode == 0, f"{read.stdout}\n{read.stderr}"
        assert read.stdout == expected[1]

        write = run_driver(WRITE_PROBE, port, env)
        output = f"{write.stdout}\n{write.stderr}"
        assert write.returncode != 0, output
        assert "WriteOnReadOnlyAccessDatabase" in output, output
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
