# HTML + plain CSS reference

The most faithful target: every value the design stores can be written as CSS without a framework translating it. It is also the easiest to turn into an unmaintainable pile, so spend the structure effort up front.

## Starting point

```js
await tools.figcraft.run_command({ command: "inspect.code", params: { id: frame, language: "html", unit: "rem" } });
await tools.figcraft.run_command({ command: "inspect.code", params: { id: frame, language: "css",  unit: "rem" } });
await tools.figcraft.run_command({ command: "variable.export", params: { format: "css" } });
```

The generated CSS is per-layer and absolute-ish. Rewrite it into layout rules for the containers and let text flow. A page that positions every layer with `position:absolute; left:…` will never resize; the design's auto layout is the flex/grid information you need.

## Structure

```html
<style>
  :root { /* tokens only */ }
  /* reset, layout, components, utilities — in that order */
</style>
```

- Tokens on `:root` from `variable.export {format:"css"}`; other modes become `[data-theme="dark"]` blocks.
- One stylesheet, sections in cascade order: reset → base typography → layout → components → utilities → media queries.
- Class names follow the project if it has a convention. If it has none, use a block-prefix (`gw-card`, `gw-card__title`) so two teams' CSS cannot collide.
- No `!important` to win a fight; fix the specificity instead.

## FigCraft → CSS

| Design | CSS |
|---|---|
| Auto layout horizontal, gap 16, padding `[0,24]` | `display:flex; gap:16px; padding-inline:24px;` |
| Auto layout vertical, `mainAlign` center | `display:flex; flex-direction:column; justify-content:center;` |
| Fill | `flex:1 1 0; min-width:0;` (or `width:100%`) |
| Hug | `width:fit-content;` |
| Fixed 1440×900 frame | `width:1440px; min-height:900px;` and a wrapper that behaves at other widths |
| Corner radius 24 | `border-radius:24px;` (token: `var(--radius-panel)`) |
| Shadow 0 8 24 rgba(0,0,0,.15) | `box-shadow:0 8px 24px rgb(0 0 0 / .15);` |
| Per-side stroke 1px | `border-bottom:1px solid var(--color-border);` |
| Text 14/20 600 | `font-size:14px; line-height:20px; font-weight:600;` |
| Letter spacing -0.2 | `letter-spacing:-0.2px;` |
| Opacity on a fill | `background:color-mix(in srgb, var(--color-primary) 50%, transparent);` |
| Image fill `cover` | `background-size:cover; background-position:center;` |
| Grid 3 columns | `display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:24px;` |

Use `px` where the design is in pixels; generated `rem` output is good when the project sets a root font-size and wants rem. Do not mix the two for the same scale.

## Responsiveness

Only when the design states it (`responsive.explicit`) or annotations do. The file's frames give you real layouts at those widths — read each one with `design_context {ids:[…]}` and write media queries at the widths the frames use, not at invented breakpoints.

```css
@media (max-width: 767px) { … }
```

Mobile frames are usually `390` wide; a `max-width:767px` query around that layout is an assumption, so name it in the report.

## Pitfalls

- `box-sizing` — a reset (`*,*::before,*::after{box-sizing:border-box}`) makes padding behave like the design's frame sizing. Without it, every padded fixed-width box is too wide.
- `min-width:0` on flex children, otherwise long text refuses to shrink and the layout overflows instead of wrapping like the design does.
- A fixed `height` from a frame clips content once fonts differ; use `min-height` unless the design truly crops.
- Line height: FigCraft stores px line heights; converting to unitless (`20/14 = 1.43`) keeps text readable when size changes, but use the px value when the design fixes it.
- Fonts: the file names families it does not ship. Load them (`@font-face`) or declare the fallback stack and report the substitution.
- SVG icons exported as files: use `<img>` when the icon is static; inline the SVG when the design recolours it (currentColor) or animates parts.
- Print/contrast edge cases (disabled, focus, hover) are not in a static frame — implement focus-visible at least, and say which states were guessed.
