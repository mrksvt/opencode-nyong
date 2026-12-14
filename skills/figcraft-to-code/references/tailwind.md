# Tailwind CSS reference

## Which version is in the project

Check `package.json` (`tailwindcss`) and how CSS is imported:

- `@import "tailwindcss";` → **v4**
- `@tailwind base;` / `@tailwind components;` / `@tailwind utilities;` → **v3**

This matters because `inspect.code {language:"tailwind"}` always emits **v4** utilities. On a v3 project the output still tells you the measurements, but the class names must be translated with the table below, or the page silently loses styling (unknown classes are ignored, not errors).

## Setup per target

### v4, existing build

`app.css`:

```css
@import "tailwindcss";

@theme static {
  --color-primary: #059669;
  --color-surface: #f5f7f6;
  --radius-card: 16px;
  --radius-panel: 24px;
  --font-sans: "Inter", ui-sans-serif, system-ui, sans-serif;
}
```

Generate that block from the design instead of typing it: `variable.export {format:"tailwind"}` returns exactly this shape, with names matching the utilities `inspect.code` emitted.

### v3, existing build

`tailwind.config.ts` — the `@theme` block has to become `theme.extend`:

```ts
export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: { primary: "#059669", surface: "#f5f7f6" },
      borderRadius: { card: "16px", panel: "24px" },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"] },
      boxShadow: { card: "0 8px 24px rgb(11 18 32 / 0.15)" },
    },
  },
};
```

A `@theme` token named `--color-primary` becomes `primary`; `--radius-card` becomes `borderRadius.card`; `--text-body` becomes `fontSize.body`; `--shadow-panel` becomes `boxShadow.panel`.

### Static HTML + Tailwind CDN (no build step, default for empty projects)

v4 browser build — tailored tokens are possible:

```html
<script src="https://cdn.jsdelivr.net/npm/@tailwindcss/browser@4"></script>
<style type="text/tailwindcss">
  @theme {
    --color-primary: #059669;
    --radius-card: 16px;
  }
</style>
```

v3 CDN (`cdn.tailwindcss.com`) takes a JS config instead:

```html
<script src="https://cdn.tailwindcss.com"></script>
<script>tailwind.config = { theme: { extend: { colors: { primary: "#059669" } } } };</script>
```

The CDN build is for prototypes and single pages. If the page will grow, say so and recommend the real build.

## FigCraft → Tailwind cheatsheet

| Design | Tailwind |
|---|---|
| Auto layout horizontal/vertical, gap | `flex` / `flex-col` + `gap-*` (gap ÷ 4 = class number: 16px → `gap-4`) |
| Padding `[0,24,0,24]`, `[16,20,16,20]` | `px-6`, `py-4 px-5` |
| Fill width / height | `w-full`, `self-stretch` / `flex-1` |
| Hug contents | `w-fit`, `inline-flex` |
| Fixed width 343px | `w-[343px]` (or `w-full max-w-[343px]` on narrow screens, matching the design) |
| Frame with fixed height 900 | `min-h-[900px]` — a frame height is a minimum, not `h-` |
| Corner radius 16 / 24 | `rounded-card` / `rounded-panel` (tokens) or `rounded-2xl` / `rounded-3xl` |
| Drop shadow `0 8 24 rgba(0,0,0,.15)` | `shadow-[0_8px_24px_rgba(0,0,0,0.15)]` or a `--shadow-*` token |
| Border per side | `border-b`, `border-l`; `border-x` for both sides |
| Opacity 48% on a colour | `bg-primary/50` |
| Text 14/20, weight 600 | `text-sm font-semibold` (verify against tokens; do not assume the scale matches exactly) |
| Grid of cards, 3 columns | `grid grid-cols-1 gap-6 md:grid-cols-3` — only if the design or annotations state the breakpoint |
| Background image with cover | `bg-cover bg-center` + `bg-[url('/assets/figcraft/<hash>.png')]` |

Prefer arbitrary values over a wrong scale step: `w-[343px]` beats forcing `w-80` (320px) and shifting everything else. A token the design defines always beats both.

## v4 → v3 class translation

Use when the project is on v3 and `inspect.code` emitted v4 classes.

| v4 | v3 |
|---|---|
| `size-4` | `w-4 h-4` |
| `shadow-xs` | `shadow-sm` |
| `shadow-sm` | `shadow` |
| `rounded-xs` | `rounded-sm` |
| `rounded-sm` | `rounded` |
| `outline-hidden` | `outline-none` |
| `bg-linear-to-r` | `bg-gradient-to-r` |
| `bg-linear-45` | `bg-gradient-to-br` (or an inline `linear-gradient`) |
| `ring` (1px) | `ring-1` |
| `ring-*` default colour currentColor | set the colour explicitly (`ring-primary`) — v3 defaults to blue-500 |
| `border` default currentColor | set `border-<colour>` — v3 defaults to gray-200 |
| `text-shadow-*`, `inset-shadow-*`, `mask-*` | no equivalent: write the CSS by hand |
| `*:p-2` (child variant) | `[&>*]:p-2` |
| `not-*` variant | `[&:not(...)]` |
| `container` with max-width config | `mx-auto max-w-*` per breakpoint |

`text-sm`, `p-4`, `gap-6`, `rounded-lg`, `shadow-lg` keep their meaning in both.

## Pitfalls

- Preflight zeroes heading and list styles: an `<h1>` in the design needs explicit size/weight, not browser defaults.
- `space-y-*` and `divide-*` rely on sibling selectors; a wrapper element silently breaks them — prefer `gap` on the flex parent.
- Fixed heights bite at other viewports. `min-h-*` plus content flow matches how the design was built (auto layout grows).
- Images inside auto layout with `Hug` were exported at one size; give them `w-full h-auto` and the design's aspect ratio rather than the exported pixel size.
- `@theme static` emits every token even when unused; that is wanted for a design system, unnecessary for a one-page prototype.
