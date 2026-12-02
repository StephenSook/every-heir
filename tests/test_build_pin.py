"""The build backend is pinned to one exact version, the one that built the installed package,
so a fresh clone builds with the same hatchling a year from now."""

from __future__ import annotations

import re
import tomllib
from importlib.metadata import distribution

from everyheir.rules import REPO_ROOT


def test_hatchling_is_pinned_exactly_to_the_version_that_built_the_package() -> None:
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    (requirement,) = project["build-system"]["requires"]
    pinned = re.fullmatch(r"hatchling==(\d+\.\d+\.\d+)", requirement)
    assert pinned, f"{requirement!r} is not one exact version"
    wheel = distribution("everyheir").read_text("WHEEL") or ""
    assert f"Generator: hatchling {pinned[1]}" in wheel.splitlines()
