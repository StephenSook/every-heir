"""Check that extra files and claims do not change the command guide."""

from __future__ import annotations

import importlib.util
import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


def test_an_unrelated_web_file_does_not_change_the_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = load_script("write_commands_md", monkeypatch)
    footprint = load_script("relate_footprint", monkeypatch)
    web = tmp_path / "web/src"
    web.mkdir(parents=True)
    (web / "app.ts").write_text("import '@relate/relate-wasm'\n", encoding="utf-8")

    def ls_files(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        assert args[:4] == ["git", "-C", str(tmp_path), "ls-files"]
        paths = sorted(path.relative_to(tmp_path).as_posix() for path in web.glob("*.ts"))
        return subprocess.CompletedProcess(args, 0, stdout="\n".join(paths))

    monkeypatch.setattr(footprint, "subprocess", SimpleNamespace(run=ls_files))
    run_example: Callable[[str], subprocess.CompletedProcess[bytes]] = writer.run
    reports: list[str] = []

    def run(command: str) -> subprocess.CompletedProcess[bytes]:
        if not command.endswith(" scripts/relate_footprint.py"):
            return run_example(command)
        with redirect_stdout(StringIO()) as output:
            status = footprint.main([str(tmp_path)])
        assert status == 0, output.getvalue()
        reports.append(output.getvalue())
        return subprocess.CompletedProcess(command, status, output.getvalue().encode(), b"")

    monkeypatch.setattr(writer, "run", run)
    before = writer.render()
    (web / "unrelated.ts").write_text("export const label = 'example'\n", encoding="utf-8")
    after = writer.render()

    assert "(walked 1 files)" in reports[0]
    assert "(walked 2 files)" in reports[1]
    assert after == before
    assert "19 yes WASM in a page: web/src/app.ts\n" in after


def test_an_extra_claim_row_does_not_change_the_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = load_script("write_commands_md", monkeypatch)
    ledger = tmp_path / "claims.yml"
    text = (ROOT / "claims/claims.yml").read_text(encoding="utf-8")
    ledger.write_text(text, encoding="utf-8")
    run_example: Callable[[str], subprocess.CompletedProcess[bytes]] = writer.run
    reports: list[bytes] = []

    def run(command: str) -> subprocess.CompletedProcess[bytes]:
        if not command.endswith(" scripts/claims_grep.py"):
            return run_example(command)
        result = run_example(f"{command} --ledger {shlex.quote(str(ledger))}")
        assert result.returncode == 0, result.stderr.decode()
        reports.append(result.stdout)
        return result

    monkeypatch.setattr(writer, "run", run)
    before = writer.render()
    row = re.search(r"(?ms)^- id: [^\n]+\n(.*?)(?=^- id: |\Z)", text)
    assert row is not None
    ledger.write_text(f"{text.rstrip()}\n- id: command-guide-test\n{row[1]}", encoding="utf-8")
    after = writer.render()

    assert b"command-guide-test: WIRED" not in reports[0]
    assert b"command-guide-test: WIRED" in reports[1]
    assert reports[0].splitlines()[-1] != reports[1].splitlines()[-1]
    assert after == before


def test_footprint_list_shows_each_site_and_checks_the_floor(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    footprint = load_script("relate_footprint", monkeypatch)
    sites = ["web/src/app.ts:1", "web/src/engine.ts:3"]
    monkeypatch.setattr(footprint, "footprint", lambda _: ({19: sites}, len(sites)))

    assert footprint.main(["--list", "--min", "2"]) == 1
    output = capsys.readouterr().out
    assert all(site in output for site in sites)
    assert "FAIL fewer than 2 families" in output
    assert footprint.main(["--list", "--min", "1"]) == 0
