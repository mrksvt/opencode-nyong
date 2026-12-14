#!/usr/bin/env bash
# Disable the figcraft MCP server so new sessions do not launch the app.
set -euo pipefail
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/opencode/opencode.json"
python3 - "$CONFIG" <<'PY'
import json
import sys

path = sys.argv[1]
with open(path) as handle:
    config = json.load(handle)
server = config.get("mcp", {}).get("servers", {}).get("figcraft")
if server is None:
    raise SystemExit("figcraft server entry not found in " + path)
server["disabled"] = True
with open(path, "w") as handle:
    json.dump(config, handle, indent=2)
    handle.write("\n")
print("figcraft MCP disabled")
PY
