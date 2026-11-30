---
name: content-recommendation
description: Legacy-only: write five benchmark recommendations and markdown files. Mode-aware launch/partial recommendation schemas and rendering are not implemented. Step 6.
---

# Content recommendation and report

## Track boundary and target
Read `brief.json` → `mode` first. For an explicit `benchmark`, `partial`
or `launch`, use `docs/report/REPORT_SPEC.md` §3,
`REPORT_TRACKS.md` §§5–7 and `WRITING_STYLE.md` as the **target**
contract, but **stop before writing recommendations or running
`tools/render_report.py`**: tracked synthesis, recommendation schemas
and renderer are not ready (`docs/report/MIGRATION.md`). Do not present
legacy `report.md` as the seven-section report.

When implemented: A uses grounded competitor patterns and actual brand
comparison; B adds "Before you advertise" actions and names missing
inputs without calling them weak performance; C has **no brand
baseline** and plans 4–6 launch creatives in make-order by funnel stage,
each tied to a Must-have or Ownable space and a proof from `plan.proof`
(or names the proof to obtain). Launch tests change one variable at a
time and use a first-party metric and guardrail. A calendar's recorded
quiet/busy weeks are not evidence of total market inactivity or festival
timing. Client prose uses counts, plain words and confidence from the
shared docs. Do not invent results, proof or competitor performance.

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
   - `idea`: one line.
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
