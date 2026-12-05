"""Push the court store's data to a Neo4j or Aura instance, pull it back, and check the answers.

    bash scripts/aura_proof.sh CREDS_FILE

CREDS_FILE is the env file Aura gives you to download (NEO4J_URI, NEO4J_USERNAME,
NEO4J_PASSWORD, NEO4J_DATABASE), the format `relate push --to` and `relate pull --from` read.

Relate 1.5.0 can't push data/every-heir.rl as it is. Its graph type declares which labels each
relationship joins, and push stops on those constraints (relatedb/relate#1332). So the script
first copies the store with `relate pull` from a read-only `relate serve` on 127.0.0.1. Pull
skips the 16 endpoint constraints and the full-text index, and the copy has the same nodes,
relationships and properties: the same data, without the graph type. Then it:

1. dry-runs the push of that copy, then pushes it,
2. pulls the instance back into a fresh store,
3. checks the pulled store has the committed store's node and relationship counts, and that the
   holdings query on it returns the committed store's rows, with J. C. Reed's FACTS values
   (reed.two_line_share, reed.two_line_paths, reed.owners).

Push sends Query API v1.2 requests, which Neo4j answers only from 2026.09 on; an older server
says HTTP 415. Then the script says so, with the version the server reports, and proves the other
direction: it pulls whatever the instance holds and runs the same checks. For that, load
scripts/aura_seed.cypher into the instance first (the Aura Query tool takes the whole file). The
first line of the result names the direction that passed: "push and pull" or "pull only".

It exits 1 on any difference. Every line it prints or logs goes through redact(), which hides
the password, the username (unless it's neo4j) and the instance host. The temp copies are
deleted at the end; the instance keeps the pushed graph.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data" / "every-heir.rl"
HOLDINGS = ROOT / "cypher" / "holdings.cypher"
FACTS = ROOT / "facts" / "FACTS.json"
TRACT = "reed-premises"
AS_OF = "1923-01-27"  # the date FACTS reads the Reed holdings on
PULL = "MATCH (n) RETURN n; MATCH (a)-[r]->(b) RETURN a, r, b"
CLAIM = "the same data, without the graph type"
ISSUE = "relatedb/relate#1332"
AURA = ".databases.neo4j.io"


class Mismatch(Exception):
    """The pulled data or its answers differ from the committed store's."""


def read_creds(path: Path) -> dict[str, str]:
    """KEY=VALUE lines, as Aura writes them. Comments and blank lines are skipped."""
    found: dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        found[key.strip()] = value
    return found


def redactor(creds: dict[str, str]) -> Callable[[str], str]:
    """A function that hides each credential value in a piece of text."""
    pairs: list[tuple[str, str]] = []
    host = urlsplit(creds.get("NEO4J_URI", "")).hostname or ""
    if host.endswith(AURA):
        pairs.append((host, f"<instance>{AURA}"))
        pairs.append((host.removesuffix(AURA), "<instance>"))
    elif host:
        pairs.append((host, "<host>"))
    if creds.get("AURA_INSTANCEID"):
        pairs.append((creds["AURA_INSTANCEID"], "<instance>"))
    if creds.get("NEO4J_PASSWORD"):
        pairs.append((creds["NEO4J_PASSWORD"], "<password>"))
    if creds.get("NEO4J_USERNAME", "neo4j") not in ("neo4j", "none", ""):
        pairs.append((creds["NEO4J_USERNAME"], "<user>"))
    pairs.sort(key=lambda pair: len(pair[0]), reverse=True)

    def hide(text: str) -> str:
        for value, mask in pairs:
            text = text.replace(value, mask)
        return text

    return hide


class Run:
    """Runs relate commands, and shows and logs their output with the credentials hidden."""

    def __init__(self, log: Path, hide: Callable[[str], str]) -> None:
        self.log = log
        self.hide = hide
        self.log.write_text("", encoding="utf-8")

    def say(self, text: str) -> None:
        shown = self.hide(text)
        print(shown, flush=True)
        with self.log.open("a", encoding="utf-8") as out:
            out.write(shown + "\n")

    def relate(self, args: list[str], env: dict[str, str], title: str) -> str:
        self.say(f"== {title}")
        done = subprocess.run(
            ["relate", *args], env=env, capture_output=True, text=True, timeout=600
        )
        text = (done.stdout + done.stderr).rstrip()
        if text:
            self.say(text)
        if done.returncode != 0:
            raise Mismatch(f"{title} exited {done.returncode}")
        return done.stdout

    def attempt(self, args: list[str], env: dict[str, str], title: str) -> tuple[int, str]:
        """Like relate(), but returns the exit code and output instead of raising."""
        self.say(f"== {title}")
        done = subprocess.run(
            ["relate", *args], env=env, capture_output=True, text=True, timeout=600
        )
        text = (done.stdout + done.stderr).rstrip()
        if text:
            self.say(text)
        return done.returncode, text


def server_version(uri: str) -> str:
    """The version a Neo4j server's public discovery document reports. No credential is sent."""
    parts = urlsplit(uri)
    host = parts.hostname or ""
    if parts.scheme in ("http", "https"):
        base = f"{parts.scheme}://{parts.netloc}/"
    elif parts.scheme.endswith(("+s", "+ssc")) or host.endswith(AURA):
        base = f"https://{host}/"
    else:
        base = f"http://{host}:7474/"
    try:
        request = urllib.request.Request(base, headers={"Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            found = json.loads(response.read().decode("utf-8")).get("neo4j_version")
    except (OSError, ValueError):
        return "an unknown version"
    return str(found) if found else "an unknown version"


def headline(pushed: bool) -> list[str]:
    """The first lines of a pass: which direction it proved."""
    if pushed:
        return [
            f"PASS (push and pull): {CLAIM}",
            "  pushed a copy of data/every-heir.rl, then pulled the instance back"
            f" (push can't send the store with its graph type: {ISSUE})",
        ]
    return [
        f"PASS (pull only): {CLAIM}, read back from the instance",
        "  push was refused with HTTP 415 (it needs Query API v1.2, Neo4j 2026.09 or later),"
        " so this run proves pull, not push",
    ]


def base_env() -> dict[str, str]:
    """The process environment without any NEO4J_ value, so only the named file is used."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("NEO4J_")}
    return {**env, "DO_NOT_TRACK": "1", "RELATE_AGENT_MODE": "0"}


def rows(store: Path, cypher: str, **params: str) -> list[dict[str, Any]]:
    args = ["--database", str(store), "--read-only", "--mode", "jsonl", "--max-rows", "0"]
    for name, value in params.items():
        args += ["--param", f"{name}={json.dumps(value)}"]
    done = subprocess.run(
        ["relate", *args, cypher], env=base_env(), capture_output=True, text=True, timeout=600
    )
    if done.returncode != 0:
        raise Mismatch(f"query on {store.name} exited {done.returncode}: {done.stderr.strip()}")
    return [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]


def counts(store: Path) -> tuple[int, int]:
    (nodes,) = rows(store, "MATCH (n) RETURN count(n) AS c")
    (rels,) = rows(store, "MATCH ()-[r]->() RETURN count(r) AS c")
    return int(nodes["c"]), int(rels["c"])


def holdings(store: Path) -> list[dict[str, Any]]:
    found = rows(store, HOLDINGS.read_text(encoding="utf-8"), tract=TRACT, as_of=AS_OF)
    return sorted(found, key=lambda row: json.dumps(row, sort_keys=True))


def expected() -> dict[str, Any]:
    facts = json.loads(FACTS.read_text(encoding="utf-8"))["facts"]
    return {
        "share": facts["reed.two_line_share"]["value"],
        "paths": int(facts["reed.two_line_paths"]["value"]),
        "owners": int(facts["reed.owners"]["value"]),
    }


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


def copy_store(run: Run, target: Path) -> None:
    """Pull the committed store into `target` from a read-only serve on 127.0.0.1."""
    port = free_port()
    server = subprocess.Popen(
        ["relate", "serve", "--database", str(STORE), "--read-only", "--host", "127.0.0.1",
         "--http", str(port), "--auth", "none"],
        env=base_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(80):
            try:
                urllib.request.urlopen(f"{url}/", timeout=2)
                break
            except OSError:
                time.sleep(0.25)
        else:
            raise Mismatch("relate serve on 127.0.0.1 didn't answer")
        local = {**base_env(), "NEO4J_URI": url, "NEO4J_USERNAME": "none", "NEO4J_PASSWORD": "none"}
        run.relate(
            ["pull", "--query", PULL, "--database", str(target)],
            local,
            "copy data/every-heir.rl with relate pull (it skips the graph type's endpoint rules)",
        )
    finally:
        server.terminate()
        server.wait(timeout=10)


def prove(run: Run, creds: Path, work: Path, uri: str) -> list[str]:
    version = subprocess.run(["relate", "--version"], capture_output=True, text=True).stdout
    if "v1.5.0" not in version:
        raise Mismatch(f"this needs the relate CLI 1.5.0, found {version.splitlines()[:1]}")
    want_counts = counts(STORE)
    want_rows = holdings(STORE)

    copy, back = work / "copy.rl", work / "back.rl"
    copy_store(run, copy)
    if counts(copy) != want_counts:
        raise Mismatch(f"the copy has {counts(copy)} nodes and rels, the store {want_counts}")

    remote = base_env()
    push = ["push", "--to", str(creds), "--database", str(copy)]
    run.relate([*push, "--dry-run"], remote, "push, dry run")
    code, text = run.attempt(push, remote, "push")
    pushed = code == 0
    if not pushed:
        if "HTTP 415" not in text:
            raise Mismatch(f"push exited {code}")
        where = "Aura instance" if (urlsplit(uri).hostname or "").endswith(AURA) else "server"
        run.say(
            "push needs the Query API v1.2 (Neo4j 2026.09 or later);"
            f" this {where} reports {server_version(uri)}"
        )
        run.say(
            "so this run proves the other direction: pull the instance's data back and check it"
        )
    run.relate(
        ["pull", "--from", str(creds), "--query", PULL, "--database", str(back)],
        remote,
        "pull the instance back into a fresh store",
    )
    got_counts = counts(back)
    if not pushed and got_counts == (0, 0):
        raise Mismatch(
            "the instance is empty: load scripts/aura_seed.cypher into it (the Aura Query tool"
            " takes the whole file), then run this again"
        )
    return [
        *headline(pushed),
        *compare(want_counts, want_rows, got_counts, holdings(back), expected()),
    ]


def compare(
    want_counts: tuple[int, int],
    want_rows: list[dict[str, Any]],
    got_counts: tuple[int, int],
    got_rows: list[dict[str, Any]],
    want: dict[str, Any],
) -> list[str]:
    """The summary lines when the pulled store matches the committed one, else Mismatch."""
    if got_counts != want_counts:
        raise Mismatch(f"pulled back {got_counts} nodes and rels, the store has {want_counts}")
    if got_rows != want_rows:
        raise Mismatch("the holdings query on the pulled store differs from the committed store")
    reed = [row for row in got_rows if row["name"] == "J. C. Reed"]
    if len(reed) != 1:
        raise Mismatch(f"J. C. Reed has {len(reed)} rows in the pulled holdings")
    share = f"{reed[0]['num']}/{reed[0]['den']}"
    if (share, reed[0]["paths"], len(got_rows)) != (want["share"], want["paths"], want["owners"]):
        raise Mismatch(
            f"J. C. Reed {share} by {reed[0]['paths']} paths with {len(got_rows)} owners;"
            f" FACTS says {want['share']} by {want['paths']} paths with {want['owners']} owners"
        )
    nodes, rels = got_counts
    return [
        f"  pulled back {nodes} nodes and {rels} relationships; the holdings query on {AS_OF}"
        f" gives the committed store's {len(got_rows)} rows",
        f"  J. C. Reed: {share} by {reed[0]['paths']} paths, {len(got_rows)} owners"
        " (FACTS reed.two_line_share, reed.two_line_paths, reed.owners)",
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aura_proof.sh", description=__doc__.split("\n\n")[0])
    parser.add_argument("creds", type=Path, help="the env file Aura gives you to download")
    parser.add_argument("--log", type=Path, help="where to write the log (default: a temp file)")
    args = parser.parse_args(argv)
    if not args.creds.is_file():
        print(f"aura_proof: no file at {args.creds}", file=sys.stderr)
        return 2
    creds = read_creds(args.creds)
    if not creds.get("NEO4J_URI"):
        print(f"aura_proof: {args.creds} has no NEO4J_URI line", file=sys.stderr)
        return 2
    if shutil.which("relate") is None:
        print("aura_proof: the relate CLI is not on PATH", file=sys.stderr)
        return 2
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log = args.log or Path(tempfile.gettempdir()) / f"every-heir-aura-proof-{stamp}.log"
    hide = redactor(creds)
    run = Run(log, hide)
    run.say(f"target: {creds['NEO4J_URI']}")
    work = Path(tempfile.mkdtemp(prefix="every-heir-aura-"))
    run.say(f"temp copies made in {work}")
    try:
        summary = prove(run, args.creds.resolve(), work, creds["NEO4J_URI"])
    except (Mismatch, OSError, subprocess.SubprocessError, KeyError, ValueError) as error:
        run.say(f"FAIL: {error}")
        run.say(f"log: {log}")
        return 1
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for line in summary:
        run.say(line)
    run.say(f"log: {log}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
