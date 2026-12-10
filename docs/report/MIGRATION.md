# Report migration status

The selected source was `REPORT_SPEC (1).md` (not the older
`REPORT_SPEC.md`). The canonical copies are `REPORT_SPEC.md`,
`REPORT_TRACKS.md`, `WRITING_STYLE.md`, `VISUAL_GUIDE.md` and
`CALENDAR_SPEC.md` in this directory, plus `knowledge/glossary.json`.
Corrections are recorded directly in those copies: confidence for 15+
creatives / 2 competitors; applicable-parameter denominator; source of
numbers; OKLab distance scale; glossary proof and word count; metric for an
ad without a landing URL; and the pack-only track ambiguity.

## Implemented

- Optional `brief.mode` / `mode_reason` / partial-and-launch plan fields,
  with sourced `scope_date`, `scope_sources` and dated, product-specific
  `scope_evidence`. `tools/select_track.py` previews or saves a track;
  pack/logo-only requires a recorded human choice. Validation rejects a
  mode that conflicts with its evidence.
- Deterministic confidence, decision-unlock and format-eligible parameter
  counts in `tools/report_contract.py`.
- Kind-aware creatives: `ad`, `organic`, `draft`, `pack_shot`, `site_page`.
  Only the first three enter ad analysis; pack/site material is never scored
  as an ad and is not cited as one.
- Per-brand activity roster parts (`parts/roster-C<n>.json`), merged by
  `tools/merge_roster.py` into `roster.json`. For tracked runs,
  `tools/workbook_build.py` writes the three-tab **Summary / Past Activity
  Calendar / 90-Day Plan** workbook from the roster, report content and
  recommendations. Legacy runs keep `tools/calendar_build.py` and its
  Guide / Calendar / Activity log workbook.
- Mode-aware `tools/tracked_stats.py` and `tools/tracked_decide.py`.
  Benchmark/partial use brand comparison and table-stakes/differentiator/
  white-space classes; launch is market-only with market-standard/common/
  rare classes. Missing brand material is "Not covered", never "behind".
- Tracked synthesis, recommendation and report schemas
  (`tracked_synthesis`, `tracked_recommendations`, `tracked_report`).
- Seven-section renderer `tools/render_tracked.py` with
  `report_summary.html` and `report_detailed.html`, Appendix A/B, glossary
  tooltips, draft labels, plan card, pack check, scorecard or market
  standards, launch 13-week plan and three palettes. It never writes
  the legacy ten-section output.
- `tools/review_tracked.py` checks schemas, counts, creative IDs, score
  rules, draft labels, test-card single-variable rules, the three-tab
  workbook and 13-week plan, render freshness and section presence.
  `review.json` is written only when there are no auto issues.
- All eight skills, registry metadata, worker briefs and OpenCode wrappers
  follow the track flow. Legacy tools remain gated by
  `tools/report_contract.py` for briefs without `mode`.

## Verification

- `python -m pytest -q`: pipeline, calendar, contract and instruction tests.
- Synthetic end-to-end benchmark/partial/launch runs render and pass
  `review_tracked.py`.
- Roster and report schemas validate; `git diff --check` passes.

## Known limitations

- The synthetic runs are the automated evidence. No live client run has
  been collected and reviewed in this branch.
- The workbook has structural tests and an approximate image preview, but
  no Excel/LibreOffice application-rendered review here. Build it and inspect
  it in a spreadsheet application before delivery.
- Collection still depends on the host browser/logins and the tool limits in
  `AGENTS.md`; a blocked source is logged as `SKIPPED`, never filled in.
- The pack-check table is authored from `measure.py` output; there is no
  dedicated `pack_check.py` yet. Treat its legibility and colour-distance
  values as measured evidence, not a shelf-performance score.
- A calendar only covers the **recorded** roster. Empty weeks and launch
  quiet/busy notes are not proof of market inactivity, spend or festival
  timing.
- The legacy ten-section renderer remains for old briefs; it is not
  compliant with `REPORT_SPEC.md`. Do not remove `mode` to use it.
