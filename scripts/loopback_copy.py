"""Copy the graph with `relate pull` and `relate push` over loopback HTTP, with no Neo4j server.

`relate serve --http` speaks the HTTP Query API v2 that pull and push use, so the round trip runs
on this machine:

1. A copy of data/every-heir.rl is served read-only on 127.0.0.1.
2. `relate pull` copies its passed-to subgraph (every share that passed at a death) into a new
   store.
3. A second, empty store is served writable on 127.0.0.1. `relate push --dry-run` prints the plan
   and sends nothing: the target still holds no nodes.
4. `relate push` copies the pulled store into it, and J. C. Reed's share from J. J. Reed is read
   back and compared with data/export/reed-v-norman.json.

It pushes the pulled store, not the committed one: Relate 1.5.0's push stops on the ontology's
relationship endpoint constraints, which have no properties list. Both servers use `--auth none`,
which is safe only because they listen on 127.0.0.1, and both are stopped before it exits. The
committed store is only copied, never served or opened.

    uv run python scripts/loopback_copy.py

It prints one line per step, then "loopback copy: PASS", or the step that failed and exit 1.
Needs the relate CLI 1.5.0.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data" / "every-heir.rl"
EXPORT = ROOT / "data" / "export" / "reed-v-norman.json"
SUBGRAPH = "MATCH (p:Person)-[r:PASSED_TO]->(h:Person) RETURN p, r, h"
# The local servers check no credentials; pull and push still want the variables set.
ENV = {
    **os.environ,
    "DO_NOT_TRACK": "1",
    "NEO4J_USERNAME": "none",
    "NEO4J_PASSWORD": "none",
}


class LoopbackError(RuntimeError):
    """A step of the round trip failed."""


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


def _wait(url: str, server: subprocess.Popen[str]) -> None:
    for _ in range(80):
        if server.poll() is not None:
            raise LoopbackError(
                f"relate serve stopped: {server.stdout.read() if server.stdout else ''}"
            )
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except OSError:
            time.sleep(0.25)
    raise LoopbackError(f"relate serve never answered on {url}")


@contextmanager
def served(store: Path, *, read_only: bool) -> Iterator[str]:
    """Serve a store's HTTP Query API on 127.0.0.1 and yield its URL; stop it afterwards."""
    port = free_port()
    command = ["relate", "serve", "--database", str(store), "--host", "127.0.0.1"]
    command += ["--http", str(port), "--auth", "none"]
    if read_only:
        command.append("--read-only")
    server = subprocess.Popen(
        command, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    url = f"http://127.0.0.1:{port}"
    try:
        _wait(f"{url}/", server)
        yield url
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=10)


def pull(url: str, dest: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["relate", "pull", "--query", SUBGRAPH, "--database", str(dest)],
        env={**ENV, "NEO4J_URI": url},
        capture_output=True,
        text=True,
        timeout=120,
    )


def push(url: str, source: Path, *, dry_run: bool) -> subprocess.CompletedProcess[str]:
    command = ["relate", "push", "--to", url, "--database", str(source)]
    if dry_run:
        command.append("--dry-run")
    return subprocess.run(command, env=ENV, capture_output=True, text=True, timeout=120)


def read(url: str, statement: str) -> list[list[Any]]:
    """The rows a statement returns from a served store."""
    request = urllib.request.Request(
        f"{url}/db/neo4j/query/v2",
        data=json.dumps({"statement": statement}).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        rows: list[list[Any]] = json.load(response)["data"]["values"]
        return rows


def _ran(step: str, done: subprocess.CompletedProcess[str]) -> None:
    if done.returncode != 0:
        raise LoopbackError(
            f"{step} exited {done.returncode}: {(done.stderr or done.stdout)[-400:]}"
        )


def _subgraph(url: str) -> tuple[int, int]:
    """The people on either end of a PASSED_TO relationship, and those relationships."""
    nodes = read(url, "MATCH (p:Person) WHERE EXISTS { (p)-[:PASSED_TO]-() } RETURN count(p)")
    return int(nodes[0][0]), _counts(url)[1]


def _counts(url: str) -> tuple[int, int]:
    """Every node a store holds, and its PASSED_TO relationships."""
    nodes = read(url, "MATCH (n) RETURN count(n)")[0][0]
    rels = read(url, "MATCH ()-[r:PASSED_TO]->() RETURN count(r)")[0][0]
    return int(nodes), int(rels)


def _reed_share() -> str:
    """J. C. Reed's share from J. J. Reed's death, as the export records it."""
    doc = json.loads(EXPORT.read_text(encoding="utf-8"))
    death = next(d for d in doc["deaths"] if d["person"] == "jj-reed")
    share = next(s for s in death["shares"] if s["heir"] == "jc-reed")
    return f"{share['num']}/{share['den']}"


def round_trip(work: Path) -> list[str]:
    copy, pulled, target = work / "copy.rl", work / "pulled.rl", work / "target.rl"
    shutil.copy(STORE, copy)
    lines = []
    with served(copy, read_only=True) as url:
        _ran("relate pull", pull(url, pulled))
        nodes, rels = _subgraph(url)
    with served(pulled, read_only=True) as url:
        got = _counts(url)
    if got != (nodes, rels):
        raise LoopbackError(f"pulled {got}, but the copy holds {nodes} nodes and {rels} PASSED_TO")
    lines.append(f"pulled {nodes} nodes and {rels} PASSED_TO relationships from the read-only copy")
    with served(target, read_only=False) as url:
        _ran("relate push --dry-run", push(url, pulled, dry_run=True))
        held = _counts(url)[0]
        if held != 0:
            raise LoopbackError(f"the dry run left {held} nodes in the target")
        lines.append(f"dry run: nothing sent, the target still holds {held} nodes")
        _ran("relate push", push(url, pulled, dry_run=False))
        if _counts(url) != (nodes, rels):
            raise LoopbackError(f"the target holds {_counts(url)} after the push")
        lines.append(f"pushed {nodes} nodes and {rels} PASSED_TO relationships into the target")
        rows = read(
            url,
            "MATCH (:Person {id: 'jj-reed'})-[r:PASSED_TO]->(:Person {id: 'jc-reed'}) "
            "RETURN toString(r.num) + '/' + toString(r.den)",
        )
    share = _reed_share()
    if rows != [[share]]:
        raise LoopbackError(f"J. C. Reed's share in the target is {rows}, not {share}")
    lines.append(f"J. C. Reed got {share} from J. J. Reed in the target, as in the store")
    return lines


def main(argv: list[str]) -> int:
    if argv:
        print("usage: loopback_copy.py (it takes no arguments)", file=sys.stderr)
        return 2
    if shutil.which("relate") is None:
        print("loopback copy: the relate CLI 1.5.0 is needed: run bash scripts/install-relate.sh")
        return 1
    try:
        with tempfile.TemporaryDirectory() as work:
            for line in round_trip(Path(work)):
                print(line)
    except LoopbackError as error:
        print(f"FAIL {error}")
        print("loopback copy: FAIL")
        return 1
    print("loopback copy: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
