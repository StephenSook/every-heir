"""The CLI answers from the committed store only when its bytes match the SHA-256 that
data/MANIFEST.sha256 pins for it, as the page (checkBytes) and the phones check theirs."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from everyheir import cli, store
from everyheir.rules import REPO_ROOT

TODAY = "2026-12-06"
RESTORE = "restore it with `git " + "checkout -- data/every-heir.rl`"


def pinned_root(tmp_path: Path) -> Path:
    """A repo root with a copy of the committed store, its family file, and the manifest."""
    (tmp_path / "families").mkdir()
    (tmp_path / "data").mkdir()
    family = f"families/{store.BUNDLED}.json"
    (tmp_path / family).write_bytes((REPO_ROOT / family).read_bytes())
    shutil.copyfile(store.STORE, tmp_path / "data" / "every-heir.rl")
    shutil.copyfile(store.MANIFEST, tmp_path / "data" / "MANIFEST.sha256")
    return tmp_path


def pin(root: Path) -> None:
    """Write the root's data/MANIFEST.sha256 for its store copy as the test left it, so a test
    of something else reaches the code it's testing."""
    digest = hashlib.sha256((root / "data" / "every-heir.rl").read_bytes()).hexdigest()
    line = f"{digest}  data/every-heir.rl\n"
    (root / "data" / "MANIFEST.sha256").write_text(line, encoding="utf-8")


def test_a_matching_store_answers(tmp_path: Path) -> None:
    root = pinned_root(tmp_path)
    assert cli.main(["law-search", "wife", "--asof", TODAY], root=root) == cli.EXIT_OWNERS


@pytest.mark.parametrize("command", [["law-search", "wife", "--asof", TODAY], ["route"]])
def test_a_store_whose_bytes_changed_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: list[str]
) -> None:
    root = pinned_root(tmp_path)
    path = root / "data" / "every-heir.rl"
    with path.open("ab") as f:
        f.write(b"\0")
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    want = store.pinned(path, root)
    assert want is not None and want != got
    assert cli.main(command, root=root) == cli.EXIT_FAMILY_REFUSED
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        f"the committed store can't be read: data/every-heir.rl has SHA-256 {got}, but"
        f" data/MANIFEST.sha256 pins {want}: {RESTORE}\n"
    )


def test_a_store_the_manifest_doesnt_pin_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = pinned_root(tmp_path)
    (root / "data" / "MANIFEST.sha256").write_text("", encoding="utf-8")
    assert cli.main(["law-search", "wife", "--asof", TODAY], root=root) == cli.EXIT_FAMILY_REFUSED
    assert capsys.readouterr().err == (
        "the committed store can't be read: data/MANIFEST.sha256 pins no SHA-256 for"
        " data/every-heir.rl\n"
    )


def test_the_repos_own_store_matches_its_pin() -> None:
    assert store.pinned(store.STORE) == hashlib.sha256(store.STORE.read_bytes()).hexdigest()
