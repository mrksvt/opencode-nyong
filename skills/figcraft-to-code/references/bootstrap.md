# Bootstrap 5 reference

There is no Bootstrap generator in FigCraft. This is the one stack you translate by hand, so keep two things separate: **geometry** (spacing, radii, shadows, exact sizes — Bootstrap's scale will rarely match) and **Bootstrap's own components** (buttons, inputs, modals — those come with their own variables).

## What to read from the design

`inspect.code {language:"html"}` gives semantic structure; `inspect.code {language:"css"}` gives exact values; `variable.export {format:"css"}` gives the token set. Use all three. Bootstrap classes express layout; the exact values go into a small custom layer.

## Setup

```html
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css" rel="stylesheet">
<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js" defer></script>
```

For a build, import `bootstrap/scss/bootstrap` and override variables **before** the import (§Variables).

## Tokens → `--bs-*`

Design tokens belong on `:root`, and where Bootstrap reads a variable, point it at the token. Do not hard-code a second palette in utility classes.

```css
:root {
  /* design tokens from variable.export {format:"css"} */
  --gw-primary: #059669;
  --gw-surface: #f5f7f6;
  --gw-radius-card: 16px;
  --gw-shadow-card: 0 8px 24px rgb(11 18 32 / 0.15);

  /* Bootstrap reads these */
  --bs-primary: var(--gw-primary);
  --bs-primary-rgb: 5, 150, 105;      /* needed by bg-primary/opacity, focus rings */
  --bs-body-bg: var(--gw-surface);
  --bs-body-font-family: "Inter", system-ui, sans-serif;
  --bs-border-radius: var(--gw-radius-card);
  --bs-box-shadow: var(--gw-shadow-card);
}
```

`--bs-primary-rgb` cannot come from `var()` with a hex token — write the decimal triple, and keep it next to the token so the two stay in sync.

## Class mapping

| Design (Tailwind equivalent) | Bootstrap 5 |
|---|---|
| `flex` / `flex-col` | `d-flex` / `flex-column` |
| `items-center` / `justify-between` | `align-items-center` / `justify-content-between` |
| `flex-1` | `flex-grow-1` |
| `flex-wrap` | `flex-wrap` |
| `gap-1..5` (4, 8, 16, 24, 48px) | `gap-1..5` (**same scale** — 16px = `gap-3`) |
| `p-6` (24px) | `p-4` (24px) — the scales differ, count pixels not names |
| `px-5` (20px) | no step: `px-[20px]`-style custom class or inline style |
| `grid grid-cols-3 gap-6` | `d-grid` + `grid-template-columns: repeat(3, minmax(0,1fr))` in CSS, or `.row > .col-4` when equal columns and gutters match |
| `hidden md:block` | `d-none d-md-block` |
| `w-full max-w-[960px] mx-auto` | `container` (breakpoint max-widths differ; use a custom `.container` max-width if the design says 960) |
| `rounded-2xl` (16px) | `rounded-4` only if the design is 16px **and** the project's Bootstrap maps it there — otherwise a custom class |
| `shadow-lg` | `shadow`/`shadow-lg` values are Bootstrap's own; override with `--bs-box-shadow-lg` or a custom class |
| `text-sm` (14px) | `small` is 0.875em of the parent — set `font-size` in CSS if the design says exactly 14px |
| `font-semibold` | `fw-semibold` |
| `text-muted` | `text-body-secondary` (`text-muted` is deprecated and reads `--bs-secondary-color`) |
| `bg-white border` | `bg-white border` |
| `.btn` styling | `.btn` + `--bs-btn-*` variables (§Buttons) |
| `sr-only` | `visually-hidden` |
| `truncate` | `text-truncate` |

Bootstrap breakpoints: `sm` 576, `md` 768, `lg` 992, `xl` 1200, `xxl` 1400 — different from Tailwind's 640/768/1024/1280. Map a design's stated breakpoint to the nearest Bootstrap one and verify at the design's width, not at the Bootstrap one.

## Geometry Bootstrap cannot express

Most design systems do not land on Bootstrap's 8px-ish spacing and its radius/shadow values. Put the leftovers in one custom stylesheet, named after the design system, instead of scattering inline styles:

```css
.gw-card { border-radius: var(--gw-radius-card); box-shadow: var(--gw-shadow-card); padding: 24px; }
.gw-nav  { position: fixed; inset-inline: 50%; translate: -50% 0; bottom: 24px; }
```

A custom class for a card is clearer than eight utilities that almost match, and it keeps the design system changeable in one place.

## Buttons and form controls

Bootstrap's components carry their own metrics; rebind them rather than fighting with `!important`:

```css
.btn-primary {
  --bs-btn-bg: var(--gw-primary);
  --bs-btn-border-color: var(--gw-primary);
  --bs-btn-hover-bg: color-mix(in srgb, var(--gw-primary) 88%, black);
  --bs-btn-hover-border-color: color-mix(in srgb, var(--gw-primary) 88%, black);
  --bs-btn-active-bg: color-mix(in srgb, var(--gw-primary) 80%, black);
  --bs-btn-border-radius: 12px;
  --bs-btn-padding-y: 12px;
  --bs-btn-padding-x: 20px;
  --bs-btn-font-size: 14px;
}
.form-control { --bs-border-radius: 12px; padding-block: 10px; }
```

`bg-primary` alone also needs `--bs-primary` and `--bs-primary-rgb`; the `.btn-*` variables do not follow `--bs-primary` on their own.

## Pitfalls

- **Reboot resets.** Bootstrap normalises margins, headings, lists and `body` background. If the design has `h1` at 40px/1.1, write it — do not rely on `h1`'s default.
- **`.row` has negative gutters.** Content directly inside a `.row` shifts; always wrap in `.col-*`, or use `d-grid`/flex instead.
- **`container` max-widths are Bootstrap's.** A 1440px design with a 1200px content box needs `mx-auto` + explicit max-width, not `.container` at `xxl`.
- **`img` is `max-width: 100%`** by default — usually right; a design that overflows intentionally needs `max-width: none`.
- **`d-flex` + `gap-*`** is available in 5.x; older 5.0/5.1 lack full gap support. Check the installed version.
- **Utility classes are `rem`-based.** If the project sets `html { font-size: 62.5% }`, every Bootstrap gap and padding shrinks. Do not change root font-size to make one value match.
- **Icons:** use the exported SVG or Bootstrap Icons if the glyph matches exactly; do not approximate with a different icon name.
- **JS components** (dropdown, modal, offcanvas) need `bootstrap.bundle.min.js`; a design that shows an open dropdown needs the markup plus `show` classes to match the design state — that is a prototype detail, report it.
