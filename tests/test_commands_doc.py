"""Check the command guide against the writer and the command sources."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "commands.md"
SCRIPT = ROOT / "scripts" / "write_commands_md.py"


def run_writer(*args: str) -> subprocess.CompletedProcess[str]:
    assert SCRIPT.is_file(), f"Missing command guide writer: {SCRIPT.name}"
    return subprocess.run(
        [sys.executable, "-I", "-B", str(SCRIPT), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
    )


def page_text() -> str:
    assert DOC.is_file(), f"Missing command guide: {DOC.name}"
    return DOC.read_text(encoding="utf-8")


def prose(page: str) -> str:
    return re.sub(r"^(`{3,})[^\n]*\n.*?^\1$", "", page, flags=re.MULTILINE | re.DOTALL)


def sections() -> list[tuple[str, str]]:
    return re.findall(r"^## `([^`]+)`\n(.*?)(?=^## |\Z)", prose(page_text()), re.M | re.S)


def test_page_matches_a_fresh_write_and_check(tmp_path: Path) -> None:
    fresh = tmp_path / DOC.name
    generated = run_writer("--path", str(fresh))
    assert generated.returncode == 0, generated.stderr
    assert DOC.read_bytes() == fresh.read_bytes()
    checked = run_writer("--check")
    assert checked.returncode == 0, checked.stderr
    assert checked.stdout == "commands.md is current\n"
    assert checked.stderr == ""


def test_check_rejects_a_one_character_change(tmp_path: Path) -> None:
    stale = tmp_path / DOC.name
    page = page_text()
    stale.write_text("!" + page[1:], encoding="utf-8")
    run = run_writer("--check", "--path", str(stale))
    assert run.returncode == 1, run.stderr
    assert run.stdout == ""
    assert run.stderr == "commands.md is stale: run scripts/write_commands_md.py\n"
    assert stale.read_text(encoding="utf-8") == "!" + page[1:]


def test_bad_usage_exits_two() -> None:
    assert run_writer("--path").returncode == 2


def test_each_command_has_one_section() -> None:
    expected: set[str] = set()
    ignored = {"__pycache__", "research", "private", "heldout", "heldout-handoff"}
    for folder in ("scripts", "web/scripts"):
        for directory, dirs, files in os.walk(ROOT / folder):
            dirs[:] = [name for name in dirs if name not in ignored]
            expected.update((Path(directory) / name).relative_to(ROOT).as_posix() for name in files)
    cli = ast.parse((ROOT / "src/everyheir/cli.py").read_text(encoding="utf-8"))
    expected.update(
        f"everyheir {node.args[0].value}"
        for node in ast.walk(cli)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add_parser"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    )
    model = ast.parse((ROOT / "src/everyheir/modeltest/command.py").read_text(encoding="utf-8"))
    (main,) = (
        node for node in model.body if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    expected.update(
        f"everyheir model-test --{node.test.attr}"
        for node in main.body
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Attribute)
        and isinstance(node.test.value, ast.Name)
        and node.test.value.id == "args"
    )
    assert Counter(name for name, _ in sections()) == Counter(expected)


def source_codes(path: Path) -> set[int]:
    source = path.read_text(encoding="utf-8")
    # A script or a Node module can end without an explicit exit.
    codes = {0}
    if path.suffix != ".py":
        codes.update(
            int(n) for n in re.findall(r"\b(?:exit\s+|exitCode\s*=\s*|failed=)(\d+)\b", source)
        )
        if 'sys.exit("' in source or "assert(" in source or "assert." in source:
            codes.add(1)
        return codes
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Return) and node.value is not None:
            values = (
                (node.value.body, node.value.orelse)
                if isinstance(node.value, ast.IfExp)
                else (node.value,)
            )
            codes.update(
                value.value
                for value in values
                if isinstance(value, ast.Constant) and type(value.value) is int
            )
        if isinstance(node, ast.Call):
            name = (
                node.func.attr if isinstance(node.func, ast.Attribute) else ast.unparse(node.func)
            )
            if name == "ArgumentParser":
                codes.add(2)
            if name in {"exit", "SystemExit"} and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and type(arg.value) is int:
                    codes.add(arg.value)
                elif name == "SystemExit":
                    codes.add(1)
    return codes


def test_script_exit_codes_have_source_evidence() -> None:
    for name, body in sections():
        if not name.startswith(("scripts/", "web/scripts/")):
            continue
        codes = {int(code) for code in re.findall(r"^- Exit `(\d+)`", body, re.MULTILINE)}
        assert codes and codes <= source_codes(ROOT / name), (name, codes)


@pytest.mark.parametrize("mark", ["\u2014", "\u2013", ";"])
def test_page_prose_uses_plain_punctuation(mark: str) -> None:
    assert mark not in prose(page_text())
