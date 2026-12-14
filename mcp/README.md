# MCP servers

Tiga MCP server yang dipakai bersama opencode. Semua registrasi masuk ke `~/.config/opencode/opencode.json` di blok `mcp.servers`.

| Server | Tipe | Berkas | Butuh |
|--------|------|--------|-------|
| `whatsvault-release` | local (stdio) | `whatsvault-release/server.py` | `mcp[cli]`, `gh` login, repo WhatsVault |
| `figcraft` | local (stdio bridge) | `figcraft/run.sh` | app FigCraft + `figcraft-cli` (lihat di bawah) |
| `gemini-notebook-api` | remote (HTTP bridge) | `gemini-notebook-api/notebook-mcp-proxy` | `gcloud` ADC dengan scope Notebook |

## `whatsvault-release`

Rilis WhatsVault: preflight, changelog, GitHub Release dari 4 APK, kirim ke Telegram.

```bash
python3 -m pip install --user "mcp[cli]"
MCP_DIR="$HOME/.config/opencode/mcp/whatsvault-release"
mkdir -p "$MCP_DIR"
cp whatsvault-release/server.py whatsvault-release/telegram.token.example "$MCP_DIR/"
test -f "$MCP_DIR/telegram.token" || cp "$MCP_DIR/telegram.token.example" "$MCP_DIR/telegram.token"
chmod 600 "$MCP_DIR/telegram.token"   # isi token bot; file ini jangan di-commit
```

Env: `WV_REPO`, `WV_TELEGRAM_CHANNEL` (default `@whatsvault_ch`), `WV_TELEGRAM_TOKEN_FILE`, `TELEGRAM_BOT_TOKEN_WHATSVAULT`.

## `figcraft`

Bridge stdio ke jendela FigCraft yang sedang jalan via control channel (port 7979), jadi setiap edit agent langsung tampil di app. Script menyalakan app sendiri kalau belum ada.

```bash
mkdir -p "$HOME/.figcraft-mcp"
install -m 755 figcraft/run.sh "$HOME/.figcraft-mcp/run.sh"
```

Butuh `~/.local/bin/figcraft` (app) dan `~/.local/bin/figcraft-cli`. Kalau belum ada, set `FIGCRAFT_BIN` / `FIGCRAFT_CLI`.

Env: `FIGCRAFT_CONTROL_PORT` (default 7979), `FIGCRAFT_ROOT` (root baca/tulis, default repo figcraft), `FIGCRAFT_CONTROL_DIR`, `FIGCRAFT_ALLOW_SERVER` (default `wss://figcraft.greenwaste.id/`), `FIGCRAFT_EXPORT_ROOT` (default `~/Pictures`). Token kontrol dibaca dari `~/.config/FigCraft/control/<port>.token`, tidak pernah ditulis script.

## `gemini-notebook-api`

Proxy HTTP lokal yang mem-mint ulang bearer token ADC (umur ~1 jam) untuk `https://notebook.googleapis.com/mcp`, lalu meneruskan request MCP ke sana.

```bash
install -m 755 gemini-notebook-api/notebook-mcp-proxy "$HOME/.local/bin/notebook-mcp-proxy"
notebook-mcp-proxy &   # default 127.0.0.1:8899
```

Butuh `gcloud auth application-default login` dengan scope Notebook. Env: `NOTEBOOK_PROJECT` (default `portfolio-476400`), `NOTEBOOK_PROXY_PORT` (default `8899`).

## Registrasi `opencode.json`

```jsonc
{
  "mcp": {
    "servers": {
      "whatsvault-release": {
        "type": "local",
        "command": ["python3", "/home/USER/.config/opencode/mcp/whatsvault-release/server.py"]
      },
      "figcraft": {
        "type": "local",
        "command": ["/home/USER/.figcraft-mcp/run.sh"],
        "environment": {
          "FIGCRAFT_CONTROL_PORT": "7979",
          "FIGCRAFT_ROOT": "/home/USER/Documents/Github/figcraft",
          "FIGCRAFT_BIN": "/home/USER/.local/bin/figcraft",
          "FIGCRAFT_CLI": "/home/USER/.local/bin/figcraft-cli"
        },
        "disabled": false
      },
      "gemini-notebook-api": {
        "type": "remote",
        "url": "http://127.0.0.1:8899/mcp"
      }
    }
  }
}
```

Ganti `/home/USER` dengan path kamu. `gemini-notebook-api` butuh proxy jalan dulu (systemd user unit atau `&` saat login).
