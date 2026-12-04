"""A test that skips because a tool is missing names the tool, and under CI a skip fails.

CI installs every tool the suite uses (uv, the relate CLI, Docker on the runner, the anthropic
package from the lock file), so a skip there is a test that never ran under a green check.
tests/conftest.py turns it into a failure that keeps the reason. Locally a skip stays a skip."""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def _skip_calls() -> list[tuple[str, ast.Call]]:
    found = []
    for path in sorted(TESTS.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = ast.unparse(node.func)
            if name in (
                "pytest.skip",
                "pytest.importorskip",
                "pytest.mark.skip",
                "pytest.mark.skipif",
            ):
                found.append((f"{path.name}:{node.lineno} {name}", node))
    return found


def _reason(name: str, call: ast.Call) -> str | None:
    words = {k.arg: k.value for k in call.keywords}
    value = words.get("reason")
    if value is None and name.endswith("pytest.skip") and call.args:
        value = call.args[0]
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return value.value
    return None


def test_the_suite_has_skips_to_check() -> None:
    assert len(_skip_calls()) >= 5


def test_every_skip_names_its_reason() -> None:
    unnamed = [where for where, call in _skip_calls() if not (_reason(where, call) or "").strip()]
    assert unnamed == []


def _run(tmp_path: Path, ci: bool) -> subprocess.CompletedProcess[str]:
    shutil.copy(TESTS / "conftest.py", tmp_path / "conftest.py")
    (tmp_path / "test_tool.py").write_text(
        "import pytest\n\n\ndef test_needs_a_tool():\n"
        "    pytest.skip('relate CLI is not on PATH')\n",
        encoding="utf-8",
    )
    env = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS")}
    if ci:
        env["CI"] = "true"
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tmp_path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
    )


def test_a_skip_fails_under_ci_with_its_reason(tmp_path: Path) -> None:
    done = _run(tmp_path, ci=True)
    assert done.returncode == 1, done.stdout[-1500:]
    assert "skipped under CI: relate CLI is not on PATH" in done.stdout
    assert "1 failed" in done.stdout


def test_a_skip_stays_a_skip_locally(tmp_path: Path) -> None:
    done = _run(tmp_path, ci=False)
    assert done.returncode == 0, done.stdout[-1500:]
    assert "1 skipped" in done.stdout
