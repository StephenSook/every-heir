"""scripts/aura_proof.py pushes the court store's data to a Neo4j or Aura instance, pulls it back
and checks the answers. These tests check how it reads the credentials file and hides its values,
the copy step and the comparison. The full round trip runs only when a real Neo4j is named.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "aura_proof.py"
# The file Aura gives you to download, with made-up values.
AURA_FILE = (
    (
        "# Wait 60 seconds before connecting using these details, or login to"
        " https://console.neo4j.io to validate the Aura Instance is available\n"
    )
    + """NEO4J_URI=neo4j+s://ab12cd34.databases.neo4j.io
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=s3cr3t-Pa55word-xyz
NEO4J_DATABASE=neo4j
AURA_INSTANCEID=ab12cd34
AURA_INSTANCENAME=relate-hackathon
"""
)


def load() -> Any:
    spec = importlib.util.spec_from_file_location("aura_proof", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def ap() -> Any:
    return load()


def test_it_reads_the_file_aura_gives_you(ap: Any, tmp_path: Path) -> None:
    path = tmp_path / "creds.txt"
    path.write_text(AURA_FILE + 'export EXTRA="quoted value"\n', encoding="utf-8")
    creds = ap.read_creds(path)
    assert creds["NEO4J_URI"] == "neo4j+s://ab12cd34.databases.neo4j.io"
    assert creds["NEO4J_PASSWORD"] == "s3cr3t-Pa55word-xyz"
    assert creds["EXTRA"] == "quoted value"
    assert not any(key.startswith("#") for key in creds)


def test_redaction_hides_the_password_and_the_instance(ap: Any, tmp_path: Path) -> None:
    path = tmp_path / "creds.txt"
    path.write_text(AURA_FILE, encoding="utf-8")
    hide = ap.redactor(ap.read_creds(path))
    text = (
        "pushed to https://ab12cd34.databases.neo4j.io/db/neo4j/query/v2 as neo4j"
        " with s3cr3t-Pa55word-xyz (instance ab12cd34)"
    )
    shown = hide(text)
    for secret in ("s3cr3t-Pa55word-xyz", "ab12cd34"):
        assert secret not in shown
    assert "https://<instance>.databases.neo4j.io/db/neo4j/query/v2" in shown
    assert "<password>" in shown


def test_the_holdings_date_is_the_one_facts_records(ap: Any) -> None:
    facts = json.loads((ROOT / "facts" / "FACTS.json").read_text(encoding="utf-8"))["facts"]
    for key in ("reed.owners", "reed.two_line_share", "reed.two_line_paths"):
        assert f"holdings query on {ap.AS_OF}" in facts[key]["source"], key


ROWS = [
    {"owner": "jc-reed", "name": "J. C. Reed", "num": "5", "den": "8", "paths": 2},
    *({"owner": f"o{i}", "name": f"O{i}", "num": "1", "den": "56", "paths": 1} for i in range(7)),
]
WANT = {"share": "5/8", "paths": 2, "owners": 8}


def test_matching_data_passes_with_the_counts_and_reeds_row(ap: Any) -> None:
    lines = ap.compare((94, 97), ROWS, (94, 97), ROWS, WANT)
    assert "pulled back 94 nodes and 97 relationships" in lines[0]
    assert "J. C. Reed: 5/8 by 2 paths, 8 owners" in lines[1]


def test_the_headline_names_the_direction_that_passed(ap: Any) -> None:
    pushed = ap.headline(True)
    assert pushed[0] == "PASS (push and pull): the same data, without the graph type"
    assert "relatedb/relate#1332" in pushed[1]
    pulled = ap.headline(False)
    assert pulled[0].startswith("PASS (pull only): the same data, without the graph type")
    assert "push was refused with HTTP 415" in pulled[1]
    assert "proves pull, not push" in pulled[1]
    # Pull only never says it pushed.
    assert not any("pushed" in line for line in pulled)


def test_the_server_version_comes_from_its_discovery_document(
    ap: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io
    import urllib.request

    seen: list[str] = []

    def fake(request: Any, timeout: float) -> Any:
        seen.append(request.full_url)
        assert "Authorization" not in request.headers
        return io.BytesIO(b'{"neo4j_version": "5.27-aura", "neo4j_edition": "enterprise"}')

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    assert ap.server_version("neo4j+s://ab12cd34.databases.neo4j.io") == "5.27-aura"
    assert ap.server_version("neo4j://localhost:7687") == "5.27-aura"
    assert seen == ["https://ab12cd34.databases.neo4j.io/", "http://localhost:7474/"]

    def down(request: Any, timeout: float) -> Any:
        raise OSError("refused")

    monkeypatch.setattr(urllib.request, "urlopen", down)
    assert ap.server_version("neo4j+s://ab12cd34.databases.neo4j.io") == "an unknown version"


@pytest.mark.parametrize(
    ("got_counts", "got_rows", "want", "says"),
    [
        ((94, 96), ROWS, WANT, "pulled back (94, 96)"),
        ((94, 97), ROWS[:-1], WANT, "holdings query on the pulled store differs"),
        ((94, 97), ROWS, {**WANT, "share": "5/7"}, "FACTS says 5/7"),
        ((94, 97), ROWS, {**WANT, "paths": 3}, "FACTS says 5/8 by 3 paths"),
    ],
)
def test_any_difference_fails(
    ap: Any, got_counts: tuple[int, int], got_rows: list[dict[str, Any]], want: dict[str, Any],
    says: str,
) -> None:  # fmt: skip
    with pytest.raises(ap.Mismatch, match=re.escape(says)):
        ap.compare((94, 97), ROWS, got_counts, got_rows, want)


def test_the_copy_has_the_stores_data_without_its_endpoint_rules(ap: Any, tmp_path: Path) -> None:
    """The step that works around relatedb/relate#1332, with the relate CLI CI installs."""
    if shutil.which("relate") is None:
        pytest.skip("The relate CLI is not on PATH. CI installs it.")
    run = ap.Run(tmp_path / "log.txt", lambda text: text)
    ap.copy_store(run, tmp_path / "copy.rl")
    copy = tmp_path / "copy.rl"
    assert ap.counts(copy) == ap.counts(ap.STORE)
    assert ap.holdings(copy) == ap.holdings(ap.STORE)
    endpoint = "MATCH ()-[r]->() WITH type(r) AS t RETURN count(*) AS c"
    assert ap.rows(copy, endpoint) == ap.rows(ap.STORE, endpoint)
    log = (tmp_path / "log.txt").read_text(encoding="utf-8")
    assert log.count("unsupported kind RELATIONSHIP_SOURCE_LABEL") == 8
    assert log.count("unsupported kind RELATIONSHIP_TARGET_LABEL") == 8


def test_push_pull_and_compare_against_a_real_neo4j(
    ap: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Needs a Neo4j you can write to: EVERY_HEIR_NEO4J_ENV names its env file. A `relate serve`
    target won't do, because its Query API stores the pushed dates as strings, so the holdings
    query on the round trip finds 1 owner instead of 8. Neo4j 2026.10.2 keeps them as dates.
    Neo4j 5.26.34 answers the push with HTTP 415."""
    import os
    import tempfile

    creds = os.environ.get("EVERY_HEIR_NEO4J_ENV")
    if not creds:
        pytest.skip("Set EVERY_HEIR_NEO4J_ENV to a Neo4j env file to run the round trip.")
    if shutil.which("relate") is None:
        pytest.skip("The relate CLI is not on PATH.")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    password = ap.read_creds(Path(creds))["NEO4J_PASSWORD"]
    log = tmp_path / "proof.log"
    assert ap.main([creds, "--log", str(log)]) == 0
    out = capsys.readouterr().out
    text = log.read_text(encoding="utf-8")
    # A server from 2026.09 on takes the push; an older one proves pull from its seeded data.
    assert re.search(r"PASS \((push and pull|pull only)\): the same data, without the graph", out)
    assert "J. C. Reed: 5/8 by 2 paths" in text
    assert password not in out and password not in text
    assert f"log: {log}" in out
    assert f"temp copies made in {tmp_path}/every-heir-aura-" in text
    assert not list(tmp_path.glob("every-heir-aura-*"))


def test_a_missing_file_or_uri_stops_before_anything_runs(ap: Any, tmp_path: Path) -> None:
    assert ap.main([str(tmp_path / "nothing.env")]) == 2
    empty = tmp_path / "empty.env"
    empty.write_text("NEO4J_PASSWORD=x\n", encoding="utf-8")
    assert ap.main([str(empty)]) == 2


def test_the_shell_wrapper_passes_on_the_scripts_exit_code(tmp_path: Path) -> None:
    import subprocess

    wrapper = ROOT / "scripts" / "aura_proof.sh"
    assert "set -x" not in wrapper.read_text(encoding="utf-8")
    shown = subprocess.run(["bash", str(wrapper), "--help"], capture_output=True, text=True)
    assert shown.returncode == 0 and "CREDS" in shown.stdout.upper()
    missing = subprocess.run(
        ["bash", str(wrapper), str(tmp_path / "nothing.env")], capture_output=True, text=True
    )
    assert missing.returncode == 2
    assert "no file at" in missing.stderr
