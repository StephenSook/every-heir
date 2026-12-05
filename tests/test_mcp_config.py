"""Check the MCP config against the README and the committed store."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "mcp_config.py"
STORE = Path("data/every-heir.rl")


def run_config(script: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(script)],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_config_uses_this_clones_paths_and_matches_the_readme(tmp_path: Path) -> None:
    assert SCRIPT.is_file(), "Missing MCP config script."
    run = run_config(SCRIPT, tmp_path)
    assert run.returncode == 0, run.stderr
    assert run.stderr == ""
    config = json.loads(run.stdout)
    servers = config["mcpServers"]

    relate_args = servers["every-heir"]["args"]
    database_index = relate_args.index("--database") + 1
    database = Path(relate_args[database_index])
    assert database.is_absolute()
    assert database.is_file()
    assert database == ROOT / STORE
    relate_args[database_index] = STORE.as_posix()

    uv_args = servers["every-heir-entry"]["args"]
    assert uv_args[:3] == ["run", "--directory", str(ROOT)]
    del uv_args[1:3]

    readme = "\n".join(
        (ROOT / path).read_text(encoding="utf-8") for path in ("README.md", "docs/try-it.md")
    )
    readme_servers: dict[str, object] = {}
    for block in re.findall(r"^```json\n(.*?)^```$", readme, flags=re.MULTILINE | re.DOTALL):
        readme_servers.update(json.loads(block).get("mcpServers", {}))
    assert config == {"mcpServers": readme_servers}


def test_config_exits_one_when_the_store_is_missing(tmp_path: Path) -> None:
    assert SCRIPT.is_file(), "Missing MCP config script."
    script = tmp_path / "scripts" / SCRIPT.name
    script.parent.mkdir()
    shutil.copyfile(SCRIPT, script)

    run = run_config(script, ROOT)
    assert run.returncode == 1, run.stderr
    assert run.stdout == ""
    assert run.stderr == f"Store file is missing at {tmp_path.resolve() / STORE}.\n"
