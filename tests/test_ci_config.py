"""The local gate runs exactly what CI runs, and CI runs on pinned images and pinned actions."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
GITLEAKS_ARGS = "git --redact --log-opts=--all ."


def ci_commands() -> list[str]:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    return [m.group(1).strip() for m in re.finditer(r"^\s+run: (?!\|)(.+)$", text, re.M)]


def local_commands() -> list[str]:
    text = (ROOT / "scripts" / "ci_local.sh").read_text(encoding="utf-8")
    return [m.group(1).strip() for m in re.finditer(r"^step \S+ (.+)$", text, re.M)]


def test_the_local_gate_runs_the_same_commands_as_ci_in_the_same_order() -> None:
    local = local_commands()
    assert local[-1] == f"gitleaks {GITLEAKS_ARGS}"
    assert ci_commands() == local[:-1]
    assert len(local) >= 9


def test_ci_and_the_local_gate_scan_the_same_history() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert f'gitleaks" {GITLEAKS_ARGS}' in text


def test_every_job_runs_on_a_pinned_ubuntu_image() -> None:
    assert WORKFLOWS
    for workflow in WORKFLOWS:
        images = re.findall(r"runs-on:\s*(\S+)", workflow.read_text(encoding="utf-8"))
        assert images, workflow.name
        assert set(images) == {"ubuntu-24.04"}, (workflow.name, images)


def test_every_action_is_pinned_to_a_commit() -> None:
    for workflow in WORKFLOWS:
        uses = re.findall(r"uses:\s*(\S+)", workflow.read_text(encoding="utf-8"))
        for ref in uses:
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), (workflow.name, ref)


def test_the_uv_version_is_pinned() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert re.search(r'version: "\d+\.\d+\.\d+"', text)
