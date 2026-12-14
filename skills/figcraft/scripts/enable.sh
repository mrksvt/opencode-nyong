#!/usr/bin/env bash
# Enable the figcraft MCP server (global opencode config) for this task.
# OpenCode watches its config and reconnects MCP servers on save.
set -euo pipefail
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/opencode/opencode.json"
python3 - "$CONFIG" <<'PY'
import json
import sys

path = sys.argv[1]
with open(path) as handle:
    config = json.load(handle)
servers = config.setdefault("mcp", {}).setdefault("servers", {})
server = servers.setdefault(
    "figcraft",
    {
        "type": "local",
        "command": ["/home/mrksvt/.figcraft-mcp/run.sh"],
        "environment": {
            "FIGCRAFT_CONTROL_PORT": "7979",
            "FIGCRAFT_ROOT": "/home/mrksvt/Documents/Github/figcraft",
            "FIGCRAFT_BIN": "/home/mrksvt/.local/bin/figcraft",
            "FIGCRAFT_CLI": "/home/mrksvt/.local/bin/figcraft-cli",
        },
    },
)
server["disabled"] = False
with open(path, "w") as handle:
    json.dump(config, handle, indent=2)
    handle.write("\n")
print("figcraft MCP enabled")
PY
