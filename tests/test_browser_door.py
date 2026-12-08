"""Check docs/try-it.md's Neo4j Browser section against the committed store."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
from typing import Any

from everyheir.rules import REPO_ROOT
from everyheir.store import relate_cli

TRY_IT = REPO_ROOT / "docs/try-it.md"
HEADING = "### See the paths in Neo4j Browser"
IMAGE = "img/neo4j-browser-jc-reed.png"


def section() -> str:
    text = TRY_IT.read_text(encoding="utf-8")
    return text.split(f"\n{HEADING}\n", 1)[1].split("\n### ", 1)[0]


def fence(kind: str) -> str:
    (body,) = [
        body
        for language, body in re.findall(r"^```(\w+)\n(.*?)^```$", section(), re.M | re.S)
        if language == kind
    ]
    return str(body).strip()


def read(query: str, *params: str) -> list[dict[str, Any]]:
    env = os.environ.copy()
    env.pop("RELATE_PREVIEW", None)
    env["DO_NOT_TRACK"] = "1"
    args = ["--database", "data/every-heir.rl", "--read-only", "--mode", "jsonl", "--max-rows", "0"]
    for param in params:
        args += ["--param", param]
    run = subprocess.run(
        [relate_cli("run the Browser query"), *args, query],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stderr
    return [json.loads(line) for line in run.stdout.splitlines()]


def test_the_browser_query_draws_the_owner_paths_for_jc_reed() -> None:
    """The query Browser runs returns, as paths it can draw, the same paths
    cypher/owner_paths.cypher reads for J. C. Reed on 1920-12-31, each from the Reed premises."""
    store = REPO_ROOT / "data/every-heir.rl"
    before = hashlib.sha256(store.read_bytes()).hexdigest()
    drawn: list[list[str]] = []
    for row in read(fence("cypher")):
        elements = row["p"]
        assert isinstance(elements, list)
        nodes = [element for element in elements if element["kind"] == "node"]
        steps = [element["type"] for element in elements if element["kind"] == "relationship"]
        assert nodes[0]["properties"]["id"] == "reed-premises"
        assert steps == ["HELD", *["PASSED_TO"] * (len(nodes) - 2)]
        drawn.append([node["properties"]["name"] for node in nodes[1:]])
    owner_paths = (REPO_ROOT / "cypher/owner_paths.cypher").read_text(encoding="utf-8")
    expected: list[list[str]] = [
        row["path"]
        for row in read(owner_paths, "tract=reed-premises", 'as_of="1920-12-31"', 'owner="jc-reed"')
    ]
    assert len(expected) == 2
    assert sorted(drawn) == sorted(expected)
    assert hashlib.sha256(store.read_bytes()).hexdigest() == before


def bash_fences() -> list[str]:
    return [
        str(body).strip()
        for language, body in re.findall(r"^```(\w+)\n(.*?)^```$", section(), re.M | re.S)
        if language == "bash"
    ]


def test_the_hosted_browser_steps_allow_its_origin_on_loopback() -> None:
    """The hosted Browser route: with --auth none, relate serve 1.5.0 accepts Bolt over
    WebSocket only from loopback pages ("loopback only with --auth none" in its help), so the
    command allows https://browser.neo4j.io by name and still serves read-only on loopback
    with no TLS. The steps say localhost, because the hosted Browser offers only encrypted
    schemes for 127.0.0.1. Run by hand on 2026-12-08 in Chrome: connected over bolt:// and
    drew both paths. This test can't run a browser."""
    serve = [block for block in bash_fences() if "relate serve" in block]
    assert len(serve) == 1, serve
    args = shlex.split(serve[0])
    assert args[:3] == ["DO_NOT_TRACK=1", "relate", "serve"]
    for option, value in (
        ("--database", ":memory:"),
        ("--load", "data/every-heir.rl"),
        ("--bolt", "7687"),
        ("--auth", "none"),
        ("--ws-allow-origin", "https://browser.neo4j.io"),
    ):
        assert args[args.index(option) + 1] == value, option
    assert "--host" not in args, "the hosted route stays on loopback"
    text = " ".join(section().split())
    for step in ("https://browser.neo4j.io", "`bolt://`", "`localhost:7687`", "`127.0.0.1`"):
        assert step in text, step


def test_the_browser_steps_serve_neo4j_browser_on_loopback() -> None:
    """The Browser line is pinned whole: Neo4j's own build at one version, unpacked in a new
    temporary folder (a failed mktemp stops the line), the tarball npm pack names for that
    version, served on loopback only. The steps name bolt:// to the Bolt server above with no
    authentication, the README links here, and the screenshot is a 2x PNG. The commands were
    run on a fresh clone; this test can't run npm or a browser."""
    npm = [block for block in bash_fences() if "npm pack" in block]
    assert npm == [
        'd="$(mktemp -d)" && cd "$d" && npm pack neo4j-browser@5.26.2'
        " && tar -xzf neo4j-browser-5.26.2.tgz"
        " && python3 -m http.server 8095 --bind 127.0.0.1 --directory package/dist"
    ]
    text = " ".join(section().split())
    for step in ("`http://127.0.0.1:8095`", "`bolt://`", "`127.0.0.1:7687`", "No authentication"):
        assert step in text, step
    assert f"]({IMAGE})" in section()
    png = (TRY_IT.parent / IMAGE).read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width = int.from_bytes(png[16:20], "big")
    assert width >= 2000, width
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "(docs/try-it.md#see-the-paths-in-neo4j-browser)" in readme
