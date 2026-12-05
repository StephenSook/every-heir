"""Check the test suite's Python version across the repo."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_python_pin_matches_workflows_docker_and_readme() -> None:
    pin = ROOT / ".python-version"
    assert pin.is_file(), "Missing .python-version"
    pin_text = pin.read_text(encoding="utf-8")
    assert re.fullmatch(r"[0-9]+\.[0-9]+\n", pin_text), "Use one major.minor version line"
    version = pin_text.removesuffix("\n")

    workflow_pins: list[tuple[str, str]] = []
    for workflow in sorted((ROOT / ".github/workflows").glob("*.yml")):
        values = re.findall(
            r"^[ \t]*(?:-[ \t]+)?python-version:[ \t]*([^#\n]*)",
            workflow.read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
        workflow_pins.extend((workflow.name, value.strip()) for value in values)
    assert workflow_pins, "No python-version entries found in the workflows"
    for workflow_name, value in workflow_pins:
        assert value in {version, f"'{version}'", f'"{version}"'}, (
            f"{workflow_name} must set python-version to {version}, found {value!r}"
        )

    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    docker_tags = re.findall(r"^FROM[ \t]+python:(\S+)", dockerfile, flags=re.MULTILINE)
    assert docker_tags, "No Python base image found in Dockerfile"
    for tag in docker_tags:
        assert tag.startswith(f"{version}-"), f"Dockerfile must use Python {version}, found {tag}"

    readme = (ROOT / "docs" / "ci.md").read_text(encoding="utf-8")
    paragraph = next(
        (p for p in readme.split("\n\n") if p.startswith("`bash scripts/ci_local.sh`")), ""
    )
    sentences = (
        f"The test suite runs on Python {version}, which uv reads from `.python-version`. "
        "Argparse help text differs on 3.12, and one docs check compares it."
    )
    assert sentences in " ".join(paragraph.split()), "docs/ci.md must describe the Python pin"
