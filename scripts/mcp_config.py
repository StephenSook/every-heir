"""Print the MCP client config with absolute paths for this clone.
Exit with an error if the store file is missing.

    uv run python scripts/mcp_config.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    database = ROOT / "data" / "every-heir.rl"
    if not database.is_file():
        print(f"Store file is missing at {database}.", file=sys.stderr)
        return 1

    servers = {
        "every-heir": {
            "command": "relate",
            "args": ["serve", "--mcp", "stdio", "--read-only", "--database", str(database)],
            "env": {"DO_NOT_TRACK": "1"},
        },
        "every-heir-entry": {
            "command": "uv",
            "args": ["run", "--directory", str(ROOT), "everyheir", "mcp"],
            "env": {"DO_NOT_TRACK": "1"},
        },
    }
    print(json.dumps({"mcpServers": servers}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
