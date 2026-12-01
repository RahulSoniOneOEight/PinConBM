# Competitor activity calendar — workbook contract

Based on the user-supplied `Competitor Activity Calendar – TWS Earbuds India.xlsx`
(3 sheets: `Calendar`, `Activity log`, hidden `Dropdown options`; 20 actual
activities, with exact, month-only, ongoing and unknown dates). This is a
reference for structure and **not a source of reusable facts** for other runs.
The original workbook is not committed.
Two of its 20 activity rows have no source hyperlink. They must be sourced
before any attempt to migrate the example's facts into a new run.

Collectors write `parts/roster-C<n>.json`;
`python tools/merge_roster.py <run>` merges and validates them into
`roster.json`. Then `python tools/calendar_build.py <run>` reads `roster.json`
and `competitors.json`, validates sources/dates and writes
`activity_calendar.xlsx` in the run folder. The output is deterministic;
it does not require Excel to recalculate formulas. `roster.json` records the
**full observed activity**, not only the creatives selected for scoring.
Collection must establish a source URL and date basis for each event. If the
full roster was not collected, disclose that limitation; never pad it.

## Sheets and attribution

1. **Guide**: date window, recorded activity count, brand/competitor scope,
   legend, coverage caveats and (for launch) quiet/busy *observed* weeks.
   These counts are not spend, reach or share of voice. An empty week is
   "no recorded activity", not proof that no competitor advertised.
2. **Calendar**: Monday-start rows, one column per competitor, plus the
   brand's column in benchmark and partial tracks. Exact-day events appear
   in their date's week. A finite range appears in each overlapping week
   (subsequent weeks say "continues"). Ongoing items are shown in a distinct
   always-on band instead of being repeated as new launches every week.
   Month-only and undated observations stay in the activity log, not a
   falsely precise week.
3. **Activity log**: one row per roster activity with dates/precision,
   brand, activity, type, channel, paid/organic, signal, creative IDs,
   date basis and a clickable **original source**. Exact, inferred, month
   and unknown dates remain visibly different. No external links are made
   from creative IDs alone.

The workbook has frozen headers, alternating rows, readable wrapped cells,
filterable columns, a colour legend, readable print settings and no
full-column array formulas. Tests inspect values, hyperlinks, freeze panes,
formatting, and date placement. A spreadsheet application should still be
used for final visual review before delivering to a client.

## Input contract

See `schemas/roster.schema.json`. `period_start` and `period_end` fix the
report window (both inclusive). Each row names the approved brand, public
`source_url`, `date_basis`, `date_precision`, `start_date` / `end_date`,
`ongoing`, channel, paid/organic and event description. A day-precision
event needs a verified `start_date`; a month-precision event needs a
month-start date and may span to a month-end date; an unknown date has
neither. An ongoing event has no end date. Recorded creative IDs must exist
in `creatives.json` when that file is present.

Launch's quiet/busy note uses **only dated entries in the recorded roster**;
it makes no claim about unseen competitors, festivals, budget or performance.
