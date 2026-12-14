---
name: piper-tts
description: Local offline text-to-speech via Piper. Speak short status updates, read results aloud, or generate WAV files without network. Use when the user asks to speak, TTS, read aloud, voice output, or generate audio from text.
---

# Piper TTS

Local offline Indonesian TTS powered by Piper.

## Requirements

- Package: `pip install piper-tts`
- Binary: `piper` on PATH (or use the `piper` Python module)
- Default model: `/opt/piper-models/id/id_ID-news_tts-medium.onnx`
- Config: `/opt/piper-models/id/id_ID-news_tts-medium.onnx.json`

## Env overrides

- `PIPER_MODEL` — path to `.onnx`
- `PIPER_CONFIG` — path to `.onnx.json`
- `PIPER_OUTPUT_DIR` — output directory for WAV files (default `/tmp/piper-tts`)

## MCP server

Registered in Codex as `piper-tts`:

```toml
[mcp_servers.piper-tts]
command = "python"
args = ["/home/mrksvt/.codex/skills/piper-tts/mcp-server.py"]
```

## Tools

- `speak_text` — synthesize text to a WAV file and return the path
- `list_voices` — list available Piper models under `/opt/piper-models`
- `get_model_info` — show active model/config paths

## CLI smoke

```bash
piper --model /opt/piper-models/id/id_ID-news_tts-medium.onnx \
  --config /opt/piper-models/id/id_ID-news_tts-medium.onnx.json \
  --output_file /tmp/piper-tts/smoke.wav <<'EOF'
Halo dari Piper TTS.
EOF
```
