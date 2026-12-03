"""The phones' tests replay vectors the Python engine wrote, and each vector file records the
engine digest and the rules hash it was written with. CI doesn't run the phone tests, so this
fails when any of those files under ios/ or android/ records a digest the engine no longer has:
a stale phone bundle can't ship unnoticed."""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from everyheir import court_check
from everyheir.rules import REPO_ROOT, load_rules

KEYS = ("engine_sha256", "rules_sha256")


def tracked_json() -> list[str]:
    run = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", "ios", "android"],
        cwd=REPO_ROOT, capture_output=True, text=True, check=True,
    )  # fmt: skip
    return [p for p in run.stdout.splitlines() if p.endswith(".json")]


def digests(value: Any, where: str = "") -> Iterator[tuple[str, str, str]]:
    if isinstance(value, dict):
        for key, inner in value.items():
            if key in KEYS and isinstance(inner, str):
                yield where, key, inner
            else:
                yield from digests(inner, f"{where}.{key}")
    elif isinstance(value, list):
        for n, inner in enumerate(value):
            yield from digests(inner, f"{where}[{n}]")


def test_every_phone_vector_file_records_the_engines_digest_and_rules_hash() -> None:
    want = {"engine_sha256": court_check.engine_sha256(), "rules_sha256": load_rules().sha256}
    found: dict[str, int] = {}
    stale = []
    for path in tracked_json():
        doc = json.loads((REPO_ROOT / path).read_text(encoding="utf-8"))
        for where, key, value in digests(doc):
            found[path] = found.get(path, 0) + 1
            if value != want[key]:
                stale.append(f"{path}{where} {key} {value[:12]}, the engine's is {want[key][:12]}")
    assert {"ios/EveryHeirCore/Tests/Vectors/core-vectors.json",
            "ios/EveryHeirCore/Tests/Vectors/edit-vectors.json"} <= set(found)  # fmt: skip
    assert stale == [], "rerun make_core_vectors.py and make_edit_vectors.py:\n" + "\n".join(stale)


def test_the_scan_sees_a_stale_digest() -> None:
    doc = {"engine_sha256": "0" * 64, "deaths": [{"rules_sha256": "1" * 64}]}
    assert list(digests(doc)) == [
        ("", "engine_sha256", "0" * 64),
        (".deaths[0]", "rules_sha256", "1" * 64),
    ]


VECTORS = REPO_ROOT / "ios" / "EveryHeirCore" / "Tests" / "Vectors"
GENERATORS = {
    "core-vectors.json": "make_core_vectors.py",
    "edit-vectors.json": "make_edit_vectors.py",
}


def generator_check(name: str, path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(VECTORS / GENERATORS[name]), str(path), "--check"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=300,
    )  # fmt: skip


@pytest.mark.parametrize("name", sorted(GENERATORS))
def test_each_phone_vector_file_matches_a_fresh_run_of_its_generator(name: str) -> None:
    run = generator_check(name, VECTORS / name)
    assert run.returncode == 0, run.stdout + run.stderr


@pytest.mark.parametrize("name", sorted(GENERATORS))
def test_the_generator_check_fails_on_a_stale_copy(name: str, tmp_path: Path) -> None:
    doc = json.loads((VECTORS / name).read_text(encoding="utf-8"))
    doc["engine_sha256"] = "0" * 64
    stale = tmp_path / name
    stale.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    assert generator_check(name, stale).returncode == 1
