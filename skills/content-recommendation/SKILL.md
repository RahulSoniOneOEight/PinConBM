---
name: content-recommendation
description: Write 4-6 grounded content ideas for the track, including Before-you-advertise actions, a CTA and planning fields for the 90-day workbook. Step 6.
---

# Content recommendation and report

## Tracked recommendations
Read `brief.json` → `mode` first. If present, write
`recommendations.json` against `schemas/tracked_recommendations.schema.json`
(4–6 ideas), then build the seven-section report through
`report-document`. Do not call `tools/render_report.py`.
- **Benchmark:** start from `synthesis.brand_baseline`; mix proven
  patterns, gaps and at least one different funnel stage or format.
- **Partial:** add "Before you advertise" items for missing material,
  each naming what to make. Never call missing material weak
  performance. Drafts stay labelled.
- **Launch:** no brand baseline. Plan 4–6 creatives in make-order by
  funnel stage, each tied to a Must-have or Ownable space and to a
  proof from `brief.plan.proof`. If no proof exists, write
  "Proof needed: …" — never invent one. Provide the ideas in make-order
  so the report-document step can build the 13-week plan (awareness,
  consideration, action) adjusted to the recorded calendar; recorded
  quiet weeks do not prove the market is inactive or set festival timing.
- Every tracked idea also needs `cta` — the action shown and said in the
  creative. Optionally add `phase` (PROVE / SCALE / COMPOUND), `kpi`,
  `guardrail` and `owner`; the report-document step uses them to build
  the 90-day plan and the workbook. Do not invent a metric or owner.
- Tests change one variable (`variant_a` vs `variant_b`), use a
  first-party metric and a guardrail. Client prose follows
  `WRITING_STYLE.md`, counts, and confidence.

## Legacy goal (brief without `mode`)
`recommendations.json` (5 ideas by default), the final `report.md` (summary) and `creative_notes.md` (each creative's notes, the appendix).

## Steps
1. Read `brief.json` and `synthesis.json` (and analyses when you need detail).
2. Write 5 content ideas for the brand's product. Start from `brand_baseline`: what the brand is missing compared with the market. Mix:
   - 2 that **use a proven pattern** from the market (common and long-running) that the brand does not use yet,
   - 2 that **fill a gap** (rare or missing in the market and in the brand's own content),
   - 1 for a **different funnel stage or format** than the others.
   Filter with the brief: serve a named `job` or `entry_point`, never aim at `negative_persona`, and drop an idea that contradicts `positioning` even if the data likes it.
3. For each idea fill every field in the parameter language:
   - `idea_id`: a stable short id such as `idea-01`; the report card reuses it.
   - `idea`: one line.
   - `destination_type` and `landing_url`: use the verified brief destination. If the brief says `unknown`, do not write a product-page metric.
   - `claims`: list each proposed factual claim (rating, quote, origin, date, certification, saving, specification) with `status` `observed`, `proposed` or `needs_verification`, and a `source` for every observed claim. The report labels `needs_verification` claims for first-party checking.
   - `role`: `hero` (flagship, at most one), `hub` (recurring series) or `hygiene` (always-on; at least one).
   - `stage`: the B10 stage; the five ideas must cover at least two distinct stages.
   - `format`: the S01 format; at least two distinct formats across the five.
   - `audience`: who it speaks to (B08, B09).
   - `format_platform`: format, aspect ratio, placement, length for video (S01, S19, S23).
   - `hook`: the opening (B01, B02, S21; first 0–3 s for video).
   - `message_proof`: value proposition, supporting facts, proof (B03, B05, B16).
   - `offer_cta`: offer and CTA (B14, B23) - "No offer" is allowed.
   - `style_layers`: the look by layer - background, people, text, graphics, brand, lighting, (video) footage, audio, edit (L1–L14).
   - `parameters`: the parameter IDs the idea is built on.
   - `based_on`: the creative ids or the market pattern it comes from (required).
4. Write `recommendations.json` and validate it.
5. Build the report: `python tools/render_report.py <run folder>` when Python is available; otherwise fill `templates/report.md` by hand in the same order. Every creative and competitor in the report links to its source.
6. Continue to step 7 (report-document), which builds the HTML reports, then step 8 (report-review), before telling the user the run is done.

## Rules
- Ideas are for the brand in the brief, never copies of a competitor's creative - take the pattern, not the content.
- Ideas are for the product in the brief: the named model, or for a range the whole line (a model may lead an idea only if the user named it). Never switch to a model the brief did not name.
- No duplicate ideas: five rewrites of one thought fail review. Each idea must differ in stage, format or hook.
- Do not promise results. Recommendations are hypotheses to test.
- Mark proposed facts (ratings, review quotes, origin, certification, roast dates, savings and product specifications) as subject to first-party verification. Never write a fabricated quote, rating, date or product claim as if it exists.
- Distinguish a product-page test from a collection-page test in the idea and metric. `creatives.json` does not record landing URLs, so the saved creative alone cannot prove its destination; ask for a verified link or label the route a hypothesis.
