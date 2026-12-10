---
name: report-document
description: Write report_content.json and render the seven-section summary and combined detailed HTML for the track, plus the three-tab Summary / Past Activity Calendar / 90-Day Plan workbook. Step 7.
---

# Report document

## Which report path
Read `brief.json` → `mode`.
- **Tracked** (`benchmark`, `partial`, `launch`): write
  `report_content.json` against `schemas/tracked_report.schema.json` and
  run `python tools/render_tracked.py <run>`. It writes
  `report_summary.html` and `report_detailed.html` with sections 01–07,
  Appendix A (detailed only) and Appendix B.
- **Legacy** (no `mode`): the ten-section procedure at the end builds
  `report.html` and `report_detailed.html` with `render_html.py`.
Never mix the two.

## Tracked report
1. Read `brief.json`, `stats.json`, `decisions.json`, `synthesis.json`,
   `recommendations.json`, `roster.json`, `log.md`, the analyses and
   `docs/report/REPORT_SPEC.md` §§2–3 with `REPORT_TRACKS.md` §7.
2. Use the fixed section numbers/titles for the track:
   01 At a glance · 02 What to do next · 03 What we compared ·
   04 Key findings · 05 ([Brand] vs the market for A/B;
   "The market and your plan" for C) · 06 Competitor profiles ·
   07 Content ideas. Detailed adds A Creative-by-creative notes and
   B Method and glossary.
   `report_detailed.html` is the combined report (executive summary first,
   then sections and appendices); `report_summary.html` is the short version.
3. Build `report_content.json`: `hero` title/subtitle/badge (track and
   confidence), 3–6 `glance` items, `actions` boxes and test cards,
   `brief` paragraphs/comparability and plan card (B/C), brand material
   (B), pack check (B/C when supplied), annotations/swatches for the
   annotated creative, 3–7 `findings`, scorecard (A/B) or market
   standards (C), message-house context, positioning map, competitor
   notes, 4–6 `ideas` with the 13-week plan (C), gallery, hooks/story,
   appendix method/coverage. For A/B add a `scorecard`; for C add
   `market_standards`. Box keys are `double_down/fix/test/stop` for A/B,
   plus `before_you_advertise` for B, and
   `must_have/ownable/launch_test/avoid` for C. Each action item names
   its `parameter`, its `evidence` creative ids, and (for Ownable/ideas)
   the brief `proof` or "Proof needed: …".
4. Every count carries `stats` copied from `stats.json`; every
   creative id must exist and be a scored kind. A/B use statuses
   ahead/parity/different/behind/not_covered; missing brand material
   is **not_covered**, never behind. C uses plan-fit
   planned/not_decided/conflicts and has no brand score.
5. Label drafts "Draft, not yet live" wherever they appear. A pack
   shot or site page is material, not an ad, and never enters the
   gallery as a scored creative.
6. Build the tracked workbook: after the boss merges and reviews the
   roster, run `python tools/workbook_build.py <run>` (add `--overwrite`
   when replacing an earlier build). It writes `activity_calendar.xlsx`
   with exactly three tabs:
   **Summary**, **Past Activity Calendar**, **90-Day Plan**. Legacy
   runs without `mode` keep using `tools/calendar_build.py`
   (Guide / Calendar / Activity log). If the full roster was not
   collected, say so in `appendix.coverage`; do not invent weeks.
7. Render `python tools/render_tracked.py <run>` until it prints
   `0 problems`. If you use `python tools/pipeline.py <run> render`, it
   runs `render_tracked.py` and `workbook_build.py` together; do not
   rebuild the workbook separately after that, or the run-state hash will
   change. If you render manually, run
   `python tools/workbook_build.py <run> --overwrite` after the final
   `report_content.json` change so the workbook matches the report.
   Open both HTML files at 1280 px and 390 px; check the hero, one
   finding, both tables, the 13-week plan and one appendix note. Open
   the workbook and check the three tabs. The palette is in
   `VISUAL_GUIDE.md`; the report uses the kit tokens.
8. Continue to `report-review`.

## Tracked workbook (required for `mode` runs)

`tools/workbook_build.py` reads `brief.json`, `competitors.json`,
`roster.json`, `report_content.json`, `recommendations.json`,
`stats.json`, `synthesis.json` and `creatives.json`. It must be built
after the roster is reviewed and after the final `report_content.json`.

The three tabs are fixed:

1. **Summary** — title, executive summary, brand snapshot, category
   benchmark, tab guide and data caveat. The insights and benchmark
   points come from `report_content.findings`; the brand snapshot comes
   from `roster.json` and `competitor_notes`.
2. **Past Activity Calendar** — weekly and monthly matrices with 2–3
   observations plus tags in each brand cell; a creative-focus table
   with every roster record and a source link.
3. **90-Day Plan** — three phase cards, a weekly operating cadence, a
   13-week sprint, a creative module library, a measurement scorecard,
   trigger watch and guardrails.

Author the plan in `report_content.json` → `ideas.weeks` as 13 entries
(W1–W13). Each entry needs `label` and `text`; use these optional keys
so the workbook can fill the sprint and module library without guessing:

```json
{"label": "W3", "text": "Shoot M1 creator UGC; face and product in frame 0.",
 "phase": "PROVE", "module": "M1", "format": "9:16 Reels",
 "kpi": "3-sec hold", "gate": "First frame strong",
 "owner": "Creator + content", "status": "Proposed"}
```

Also add `cta` to every `recommendations.json` item, and optionally
`phase`, `kpi`, `guardrail` and `owner`. The builder uses the
recommendation title, hook, proof, CTA, stage, format and `based_on`
as the module library. Use module IDs that exist in the recommendations
(M1–M6); never reference a module with no recommendation. If
`ideas.weeks` is missing, the builder creates a default sprint from the
recommendations, but the authored plan is the preferred output.

Do not invent a week, source or metric. If the roster is thin, say so
in the workbook caveat and in `appendix.coverage`.

## Legacy goal (brief without `mode`)
Two self-contained HTML files in the run folder, written for the brand's marketing team:
- `report.html` (summary): sections 01–10 below.
- `report_detailed.html` (detailed): the same 01–10, then 11 "Creative notes" with every creative's 54 findings.

You write only the words and choices, in `report_content.json` (shape: `schemas/report_content.schema.json`). `python tools/render_html.py <run folder>` builds both files from it plus the run files: layout, icons, charts, counts, thumbnails and links are done by the tool, so never write HTML yourself.

## Before you write
1. Read `brief.json`, `competitors.json`, `creatives.json`, `synthesis.json`, `stats.json`, `recommendations.json`, `log.md`, and the analyses you need. Every number you write comes from these files (prefer `stats.json` counts); never recount by memory.
2. **Logos.** For the brand (`C0`) and each competitor (`C1`, `C2` … in `competitors.json` order) run `python tools/fetch_logo.py <run folder> C<n> <website>` (the `website` from `competitors.json`); it saves the site's largest icon as `media/logos/C<n>.png`. If it finds none, open the brand's Instagram page in the browser, copy the profile picture's image URL and run the same command with that URL. Put the paths in `logos` (`{"C0": "media/logos/C0.png", …}`); use `null` when there is no clean logo (the report then shows the brand's initials). Read only: never sign in to get a logo.
3. **Thumbnails.** For each creative pick one image that shows it best (`thumbnails`): for a photo its main image; for a video the frame where the product or the key line is clearest, not a black or blurred frame (look at the frames). Use paths that exist under `media/`.
4. **Key frames (optional).** For a video where the even spread the tool picks would miss the hook, product or end card, list 4–6 frame paths in `key_frames` in time order.

## What goes in each section
Write for a brand manager who reads fast. Short sentences, one idea each, plain words, a number wherever there is one ("8 of 15", never "most"). Cite creatives by id (C1-2) so the report can show their thumbnails. Lengths below are guides, not caps; `tools/review.py` flags text far over them.

| Field | What to write | Guide |
|---|---|---|
| `dek` | One line under the title: what is compared with what, on how many creatives. | ≤ 25 words |
| **01 Scope and strategy** `brief.paragraphs` | 1–2 short paragraphs: brand, product (the named model, or the whole range), market, period, platforms, competitors; the matched product per brand with price when known. The strategy strip under them (positioning, jobs, entry points, success metric, insight) is rendered from `brief.json`: do not rewrite it here, and leave it out when the brief has none. | ≤ 110 words in all |
| `brief.method_note` | How "popular" was picked (paid: days running and versions; organic: views or likes), that these are public signals only, and the 54 parameters (29 business, 25 style). | ≤ 60 words |
| **03 Why: findings and claims** `findings.items` | 5 by default, most important first; use 3–7 when the data clearly has fewer or more findings worth a manager's time (never pad). `headline`: the point in under 9 words. `stat`: the one number that proves it (`value` digits only, `of` when it is a count, `suffix` like "M" for views, `label` what it counts). For v2, every stat also needs `parameter`, `group` (`market`/`brand`) and `option`, plus `stat_type` (`count` or `measure`); a count must match `stats.json` or the report gate stops. A non-count measure still links to the parameter and option it describes. `key_line`: the finding in one sentence with its numbers. `highlight`: the exact words inside `key_line` to mark. `detail`: one or two sentences of what it means or the exception. `creatives`: 1–3 ids that show it. `icon`: a file name from `report_kit/icons/phosphor-regular/` without `.svg`. The claim-proof bar under the cards is automatic. | key_line ≤ 35, detail ≤ 45 words |
| `findings.lede` | One line on how to read the cards. | ≤ 25 words |
| **02 Decisions** `decisions` | Copy `decision_summary` from `synthesis.json` (`double_down`, `fix`, `test`, `stop`) and copy `test_candidates` to `tests` unchanged (`class`, `priority`, `hypothesis`, `tension`, `job`, `heart`, `control`, `variant`, `metric`, `guardrail`, `guardrail_direction`, `metric_type`, `changed_variable` (a one-item list), `evidence`). One clear sentence per decision; no padding. Each sentence must name the parameter, because the renderer attaches the evidence line (option, counts, class, confidence) from `decisions.json`. Empty categories are rendered as "None in this run"; never delete one. | one sentence each |
| **04 Competitors and why** `competitors.selection_rule` | How competitors were found and approved: market rank, same price band, same product type, active in the window. | ≤ 60 words |
| `competitors.why` | One short reason per competitor, keyed by its exact name in `competitors.json`; `baseline_why` says the brand is the baseline. | ≤ 30 words each |
| `competitors.creative_rule` | How creatives were picked (exact product → same type → range; paid by days running and versions, organic by views or likes; free picks for missing formats). | ≤ 70 words |
| `competitors.gaps` | Every `SKIPPED:` and `GAP:` line from `log.md`, rewritten as one plain sentence each (what was not covered and why). | ≤ 30 words each |
| **05 Competitor notes** `competitor_notes.summary` | How the competitors differ from each other, in one paragraph. | ≤ 80 words |
| `competitor_notes.brands` | Per competitor: `strategy` (its approach in one or two sentences), `repeats` (2–4 things it does again and again, each with `n` of `of` its own creatives), `standout` (one creative id and why it stands out), `does_not` (1–3 things it never does). | strategy ≤ 40 words |
| **06 Brand vs market** `brand_vs_market` | `gaps` (where the brand is behind) and `strengths` (where it leads), as many as the data shows (usually 2–4 each, strongest first; leave a list empty if there is truly none). Each: `parameter`, a short `title`, `brand` and `market` counts from `stats.json`, `stats` with one entry per group (`{"group": "brand", "option": "<option>", "n": <count>, "of": <applicable>}` and the same for `market`), `meaning` (what it means for the brand), `creatives` (the brand creative and a market creative that show it). | meaning ≤ 35 words |
| `positioning_map` | Choose the two parameters (or option pairs) that separate the brands most in this run - there is no default - and say why in `reason`. Give each axis a `label` and its `low` and `high` ends. Place every brand (exact names, the brand included) from 0 to 1 on each axis from its share of creatives at each end. | reason ≤ 40 words |
| **07 Business view** `business_table` | One row for each business parameter that applies to this run's formats (B01–B29; B25–B29 are video-only, so a run with no video leaves them out), most important for the brand first. `market`: what most competitors do, with counts. `brand`: what the brand does. `gap`: what it means. `status`: `gap` (brand behind), `lead` (brand ahead) or `parity`. `evidence`: 1–3 creative ids. Add `stats` for every count you state (`{"group": "market"|"brand", "option": "<option>", "n": <count>, "of": <applicable>}`). `lede`: one line on how the rows are ordered. | each cell ≤ 30 words |
| `funnel_note` | One sentence on what the funnel chart shows for the brand (the chart and the funnel map are drawn from B10). | ≤ 30 words |
| **08 Creative and style view** `style_table` | The same for the style parameters (S01–S25; S21–S25 are video-only). Add `swatches_market` / `swatches_brand` (hex colours from the measures) on colour rows (S06, S07), and `stats` for every count as in the business table. | each cell ≤ 30 words |
| **09 Recommended content** `ideas.items` | One entry per idea in `recommendations.json`, same order: `idea_id` copied from the recommendation, `type` (Proven pattern / Fill a gap / New funnel stage or format), a short `title`, and `why` it should work (the gap or pattern behind it, with its numbers). The rest of each card comes from `recommendations.json`; claims marked `needs_verification` are rendered as things to verify, never as facts. | title ≤ 9, why ≤ 40 words |
| **10 Sample creatives** `why_selected` | For every creative, why it was picked, in a few words ("Longest-running Noise ad", "Only Spektra reel in the window"). The tile already shows days running, versions, views, likes and comments, so do not repeat those numbers. `gallery_lede`: one line. | ≤ 14 words each |
| **11 Creative notes** `hooks` | For every creative, the hook (first words seen or heard). Quote it as written or said, in its own script; when it is not English, add `translation`. | |
| `story` | For every video, its beats in time order: `beat` is a shot name from `knowledge/breakdown.json` (e.g. "SH1 Hook"), `from` and `to` in seconds, `what` happens. | ≤ 20 words each |
| `creatives_lede` | One line on how to use the filters. | |

## Blocks the renderer builds (do not author)
The strategy strip, the evidence line under each decision, the claim-proof bar, the message house, the 2×2 matrix, the option class and confidence in the parameter tables, and the portfolio coverage grid are derived from `brief.json`, `decisions.json`, `stats.json` and `recommendations.json`. Do not copy them into `report_content.json` and do not edit them there: fix the source file and re-render.

Check before rendering: the idea-card count equals `recommendations.json` and every title still identifies its corresponding idea. Copy decision lists and test cards without reordering. For each table row, ensure the `status` describes the stated option and the brand/market counts, not the overall brand impression. Include each applicable parameter once (29 business and 25 style in video runs; omit only video-only parameters when there is no video). State any source gaps under Coverage; never label an uncollected platform as analysed.

## Nothing is fixed to one category
The report's structure (sections, the 54 parameters, funnel stages, match levels, idea types) comes from the framework files, so reports stay comparable. Everything inside it comes from this run: which findings matter and how many, which parameters lead the tables, the map's axes, the gaps and strengths, the words, the currency, the platforms and the languages quoted. Write for this brand's category and market; never carry over wording, numbers or examples from another run or from the examples in this skill.

## Writing rules
- Facts only from the run files. If a count is not in `stats.json` or the analyses, do not write it.
- Hindi or Hinglish quotes stay in their own script, with the English meaning right after (in `translation` for hooks, in brackets elsewhere).
- No filler, no hype words (powerful, seamless, game-changer, leverage, unlock), no "In conclusion", no instructions to the reader about the report itself.
- Name the brand and competitors exactly as in `competitors.json`.
- Ideas stay hypotheses to test; do not promise results.
- In text about ratings, origin, discounts, product details or destinations, separate observed evidence from proposed creative and mark any unverified factual claim for first-party checking. A creative's landing page cannot be proven from `creatives.json` alone.

## Steps
1. Do "Before you write", then write `report_content.json` and check it: `python tools/validate.py <run folder> report_content.json`.
2. Render: `python tools/render_html.py <run folder>`. It prints `PROBLEM` lines (a missing thumbnail, an unknown id, a table missing a parameter, a highlight not found in its key line …). Fix each in `report_content.json` and render again until it prints `0 problems`.
3. Look at both files if you can open a browser (open the file path): the first screen, one finding card, a table and one creative note. Fix anything that reads badly.
4. Continue to step 8 (report-review). After any fix to the run files, render again.

Without Python, write `report_content.json` anyway and tell the user to run `python tools/render_html.py <run folder>` on a computer that has it; the markdown `report.md` stays the fallback.
