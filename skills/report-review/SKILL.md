---
name: report-review
description: Run tracked review checks, manual 1280/390 visual checks and three-tab workbook inspection, fix failures and record review.json before handover. Step 8.
---

# Report review

## Which reviewer
Read `brief.json` → `mode`.
- **Tracked:** run `python tools/review_tracked.py <run>` (add
  `--write` only after it prints 0 issues). It checks schemas, counts,
  links, track rules, drafts, the calendar and render freshness.
- **Legacy:** the ten-section procedure at the end uses
  `tools/review.py`.

## Tracked manual checks
1. Open `report_summary.html` and `report_detailed.html` at 1280 px and
   390 px. Check the hero, a finding, both tables, the ideas and one
   appendix note. Confirm all three palettes if the palette switch is
   present; never pass an unreadable table on a phone.
2. Re-open 3 cited creatives and confirm their finding quotes are in
   the original or saved measures. Confirm every count in a finding
   matches `stats.json`; the automatic check covers declared `stats`.
3. **B:** every draft says "Draft, not yet live"; pack/site pages are
   material, not ads; "Before you advertise" names what to make.
4. **C:** no Ahead/Behind/Parity/"your ad"/brand score; every Ownable
   space and idea names a proof or a proof need; launch plan has 4–6
   items in make-order and the 13-week sprint.
5. Workbook: open `activity_calendar.xlsx` in a spreadsheet application.
   It must have exactly **Summary**, **Past Activity Calendar** and
   **90-Day Plan**. Check the executive read and brand snapshot; the
   weekly and monthly cells with 2–3 observations plus tags; the
   creative-focus source links; all 13 sprint weeks; the module library
   against `recommendations.json`; the scorecard and trigger watch.
   Counts must match `stats.json`/`roster.json`; no placeholder text.
   If the workbook is stale, rebuild it with
   `python tools/workbook_build.py <run> --overwrite` and re-check.
   Missing activity is "not recorded", not proof of inactivity.
6. Coverage: every `SKIPPED:`/`GAP:` line is in the report appendix.
   If the full roster was not collected, the calendar limitation is
   stated, never hidden.

Only then write `review_manual.json` (the checks above, each with
`check`, `result` and `note`) and run
`python tools/review_tracked.py <run> --write`. It refuses to write
`review.json` while a manual check is `open` or the file is missing.
The user hears "done" only after this.

## Legacy goal (brief without `mode`)
`review.json` with `"passed": true`, after fixing every issue found. The user hears "done" only after this step.

## Steps
1. **Automatic checks.** Run `python tools/pipeline.py <run> verify` for the machine-readable gate report, then `python tools/review.py <run folder> --links`; add `--screens` when Chrome/Playwright is available to check both HTML reports at 1280 and 390 px (overflow, broken images, main content, browser errors). Without Python, do the same checks by hand (list below). Put blocking issues in `auto_issues`. Lines prefixed `WARNING:` require manual review and do not automatically fail the run; if screen QA is unavailable, inspect both widths by hand.
   Record `reviewed_sections` (counts, evidence, recommendations, decisions, test_cards, portfolio, html_reports, links), `artifact_hashes` for the four report artifacts, `warnings`, and one `link_checks` entry per URL with method, status and date.
2. **Manual checks**, each recorded in `manual_checks` as pass / fixed / open:
   - Counts: pick 3 numbers from the synthesis ("7 of 15 …") and recount them from the analysis files.
   - Evidence: open 3 creatives named in market patterns and confirm the finding is really in the creative.
   - Brand vs market: the gaps in `brand_baseline` match the brand's own analyses.
   - Recommendations: each one is for the brand in the brief, uses a pattern or gap that exists in the synthesis, and does not copy a competitor's creative.
   - Decisions: every `double_down` names a parameter the brand already does; every `fix` names a table stake the brand misses; every `test` names a white-space or differentiator; every `stop` names something the brand actually does. A decision that fails its gate must be relabelled, not softened.
   - Test cards: with 3 cards at least one is adjacent or experimental; the metric is first-party and ladders to `brief.success_metric`; a guardrail is present; `tension` and (when the brief has jobs) `job` are named.
   - Portfolio: the 5 ideas cover at least 2 funnel stages and 2 formats, include one hygiene idea, at most one hero, and no two ideas say the same thing.
   - Message house: presented as observed from the sample, never as the brand's approved strategy.
   - Visual blocks: the 2×2 matrix is labelled as execution prevalence, not performance; empty decision categories read "None in this run"; every decision shows an evidence line with counts, class and confidence.
   - No guessing: findings marked visible are things you could actually see or read in the transcript; anything else is `visible: false`.
   - Coverage: sources skipped are listed under Coverage in the report and under "What this run could not cover" in the HTML reports.
    - HTML reports: open `report.html` and `report_detailed.html`; every section is there, thumbnails and logos show, the numbers on the finding cards match `stats.json`, and long text flagged by the automatic check is shortened.
    - Review prose-count, table-status, guardrail-direction and idea-title warnings against the saved sources. Do not convert an ambiguous warning to a failure without checking the evidence. Confirm test-card promises and proposed factual claims are marked for first-party verification. A product-page destination is not verified by `creatives.json` alone.
3. **Fix** each failed check in the file it comes from (only the wrong lines), validate that file again, re-run `python tools/render_report.py <run folder>` and `python tools/render_html.py <run folder>`, and run step 1 again.
4. Set `passed` to true only when `auto_issues` is empty (or holds only "link check by hand" lines you have opened yourself and found working) and no manual check is `open`. Resolve or record each `WARNING:` as a manual check; warnings alone do not block passage. Write `review.json` with the time in `checked_at`, the report artifact hashes, the reviewed sections and the link results, then run `python tools/pipeline.py <run> verify` once to record the review hash.
5. Tell the user: the paths of `report.html` (summary) and `report_detailed.html` (detailed), the headline findings, the 3–5 idea titles (5 by default), and anything left open.

## Checks to do by hand when Python is not available
Every creative has an analysis file; every id named in the synthesis and recommendations exists; no "N of M" count is larger than the number of competitor creatives; market patterns use only competitor creatives (not `C0-…`); every recommendation names a creative id or parameter and carries `role`, `stage` and `format`; every decision names a parameter that passes its gate; no test card uses views, likes or longevity as its metric; report.md, report.html and report_detailed.html were rebuilt after the last change.
