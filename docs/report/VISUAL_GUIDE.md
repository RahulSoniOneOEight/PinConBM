# Report visual guide

Notes for the `report-document` and `report-review` skills and for `report_kit/`. They make every
benchmark report look deliberate and stay readable, in any category. The Blue Tokai report
(`report_detailed_v3.html`) is the worked example.

## 1. Palettes (tokens, not hex in templates)

Templates and `render_tracked.py` use only CSS variables. A palette is a block of variables on
`[data-theme="…"]`; the reader switches palettes in the sidebar (choice kept in localStorage, wrapped
in try/catch). Ship three:

| Token | Estate (default, light) | Monsoon (light) | Espresso (dark) | Job |
|---|---|---|---|---|
| `--paper` | #F1F4EF | #F2F3F8 | #15110E | page background |
| `--card` | #FFFFFF | #FFFFFF | #201915 | cards, tables |
| `--sunken` | #E5EBE2 | #E6E8F2 | #2A211C | sidebar, group rows |
| `--rule` | #CBD5C8 | #CBD0E0 | #3B2F28 | borders |
| `--ink` / `--ink-2` / `--ink-3` | #13201A / #3B4A41 / #5A6A60 | #141A2E / #3B4361 / #5B6382 | #F4ECE3 / #CFC2B5 / #A39689 | text only |
| `--forest` (primary) | #1C4F3C | #283A8F | #E2B57B | headings accents, links |
| `--ochre` (accent) | #C27A12 | #D98612 | #7CC9B9 | the client brand's highlight |
| `--hero-a` → `--hero-b` | #1C4F3C → #0F2E23 | #283A8F → #141D52 | #2A1E17 → #0E0A08 | hero gradient |

**Brand (categorical) colours follow the entity in every palette.** C0 (the client) is always `--b0`,
C1 `--b1`, C2 `--b2`, in `competitors.json` order. Never cycle or re-rank them when a filter changes.

| | `--b0` | `--b1` | `--b2` |
|---|---|---|---|
| Light palettes | #2C5FC9 | #B5541A | #00957F |
| Dark palette | #5E8BF0 | #D07A2E | #1FAE93 |

Both sets pass the dataviz validator (lightness band, chroma floor, CVD ΔE ≥ 8, normal-vision floor,
contrast ≥ 3:1). For a 4th or 5th competitor, extend the ramp **and re-run the validator**:
`node validate_palette.js "<hexes>" --mode light` and `--mode dark --surface <card>`. A failing set is
not shipped.

**Status colours are reserved** for scorecard status and never reused as a brand or series colour:
Ahead `--st-ahead`, Parity `--st-parity`, Different `--st-diff`, Behind `--st-behind`, Not covered
`--st-nc`, each with a tint (`-t`) for backgrounds. Status never relies on colour alone: Behind gets an
outline, Not covered a 135° hatch, and every cell carries its parameter id and a title tooltip.

Do not use the cream + serif + terracotta look (#F4F1EA paper, clay accent): it reads as generic. Pick
palettes from the category's own world (estate greens, monsoon indigo with saffron, espresso and crema
for coffee; adapt for skincare, snacks, electronics).

## 2. Page structure and graphic devices

Use each device once, for a reason. One bold element per page (the hero); keep the rest quiet.

| Device | Where | Rule |
|---|---|---|
| **Hero band** | top of the report | Gradient from `--hero-a` to `--hero-b`, a faint contour-line pattern (repeating radial gradient at ≤10% alpha), the title as a claim ("Blue Tokai vs the specialty shelf"), meta line, pilot badge, and a **collage of the sampled creatives** (client in front, competitors tilted behind, brand colour dot + id on each). Never a stock image. |
| **Part bands** | before 01, 03, 07, A | Thick top rule, serif part name, one-line purpose. They group sections; they are not decoration. |
| **Dot-grid background** | page | `radial-gradient` dots at 5-6% alpha, 22 px grid. Removed in print. |
| **Card elevation** | cards, charts, tables | One soft shadow token (`--shadow`); no shadow stacking, no gradient washes on cards. |
| **Image overlays** | competitor profile banners, proof tiles, collage | Creative image `object-fit: cover`, bottom-to-top black gradient (0 → 70-80%), white text on the gradient only. Logos sit in a white circle. |
| **Accent edges** | At a glance columns, idea cards | 4 px top or left edge in primary/accent/status colour to code the card type. |

## 3. Visual components (built by the renderer, never hand-written by the model)

| Component | Use it for | Data it needs |
|---|---|---|
| **Annotated creative** | the client's main creative in Key findings | thumbnail, pins as `{n, x%, y%, kind: problem|note, title, text}` from the analysis (positions from the measures: OCR boxes, pack box). Red pins = problems, grey = notes. Max 6 pins. |
| **Contrast swatches** | any contrast finding | text colour, background colour (sampled from the frame), measured ratio, pass/fail against 3:1 (large) or 4.5:1 (body). Failing ratios in `--st-behind`. |
| **Proof tiles** | claim and proof | one tile per creative: image, ✓/✕ badge, the claim, the proof (or "no proof"). Replaces the proof bar. |
| **Status distribution bar** | top of the scorecard | counts per status, 2 px gaps between segments, hatch on Not covered. |
| **Status heat strip** | top of the scorecard | one square per parameter, grouped by theme, coloured by status, linked to its table row (`#sc-<id>`). |
| **Mini pictograms** | At a glance items | squares for "n of m" (brand colours), a contrast chip, or a Test/Stop chip. Size 12 px squares, never more than 6 marks. |
| **Positioning map** | brand vs market | brand dots in `--b*`, direct labels, axis ends labelled in words. |
| **Funnel bars + stage cards** | funnel stage | `--funnel-1..3` (one hue, light → dark). |
| **Profile banner** | competitor profiles | the standout creative as a 150 px banner with name and logo over the gradient. |

Chart choice by sample size (from the report spec): under 5 creatives per brand use pictograms,
annotated images, heat strips and tables; never percentage bars or scatter plots of prevalence. All
SVG colours go through `style="fill:var(--…)"`, never a hex `fill=` attribute, so palettes switch.

## 4. Typography

- Serif display (Fraunces) for the hero, part bands and section titles; sans (IBM Plex Sans, with
  Devanagari) for everything else. Both embedded as woff2.
- Sentence case for labels; avoid new all-caps eyebrows. Keep body text 15-17 px, line length under
  75 characters, captions 12.5-13.5 px.
- Numbers that matter (counts, ratios) in the sans at 600 weight; big stat numerals in the serif.

## 5. Accessibility, motion and print

- Text contrast ≥ 4.5:1 on `--card` and `--paper` in every palette; white text only over the image
  gradient or a dark fill.
- Keyboard focus visible on the palette switcher, heat-strip squares, filters and links.
- One animation family only (reveal + count-up), disabled under `prefers-reduced-motion`. Final values
  are in the markup; JS zeroes them only after it runs.
- Print: hide the sidebar, filters and palette switcher, drop the dot grid, show bars at full width,
  open every creative note on `beforeprint`, avoid page breaks inside the hero and annotated creative.
- Mobile (≤ 900 px): hero, annotated creative and heat strip stack to one column; part labels hidden in
  the menu; tables scroll inside their own wrapper, never the page.

## 6. Add to the skills

**`skills/report-document/SKILL.md`** — under "Before you write", add:

> 5. **Pins and swatches.** For the client's lead creative, list 3-6 `annotations` in
> `report_content.json` (`n`, `x`, `y` as fractions of the frame from the measures, `kind`
> problem/note, `title`, `text`), and `swatches` for every contrast finding (`label`, `fg`, `bg`,
> `ratio`, `threshold`). Take positions and colours from `measure` output, never by eye unless marked.
> 6. **Hero line.** Write `hero_title`: a short claim naming the client and the shelf it competes on
> (≤ 7 words), not the product name.

…and under "Blocks the renderer builds", add: the hero collage, part bands, palette switcher,
proof tiles, status distribution bar and heat strip, profile banners and pictograms.

**`skills/report-review/SKILL.md`** — add to the manual checks:

> - **Visual pass.** Open the screenshots in `qa/` for each palette (estate, monsoon, espresso) at
>   1280 px and 390 px: no light-on-light or dark-on-dark text, no overlapping pins or labels, brand
>   colours identical across sections, status never shown by colour alone, print preview shows full
>   bars and numbers.

**`tools/review_tracked.py`** - add automatic checks: every `fill=`/`stroke=` hex inside report SVG is a
violation (must be a variable); the brand palette passes `validate_palette.js` for each theme; each
annotation pin lies inside 0-1 on both axes; no two pins closer than 6% of the frame.

**`report_kit/`** — move the three palette blocks into `kit.css`; add components
`annotated_creative`, `contrast_swatches`, `proof_tiles`, `status_heat`, `profile_banner` to
`components.html.j2`; add the palette switcher and print handler to `kit.js`.
