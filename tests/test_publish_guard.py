"""scripts/publish_guard.py: a public repo must carry the hackathon's topics, and CI checks it on
every run from the event's own visibility flag."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]


def guard() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "publish_guard", ROOT / "scripts" / "publish_guard.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def topics(*names: str):  # type: ignore[no-untyped-def]
    def fetch(repo: str, token: str) -> list[str]:
        assert (repo, token) == ("StephenSook/every-heir", "token")
        return list(names)

    return fetch


PUBLIC = {
    "REPO_PRIVATE": "false",
    "GITHUB_REPOSITORY": "StephenSook/every-heir",
    "GITHUB_TOKEN": "token",
}


def test_a_private_repo_passes_without_reading_topics() -> None:
    def never(repo: str, token: str) -> list[str]:
        raise AssertionError("read topics for a private repo")

    assert guard().check({"REPO_PRIVATE": "true"}, never)[0] == 0


@pytest.mark.parametrize(
    ("names", "code"),
    [
        ((), 1),
        (("relate",), 1),
        (("relate-neo4j-hackathon",), 1),
        (("relate", "relate-neo4j-hackathon", "graph"), 0),
    ],
)
def test_a_public_repo_needs_every_required_topic(names: tuple[str, ...], code: int) -> None:
    result, line = guard().check(PUBLIC, topics(*names))
    assert result == code, line


def test_a_public_repo_whose_topics_cant_be_read_fails() -> None:
    def offline(repo: str, token: str) -> list[str]:
        raise OSError("no network")

    assert guard().check(PUBLIC, offline) == (
        1,
        "FAIL: the repo is public, and its topics couldn't be read: no network",
    )


def test_an_empty_visibility_fails_and_none_at_all_passes() -> None:
    assert guard().check({"REPO_PRIVATE": ""})[0] == 1
    assert guard().check({"CI": "true"})[0] == 0


def test_ci_runs_the_guard_with_the_events_visibility_flag() -> None:
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    step = workflow.split("- name: Public repo carries the hackathon topics", 1)[1].split(
        "\n      - name:", 1
    )[0]
    assert "REPO_PRIVATE: ${{ github.event.repository.private }}" in step
    assert "GITHUB_TOKEN: ${{ github.token }}" in step
    assert "run: uv run python -I scripts/publish_guard.py" in step
