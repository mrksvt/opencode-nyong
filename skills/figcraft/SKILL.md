---
name: FigCraft
description: Design and edit FigCraft documents in the FigCraft app (pages, frames, shapes, text, components, auto layout, styles, variables, prototyping). Use when the user mentions FigCraft, a .figcraft file, or asks to build, inspect, or change a design inside FigCraft. Loads the figcraft MCP tools on demand so no FigCraft window opens for other work.
---

# FigCraft

The `figcraft` MCP server is configured but kept `disabled` so a normal session never launches the FigCraft app. Enable it only while working on FigCraft, then disable it again.

## 1. Enable

```sh
/home/mrksvt/.config/opencode/skills/figcraft/scripts/enable.sh
```

OpenCode watches its config and reconnects MCP servers on save, so the app starts and tools appear without a restart. The bridge `/home/mrksvt/.figcraft-mcp/run.sh` starts the app itself (`figcraft --control 7979`) when port 7979 is not listening, confined to `/home/mrksvt/Documents/Github/figcraft`.

## 2. Confirm tools

Tools arrive as the Code Mode namespace `tools.figcraft.*` (for example `inspect_document`, `create_node`, `set_properties`, `screenshot`, `component.create`, `instance.create`, `design.audit`). Check with `search({ namespace: "figcraft" })` inside `execute`, or call one directly.

If the namespace is still missing on the next step, ask the user to run `/reload` and retry. Do not fall back to editing `.figcraft` files by hand.

## 3. Work

Follow the server instructions: coordinates are page units with y down, `create_node`/`set_properties` take x/y relative to the parent, auto-layout children are positioned by layout settings, and repeated UI belongs in components with instances. Verify with `inspect_document`, `get_node`, or `screenshot` before reporting success.

## 4. Disable

When the FigCraft work is finished or the user moves on:

```sh
/home/mrksvt/.config/opencode/skills/figcraft/scripts/disable.sh
```

Tell the user the MCP server is disabled again. The FigCraft window may stay open; closing it manually is safe. Never disable mid-task while tools are still needed.
