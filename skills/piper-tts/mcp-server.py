#!/usr/bin/env python3
"""Piper TTS MCP server for Codex CLI."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

DEFAULT_MODEL = Path("/opt/piper-models/id/id_ID-news_tts-medium.onnx")
DEFAULT_CONFIG = Path("/opt/piper-models/id/id_ID-news_tts-medium.onnx.json")
DEFAULT_OUT = Path(os.environ.get("PIPER_OUTPUT_DIR", "/tmp/piper-tts"))
MODELS_ROOT = Path("/opt/piper-models")

app = Server("piper-tts")


def resolve_model() -> tuple[Path, Path]:
    model = Path(os.environ.get("PIPER_MODEL", str(DEFAULT_MODEL))).expanduser()
    config_env = os.environ.get("PIPER_CONFIG")
    config = Path(config_env).expanduser() if config_env else Path(str(model) + ".json")
    return model, config


def find_piper_cmd() -> list[str]:
    piper_bin = shutil.which("piper")
    if piper_bin:
        return [piper_bin]
    return ["python", "-m", "piper"]


def synthesize(text: str, output_file: Path | None = None) -> dict[str, Any]:
    text = (text or "").strip()
    if not text:
        raise ValueError("text is empty")

    model, config = resolve_model()
    if not model.exists():
        raise FileNotFoundError(f"model not found: {model}")
    if not config.exists():
        raise FileNotFoundError(f"config not found: {config}")

    DEFAULT_OUT.mkdir(parents=True, exist_ok=True)
    out = output_file or (DEFAULT_OUT / f"piper-{int(time.time() * 1000)}.wav")
    out = Path(out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)

    cmd = find_piper_cmd() + [
        "--model",
        str(model),
        "--config",
        str(config),
        "--output_file",
        str(out),
    ]
    proc = subprocess.run(
        cmd,
        input=text.encode("utf-8"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"piper failed ({proc.returncode}): {err}")
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"piper produced no audio: {out}")
    return {
        "path": str(out),
        "bytes": out.stat().st_size,
        "model": str(model),
        "config": str(config),
        "text": text,
    }


def list_models() -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    if not MODELS_ROOT.exists():
        return items
    for onnx in sorted(MODELS_ROOT.rglob("*.onnx")):
        cfg = Path(str(onnx) + ".json")
        items.append(
            {
                "model": str(onnx),
                "config": str(cfg) if cfg.exists() else "",
                "name": onnx.stem,
            }
        )
    return items


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="speak_text",
            description="Synthesize speech with local Piper TTS and write a WAV file.",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "Text to speak",
                    },
                    "output_file": {
                        "type": "string",
                        "description": "Optional WAV output path",
                    },
                },
                "required": ["text"],
            },
        ),
        Tool(
            name="list_voices",
            description="List available Piper models under /opt/piper-models",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="get_model_info",
            description="Show active Piper model and config paths",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any] | None) -> list[TextContent]:
    args = arguments or {}
    try:
        if name == "speak_text":
            out = args.get("output_file")
            result = synthesize(str(args.get("text", "")), Path(out) if out else None)
            return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]
        if name == "list_voices":
            result = {"voices": list_models()}
            return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]
        if name == "get_model_info":
            model, config = resolve_model()
            result = {
                "model": str(model),
                "config": str(config),
                "model_exists": model.exists(),
                "config_exists": config.exists(),
                "piper_cmd": find_piper_cmd(),
                "output_dir": str(DEFAULT_OUT),
            }
            return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]
        return [TextContent(type="text", text=json.dumps({"error": f"unknown tool: {name}"}))]
    except Exception as exc:  # noqa: BLE001 - surface tool errors to MCP client
        return [TextContent(type="text", text=json.dumps({"error": str(exc)}, ensure_ascii=False))]


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
