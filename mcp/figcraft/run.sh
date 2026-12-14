#!/usr/bin/env bash
# FigCraft MCP bridge for opencode.
#
# Speaks MCP on stdio to a running FigCraft window through its control channel, so every
# edit an agent makes shows up live in the app. Starts the app itself (with its control
# channel and file access confined to FIGCRAFT_ROOT) when it is not running yet.
#
#   FIGCRAFT_CONTROL_PORT  control-channel port (default 7979; keep in sync with opencode.json)
#   FIGCRAFT_ROOT          folder agents may read and write (default: the figcraft repo)
#   FIGCRAFT_BIN           the app (default ~/.local/bin/figcraft)
#   FIGCRAFT_CLI           the CLI that serves MCP (default ~/.local/bin/figcraft-cli)
#   FIGCRAFT_CONTROL_DIR   where the app writes <port>.token, if overridden
#   FIGCRAFT_ALLOW_SERVER  the server the confined app may still publish to (default wss://figcraft.greenwaste.id/)
#   FIGCRAFT_EXPORT_ROOT   a folder agents may also write to, for exports (default ~/Pictures)
set -u
PORT="${FIGCRAFT_CONTROL_PORT:-7979}"
TOKEN_DIR="${FIGCRAFT_CONTROL_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/FigCraft/control}"
TOKEN_FILE="$TOKEN_DIR/$PORT.token"
BIN="${FIGCRAFT_BIN:-$HOME/.local/bin/figcraft}"
CLI="${FIGCRAFT_CLI:-$HOME/.local/bin/figcraft-cli}"
ROOT="${FIGCRAFT_ROOT:-$HOME/Documents/Github/figcraft}"
LOG="$HOME/.figcraft-mcp/app.log"

log() { echo "figcraft-mcp: $*" >&2; }
listening() { [ -f "$TOKEN_FILE" ] && (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; }

[ -x "$CLI" ] || { log "figcraft-cli not found at $CLI (set FIGCRAFT_CLI)"; exit 1; }

if ! listening; then
  if [ -x "$BIN" ]; then
    log "starting $BIN --control $PORT"
    setsid "$BIN" --control "$PORT" \
      --automation-read-root "$ROOT" --automation-write-root "$ROOT" \
      --automation-write-root "${FIGCRAFT_EXPORT_ROOT:-$HOME/Pictures}" \
      --automation-allow-server "${FIGCRAFT_ALLOW_SERVER:-wss://figcraft.greenwaste.id/}" \
      </dev/null >"$LOG" 2>&1 9>&- &
    for _ in $(seq 1 120); do listening && break; sleep 0.5; done
    listening || { log "the app is not listening yet; see $LOG"; exit 1; }
  else
    log "start FigCraft yourself: figcraft --control $PORT --automation-read-root $ROOT --automation-write-root $ROOT"
    exit 1
  fi
fi

exec "$CLI" mcp --attach "$PORT"
