# Competitor activity workbook — contract

The workbook has two paths. The path is selected by `brief.json` → `mode`.
Never mix them in one run.

## Tracked runs (`mode` present)

`python tools/workbook_build.py <run>` reads `brief.json`,
`competitors.json`, `roster.json`, `report_content.json`,
`recommendations.json`, `stats.json`, `synthesis.json` and `creatives.json`
and writes `activity_calendar.xlsx` with exactly three tabs:

1. **Summary** — title, executive summary, brand snapshot, category
   benchmark, tab guide and data caveat. The insights and benchmark
   points come from `report_content.findings`; the snapshot comes from
   the sourced roster and `competitor_notes`. Counts are observations,
   not reach, spend or share of voice.
2. **Past Activity Calendar** — a weekly matrix and a monthly matrix,
   weeks/months down and approved brands across, with 2–3 observations
   plus a tag line in each brand cell. A dash means no logged record,
   not proof of inactivity. The creative-focus table lists every roster
   record, newest first, with a public source link.
3. **90-Day Plan** — three phase cards, a five-day operating cadence,
   a 13-week sprint, a creative module library, a measurement scorecard,
   trigger watch and guardrails. The sprint comes from
   `report_content.ideas.weeks`; the modules come from
   `recommendations.json`; the scorecard uses the brief's success metric
   and first-party leading indicators.

The tag set is one tag from each group:

- **Spend:** Paid · Organic · Own site · Mixed
- **Format:** Creator · Explainer · Static · Teaser · Other
- **Purpose:** Launch · Launch follow-up · Always-on
- **Product:** the brief product, or the competitor's matched product

Dates stay at the precision recorded in `roster.json`. Month-only and
unknown dates are not assigned to a false week. Historical last-seen and
always-on anchors are labelled in the creative focus and are not counted
as new activity in the matrices.

## Legacy runs (no `mode`)

`python tools/calendar_build.py <run>` keeps the older
**Guide / Calendar / Activity log** workbook. Its contract is unchanged:
Monday-start weeks, one column per approved brand, an always-on band,
and a filterable activity log with source links.

## Input contract

See `schemas/roster.schema.json`. `period_start` and `period_end` fix the
report window (both inclusive). Each row names the approved brand, public
`source_url`, `date_basis`, `date_precision`, `start_date` / `end_date`,
`ongoing`, channel, paid/organic and event description. A day-precision
event needs a verified `start_date`; a month-precision event needs a
month-start date and may span to a month-end date; an unknown date has
neither. An ongoing event has no end date. Recorded creative IDs must
exist in `creatives.json` when that file is present.

## Delivery checks

- Exactly the three tracked sheet names, in order.
- No formula injection: untrusted public copy is written as text.
- Source links are clickable in the creative-focus table.
- Frozen headers, wrapped cells, print areas and landscape fit-to-width.
- The workbook must be rebuilt after the final `report_content.json`.
