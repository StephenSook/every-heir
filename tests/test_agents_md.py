"""Keep the agent guide aligned with the store and the README."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from everyheir.rules import REPO_ROOT
from everyheir.store import relate_cli
from test_mcp_door import readme_server

AGENTS = REPO_ROOT / "AGENTS.md"
README = REPO_ROOT / "README.md"
INSTALL = "relate skill install --agent claude-code"
FENCE = re.compile(r"^```([^`\n]*)\n(.*?)^```$", re.MULTILINE | re.DOTALL)


def test_agent_commands_match_readme_lines() -> None:
    guide = AGENTS.read_bytes().decode("utf-8")
    readme = README.read_bytes().decode("utf-8")
    readme_lines = {line for fence in FENCE.finditer(readme) for line in fence[2].split("\n")}
    commands = [
        line
        for fence in FENCE.finditer(guide)
        if fence[1] == "bash"
        for line in fence[2].removesuffix("\n").split("\n")
    ]
    assert len(commands) >= 2
    for command in commands:
        assert command.strip()
        assert command in readme_lines


def test_agent_mcp_config_matches_readme() -> None:
    guide = AGENTS.read_text(encoding="utf-8")
    configs = [fence[2] for fence in FENCE.finditer(guide) if fence[1] == "json"]
    assert len(configs) == 1
    assert json.loads(configs[0]) == {"mcpServers": {"every-heir": readme_server()}}


def test_agent_schema_names_are_in_the_ontology() -> None:
    guide = AGENTS.read_text(encoding="utf-8")
    _, heading, tail = guide.partition("## Schema\n")
    assert heading
    schema = tail.split("\n## ", 1)[0]
    named = set(re.findall(r"`([^`\n]+)`", schema))
    ontology = (REPO_ROOT / "ontology/every-heir.yaml").read_text(encoding="utf-8")
    defined = set(re.findall(r"^    (?:label|type): (\w+)$", ontology, re.MULTILINE))
    required = {
        "Person",
        "Tract",
        "Rule",
        "Quote",
        "CHILD_OF",
        "MARRIED",
        "DIED_WITH",
        "HELD",
        "PASSED_TO",
        "SETTLED_UNDER",
        "QUOTES",
    }
    assert required <= named <= defined


def test_agent_guide_links_refusals_and_uses_plain_punctuation() -> None:
    guide = AGENTS.read_text(encoding="utf-8")
    assert re.search(r"\[[^\]\n]+\]\(docs/refusals\.md\)", guide)
    assert (REPO_ROOT / "docs/refusals.md").is_file()
    assert not re.search(r"[\u2013\u2014\u2018-\u201f]", guide)


def test_research_leak_guard_accepts_the_guide() -> None:
    run = subprocess.run(
        ["bash", "scripts/research_leak_guard.sh"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr


def test_readme_skill_install_and_check_use_a_temporary_home(tmp_path: Path) -> None:
    readme = README.read_text(encoding="utf-8")
    _, heading, tail = readme.partition("### Ask the store yourself\n")
    assert heading
    section = tail.split("\n### ", 1)[0]
    assert [
        fence[2] for fence in FENCE.finditer(section) if fence[1] == "bash" and INSTALL in fence[2]
    ] == [f"{INSTALL}\n"]

    cli = relate_cli()
    for action in ("install", "check"):
        run = subprocess.run(
            [cli, "skill", action, "--agent", "claude-code"],
            cwd=REPO_ROOT,
            env={"HOME": str(tmp_path), "DO_NOT_TRACK": "1"},
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert run.returncode == 0, run.stdout + run.stderr
        assert (tmp_path / ".claude/skills/relate/SKILL.md").is_file()
