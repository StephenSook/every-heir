"""Every repo guard proves it can fail: its --selftest plants violations and must see them."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SELFTESTS = {
    "scripts/research_leak_guard.sh": [
        "PASS public files",
        "PASS rejected all fourteen planted violations",
    ],
    "scripts/no_ai_trailers.sh": ["PASS clean history", "PASS rejected both forbidden lines"],
    "scripts/relate_version_assert.py": ["PASS installed package", "PASS rejected different"],
}


@pytest.mark.parametrize("script", sorted(SELFTESTS))
def test_guard_selftest_catches_its_planted_violations(script: str) -> None:
    command = [str(ROOT / script), "--selftest"]
    if script.endswith(".py"):
        command = [sys.executable, "-I", *command]
    done = subprocess.run(command, capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr
    for line in SELFTESTS[script]:
        assert line in done.stdout, (line, done.stdout)


def test_the_leak_guard_passes_on_this_repo() -> None:
    done = subprocess.run(
        [str(ROOT / "scripts" / "research_leak_guard.sh")], capture_output=True, text=True, cwd=ROOT
    )
    assert done.returncode == 0, done.stdout + done.stderr
    count = int(done.stdout.split("checked ")[1].split()[0])
    assert count >= 40, "the guard walked too few files to mean anything"


def load_footprint() -> Any:
    spec = importlib.util.spec_from_file_location(
        "relate_footprint", ROOT / "scripts" / "relate_footprint.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def repo_with(tmp_path: Path, files: dict[str, str]) -> Path:
    root = tmp_path / "repo"
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    for name, body in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(body, encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    return root


def test_footprint_counts_a_planted_primitive(tmp_path: Path) -> None:
    """A capability counts only when application code on the judged path uses it."""
    fp = load_footprint()
    assert [f.number for f in fp.FAMILIES] == list(range(1, 25))
    base = {
        "src/app.py": 'db = relate.Database(":memory:")\nVECTOR_NOTE = "test vectors"\n',
        "tests/test_app.py": 'q = "CREATE FULLTEXT INDEX x"\n',
        "web/src/a.test.ts": "import '@relate/relate-wasm';\n",
    }
    found, walked = fp.footprint(repo_with(tmp_path, base))
    assert walked == 1
    assert sorted(found) == [1]
    planted = repo_with(tmp_path / "planted", base | {"cypher/v.cypher": "CREATE VECTOR INDEX x\n"})
    found, _ = fp.footprint(planted)
    assert sorted(found) == [1, 8]
    assert found[8] == ["cypher/v.cypher:1"]
    # The README counts only for the command lines a judge runs, never for its prose.
    readme = base | {"README.md": "relate serve --mcp stdio\nwe use CREATE VECTOR INDEX\n"}
    found, _ = fp.footprint(repo_with(tmp_path / "readme", readme))
    assert sorted(found) == [1, 15]
    named = base | {"src/store.py": 'PATH = "data/family.rl"\n'}
    found, _ = fp.footprint(repo_with(tmp_path / "named", named))
    assert 3 not in found
    found, _ = fp.footprint(repo_with(tmp_path / "kept", named | {"data/family.rl": "x"}))
    assert found[3] == ["src/store.py:1"]


def test_a_footprint_that_walks_no_files_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fp = load_footprint()
    empty = repo_with(tmp_path, {"notes/readme.txt": "relate.Database(\n"})
    assert fp.main([str(empty)]) == 1
    assert "walked 0 files" in capsys.readouterr().out


def test_this_repos_footprint_meets_its_floor(capsys: pytest.CaptureFixture[str]) -> None:
    fp = load_footprint()
    found, walked = fp.footprint(ROOT)
    assert walked >= 100
    assert {1, 2, 3, 6, 7, 12, 13, 15, 19} <= set(found)
    assert not {8, 10, 11, 21, 22, 23} & set(found)
    assert fp.main([str(ROOT), "--min", str(len(found))]) == 0
    assert fp.main([str(ROOT), "--min", str(len(found) + 1)]) == 1
    assert f"{len(found)} of 24" in capsys.readouterr().out
