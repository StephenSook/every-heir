"""The README's AI-use paragraph is the approved text, and its model-test lines match the code:
the pinned model, where the key is read from, the registered keyed command and the keyless
check. No core-path code imports anthropic. Nothing here makes a network call."""

from __future__ import annotations

import ast
import json
import os
import re
import tomllib
from pathlib import Path

import pytest

from everyheir.modeltest import client, command, runner
from everyheir.rules import REPO_ROOT

APPROVED = (
    "I built it with AI coding tools, and I'm responsible for the result. Claude Code was my main "
    "tool for the engine, the page and the phone apps. Codex built parts of the web page, the "
    "Android app and several scripts. A separate Claude Code agent on Claude Opus 5.5 found the "
    "eight held-out Georgia court cases and encoded their facts from the opinions. It put the "
    "court's figures in a separate answer file, `families/held-out-answers.json`, and that file "
    "was added only after the engine's predictions were committed in `2da54fc`. "
    "Codex, Gemini and Grok reviewed the code and the claims, "
    "and each finding was checked against the source before anything changed. No model runs on "
    "the core path. The shares come from the engine, and the only model call is the optional "
    "model test."
)
API_KEY = "ANTHROPIC_API_KEY"
CHECK_COMMAND = "uv run everyheir model-test --check"
KEYED_COMMAND = "uv run --extra model-test everyheir model-test --runs 1 --max-usd 10"
KEYED_ARGS = KEYED_COMMAND.partition(" everyheir model-test ")[2].split()
MODEL_ID = r"\bclaude-[a-z0-9-]+\b"


@pytest.fixture
def readme() -> str:
    return (REPO_ROOT / "README.md").read_text(encoding="utf-8")


@pytest.fixture
def keyless(monkeypatch: pytest.MonkeyPatch) -> None:
    # Record the original value so teardown also undoes a key set by load_env.
    monkeypatch.setenv(API_KEY, "")
    monkeypatch.delenv(API_KEY)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)

    def no_client() -> None:
        pytest.fail("The model test tried to create an API client.")

    monkeypatch.setattr(client, "make_client", no_client)


def section(readme: str, heading: str) -> str:
    parts = re.split(rf"(?m)^{re.escape(heading)}$", readme)
    assert len(parts) == 2, f"Expected one {heading} heading"
    return re.split(r"(?m)^#{1,6} ", parts[1], maxsplit=1)[0].strip("\n")


def test_ai_use_opens_with_the_approved_text_before_the_phone_apps(readme: str) -> None:
    """The approved paragraph opens the template's "AI use and earlier work" section, word for
    word. The earlier-work paragraph after it is checked against git in test_contest_window.py."""
    assert section(readme, "### AI use and earlier work").split("\n\n", 1)[0] == APPROVED
    before, after = readme.split("[docs/engine.md](docs/engine.md#questions-the-graph-answers)")
    engine = (REPO_ROOT / "docs/engine.md").read_text(encoding="utf-8")
    questions = section(engine, "## Questions the graph answers")
    headings = re.findall(
        r"(?m)^#{1,6} .+$", f"{before}\n## Questions the graph answers\n{questions}\n{after}"
    )
    start = headings.index("### AI use and earlier work")
    assert headings[start + 1] == "### Phone apps"
    assert headings.index("### The model test") < headings.index("## Questions the graph answers")


def test_readme_names_only_the_registered_model(readme: str) -> None:
    model_test = section(readme, "### The model test")
    with (REPO_ROOT / "eval" / "config.json").open(encoding="utf-8") as config:
        named = re.findall(MODEL_ID, model_test)
        assert named and set(named) == {json.load(config)["model"]} == {runner.MODEL}
    # This relate argument names a coding tool.
    examples = (REPO_ROOT / "docs/try-it.md").read_text(encoding="utf-8")
    outside_agent_flag = re.sub(
        r"(?m)^relate skill install --agent claude-code$", "", readme + "\n" + examples
    )
    assert set(re.findall(MODEL_ID, outside_agent_flag)) == {runner.MODEL}


def test_readme_commands_match_the_parser_and_registration(readme: str) -> None:
    model_test = section(readme, "### The model test")
    assert set(re.findall(r"`(uv run [^`]+)`", model_test)) == {CHECK_COMMAND, KEYED_COMMAND}
    assert f"`{API_KEY}`" in model_test
    assert "`.env`" in model_test

    parser = command._parser()
    assert parser.parse_args(CHECK_COMMAND.split()[4:]).check is True
    keyed = parser.parse_args(KEYED_ARGS)
    assert (keyed.runs, keyed.max_usd, keyed.check) == (1, 10, False)

    with (REPO_ROOT / "pyproject.toml").open("rb") as pyproject:
        extras = tomllib.load(pyproject)["project"]["optional-dependencies"]
    assert any(re.match(r"anthropic(?=$|[\s\[<>=!~;@])", dep) for dep in extras["model-test"])

    registered = (REPO_ROOT / "eval" / "RUN-COMMANDS.md").read_text(encoding="utf-8")
    assert KEYED_COMMAND in registered.splitlines()


@pytest.mark.usefixtures("keyless")
def test_model_test_reads_the_key_from_dotenv(tmp_path: Path) -> None:
    assert API_KEY in command.ENV_KEYS
    (tmp_path / ".env").write_text(f"{API_KEY}=from-file\n", encoding="utf-8")
    command.load_env(tmp_path)
    assert os.environ[API_KEY] == "from-file"


@pytest.mark.usefixtures("keyless")
def test_keyed_command_refuses_a_missing_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert command.main(KEYED_ARGS, tmp_path) == 2
    assert "ANTHROPIC_API_KEY is not set" in capsys.readouterr().out


def test_core_paths_do_not_use_anthropic() -> None:
    package = REPO_ROOT / "src" / "everyheir"
    for path in package.rglob("*.py"):
        if path.is_relative_to(package / "modeltest"):
            continue
        for node in ast.walk(ast.parse(path.read_bytes(), filename=str(path))):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] != "anthropic" for alias in node.names), path
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                assert (node.module or "").split(".")[0] != "anthropic", path

    for folder in ("scripts", "web/src"):
        for path in (REPO_ROOT / folder).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                content = path.read_bytes().lower()
                assert b"api.anthropic.com" not in content, path
                assert b"anthropic" not in content, path
