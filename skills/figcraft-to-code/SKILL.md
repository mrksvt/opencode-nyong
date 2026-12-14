---
name: figcraft-to-code
description: Converts a FigCraft design (frame, component, whole page) into working code in the target styling stack — Tailwind CSS, Bootstrap 5, plain CSS, HTML or React/Next. Use this skill whenever someone asks to turn a FigCraft design into code, implement a FigCraft frame in a codebase, generate a page/component from a .figcraft file, "bikin kode dari desain", "implement desain figcraft", "convert figcraft to html/react/tailwind/bootstrap", "codify this design", "pixel-perfect dari FigCraft", or when a design and a repository have to be brought together with visual verification. Also use it when the ask is only partially about FigCraft but the source of truth is a design file, and when a pipeline Executor work package implements a design.
---

# FigCraft → code

The design file is the specification. Code is written from the values FigCraft stores (`explicit`, `tokens`, `assets`, `responsive`), not from a picture of it. A screenshot is only for verification at the end.

Paths written `scripts/…` or `references/…` are relative to this skill's directory.

## If an orchestrator pipeline called you

Inside a Planner → Executor → QC → Auditor → Reviewer pipeline, this skill is the Executor's tool for one design-sourced WP. Then:

- The WP decides scope: file list, frame/node id, route, viewport. Do not build another frame and do not touch files outside the list.
- Do not flip WP status and do not write the QC report. The Executor leaves the WP at `qc`.
- Write design evidence into `### Log WP-N (Executor)`, from real command output:

```markdown
### Design evidence
- frame: <name> (<node id>), viewport <w>x<h>
- inspect.code: <language used>
- compare_design: total=<n> changedPercent=<x> sameSize=<true|false>
- assets: <exported files>
- approx: <properties with no CSS equivalent>
```

- `total: 0` means "no layer differs on ≥2% of its pixels", not identical. Never report a comparison you did not run.
- The design file is read-only here too. `set_properties`, `create_node` and `sync_mappings {direction:"import"}` need the human's approval even when acceptance is close.
- The MCP channel is shared: do not run `disable.sh` mid-pipeline; the orchestrator closes it at the end.
- No frame id in the WP → stop and ask, do not pick one.
- Stages, evidence rules and routing: skill `Orchestrator`, section "Delivery bersumber desain FigCraft".

## 1. Open the design channel

FigCraft's tools live behind an MCP server that stays disabled between tasks. Inside a pipeline the orchestrator already turned it on, so this is a no-op then — run it anyway when unsure.

```sh
/home/mrksvt/.config/opencode/skills/figcraft/scripts/enable.sh
```

Tools appear as `tools.figcraft.*` (e.g. `design_context`, `inspect.code`, `export_assets`, `compare_design`). If the namespace is still missing, ask the user to run `/reload`, then retry — do not edit `.figcraft` files by hand.

Read the design before touching any code:

```js
await tools.figcraft.design_context({});            // selection, or the page when nothing is selected
await tools.figcraft.design_context({ ids: [frameId] });  // a specific frame
```

- `target.source === "page"` means nothing was selected: ask which frame to build unless the whole page is the deliverable.
- If the result has `truncated`, read the parts you need with `ids` — do not build from a partial tree.
- A layer with `childCount` instead of `children` is a connected component: use its `code` and do not rebuild its inside ([§5](#5-components-variants-and-reuse)).

## 2. Pick the stack

Precedence, highest first:

1. What the user said ("pakai Bootstrap", "Tailwind", "HTML statis", "React").
2. What the project already is. Run the bundled detector rather than guessing from a few files:

```sh
python3 <skill>/scripts/detect_stack.py <project-dir>
```

3. Neither, or an empty folder → **static HTML + Tailwind CDN**.

Then read exactly one reference file for that stack:

| Detected | Reference |
|---|---|
| React/Next + Tailwind (v3 or v4) | `references/tailwind.md` |
| HTML + Tailwind CDN | `references/tailwind.md` |
| Bootstrap 5 | `references/bootstrap.md` |
| HTML + plain CSS | `references/plain-css.md` |

Never install a framework to satisfy this skill. If the project has no Tailwind but the user asked for Tailwind, ask before adding a build dependency; the CDN route exists precisely to avoid that.

## 3. Get the code FigCraft already knows how to write

Do not re-derive spacing and colours by hand when a generator exists. `inspect.code` writes the layer tree in the platform's own terms:

| What | Call |
|---|---|
| Page as React + Tailwind v4 | `run_command {command:"inspect.code", params:{id:<frame>, language:"tailwind"}}` |
| Page as HTML | `run_command {command:"inspect.code", params:{id:<frame>, language:"html"}}` |
| Page as CSS | `run_command {command:"inspect.code", params:{id:<frame>, language:"css", unit:"rem"}}` |
| Component as React/Vue | `run_command {command:"inspect.code", params:{id:<component>, language:"react"\|"vue"}}` |
| Mobile-first React + Tailwind | `run_command {command:"inspect.code", params:{id:<desktop frame>, language:"tailwind", mobile:<mobile frame id>}}` |
| Tokens as Tailwind `@theme` | `run_command {command:"variable.export", params:{format:"tailwind"}}` |
| Tokens as CSS custom properties | `run_command {command:"variable.export", params:{format:"css"}}` |

Language ids reachable here: `css`, `html`, `react`, `leptos`, `vue`, `tailwind`, `swiftui`, `compose`, `arkui`, `flutter`, `uno`, `raw`. There is no Bootstrap generator — that is the one stack where you translate, using the mapping table in `references/bootstrap.md`.

Generated code is a draft, not the deliverable. It does not know the project's component names, file layout, lint rules or design tokens, and it may inline values that should become tokens. Treat it as the measurement, then rewrite into the project's style.

## 4. Translate the design facts

- `explicit` is the specification. `derived` is what layout computed at that width — reproduce it with the platform's layout (flex/grid), not with hard-coded coordinates. Absolute positioning is right only for genuinely freeform art; say so in the report when you use it.
- Auto layout → flex with `gap`; padding → padding; `Fill` → `flex-1`/`w-full`; `Hug` → `w-fit`/`inline-flex`. A fixed height on a frame is a minimum height in the browser, not `height`.
- `tokens` win over literal values: use the project's token with that `codeSyntax`/`name`, else the exported token, else the resolved value (and list the fallback).
- `unsupported` entries have no direct CSS equivalent. Get as close as the platform allows and list every one in the report. Never drop one silently.
- Fonts are never exported. Check `fonts[].installed`; if the family is not available, say it, and use it anyway only if the project can load it (or choose the design's stated fallback).
- `responsive`: build other sizes only when `responsive.explicit` is true or annotations state them. Otherwise do not invent breakpoints — report that the file states none.
- `missing` and the page's annotations say what the design does not decide (hover, empty state, behaviour). Build what is stated; ask or report an assumption instead of inventing.

## 5. Components, variants, and reuse

1. `component_mappings {unmapped: true}` lists design components with no code counterpart. Search the project before creating anything — an existing `Button` with a matching API is the right answer.
2. A layer that carries `code` is connected (`codeConnect`): write that snippet with its `importPath`, follow its `notes`, and skip its children.
3. If the repository has `figcraft.connect.json`, `component_mappings` should already show those mappings. If it does not, ask the user before `sync_mappings {direction:"import", path:"<abs path>"}` — it edits the design.
4. Component properties become props: variant → string union/enum, boolean → flag, text → string, instance swap → node/children. Instance overrides become the values passed at each call site. The generator already does this; keep the shape and rename to project conventions.
5. Repeated markup in the design is a sign the code needs a component too — but only create one when the design has it as a component. Do not invent abstractions the designer did not make.

## 6. Assets and icons

```js
await tools.figcraft.export_assets({ ids: [...], dir: "<project>/public/assets/figcraft" });
```

- Write into the project's asset folder, use the returned files — never a screenshot or a redrawn stand-in.
- Apply each `adjustments` entry (crop, rotation, filters, opacity) in code; `skipped` must be reported.
- Vector icons arrive as SVG. If the project uses an icon library (Lucide, Bootstrap Icons) and one icon matches the design exactly, reuse it; otherwise use the exported SVG. Do not substitute an "almost similar" glyph.

## 7. Verify before claiming done

1. Run the project's own gates (in this repo, for example: `npx tsc --noEmit` and `npm run build`); never report PASS without the real output.
2. Start the app, then capture at the frame's CSS size and compare:

```sh
node <skill>/scripts/shot.mjs --url http://localhost:3000/x --width 1440 --height 900 --out /tmp/shot.png
```

```js
await tools.figcraft.compare_design({ id: <frameId>, image: "/tmp/shot.png" });
```

3. Fix what `differences` names (largest first), recapture, repeat. `total: 0` means "no layer differs on ≥2% of its pixels", not "identical". `capture.sameSize: false` means the viewport was wrong — fix that before chasing anything else.
4. Without a browser tool, say the result was not compared against the design. Never imply it was.
5. Delete captures afterwards.

## 8. Report

Use this shape, filling only what is true:

```markdown
## Built
- <files, components, route>

## Reused
- <design component → project component>

## Approximated
- <unsupported property → what the platform does instead>

## Assumed
- <missing/annotation gap → what you chose, or the question you still need answered>

## Verified
- gate: <command → result>
- compare_design: total=<n>, changedPercent=<x> (viewport <w>×<h>)

## Not checked
- <anything left unverified, and why>
```

## Guardrails

- Read-only on the design: no `set_properties`, `create_node`, or `sync_mappings {direction:"import"}` without explicit approval.
- Do not restyle to match framework defaults. Bootstrap's reboot and Tailwind's preflight must be overridden toward the design, not the other way round.
- Do not add dependencies, breakpoints, states or animations the design does not ask for. Ask when it is a product decision.
- Match existing project conventions (folder, naming, import aliases, formatting) over your own taste.
- Work one frame at a time on a multi-frame page; report per frame.
- When the work is finished, run `.../figcraft/scripts/disable.sh`.
