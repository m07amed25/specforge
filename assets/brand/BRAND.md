# SpecForge — Brand Guidelines

A concise usage guide for the **SpecForge** identity (**Forge Channel** mark + custom geometric **SPECFORGE** wordmark).

## The Mark

Two precision-milled ingots interlock in 180° rotational symmetry across a 45° negative-space forge channel:
- **Upper ingot (Forged Charcoal / Alabaster)**: disciplined Spec Kit specification.
- **Lower ingot (Forge Ember)**: molten autonomous execution and parallel quality gates.

All master SVGs are 100% pure geometric vector paths (zero live `<text>`, zero filters, zero rasters, audited at 100/100).

## Colour Palette

| Swatch | Name | HEX | RGB | Approx. CMYK | Role |
|---|---|---|---|---|---|
| ⬛ | **Forged Charcoal** | `#111827` | `17, 24, 39` | `56, 38, 0, 85` | Primary ink & light-mode upper ingot / `SPEC` |
| 🟧 | **Forge Ember** | `#EA580C` | `234, 88, 12` | `0, 62, 95, 8` | Primary brand accent & light-mode lower ingot / `FORGE` |
| 🟠 | **Bright Ember** | `#F97316` | `249, 115, 22` | `0, 54, 91, 2` | Dark-mode accent (`#0B1120` / `#0D1117` surfaces) |
| ⬜ | **Crisp Alabaster** | `#F8FAFC` | `248, 250, 252` | `2, 1, 0, 1` | Dark-mode primary ink (`SPEC` & upper ingot) |

## Lockups & Files

| Use Case | Light Background | Dark Background |
|---|---|---|
| **Horizontal lockup (primary)** | `specforge-horizontal-light.svg` | `specforge-horizontal-dark.svg` |
| **Stacked lockup** | `specforge-stacked-light.svg` | `specforge-stacked-dark.svg` |
| **Symbol only** | `specforge-symbol-color.svg` | `specforge-symbol-dark.svg` |
| **Small-size cut (16–24 px)** | `specforge-symbol-small.svg` | `exports/symbol/favicon.svg` |
| **Wordmark only** | `specforge-wordmark-light.svg` | `specforge-wordmark-dark.svg` |
| **One-colour** | `specforge-symbol-black.svg` / `specforge-symbol-ember.svg` | `specforge-symbol-white.svg` |
| **Web / App icons** | `exports/symbol/` (`favicon.ico`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `site.webmanifest`) | Same |
| **README Hero Banner (`1280×380`)** | `specforge-banner-light.svg` | `specforge-banner-dark.svg` |
| **GitHub Social Preview (`1280×640`)** | `specforge-social-preview.png` | Built for dark canvas |

## Clear Space & Minimum Sizes

- **Clear space**: Maintain at least **`0.25 × symbol height`** of empty space on all sides of the symbol or lockup.
- **Minimum digital size**: Symbol **`16 px`** (use `specforge-symbol-small.svg` below 24 px); horizontal lockup **`140 px`** wide.
- **Minimum print size**: Symbol **`8 mm`**; horizontal lockup **`30 mm`** wide.

## Misuse (Do Not)

- Do not rotate, skew, stretch, or break the 45° angle geometry.
- Do not add drop shadows, outer glows, gradients, or outlines around the mark.
- Do not place the light-mode lockup (`#111827`) on dark surfaces or the dark-mode lockup (`#F8FAFC`) on light surfaces.
- Do not retype the wordmark in an arbitrary font — use the outlined SVG lockups.
