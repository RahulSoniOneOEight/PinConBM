# Report migration status — draft, not ready for client delivery

The selected source was `REPORT_SPEC (1).md` (not the older `REPORT_SPEC.md`).
The canonical copies for this repo are `REPORT_SPEC.md`, `REPORT_TRACKS.md`,
`WRITING_STYLE.md`, and `VISUAL_GUIDE.md` in this directory, plus
`knowledge/glossary.json`. Corrections are recorded directly in those copies:
confidence for 15+ creatives / 2 competitors; applicable-parameter denominator;
source of numbers; OKLab distance scale; glossary proof and word count; metric
for an ad without a landing URL; and the pack-only track ambiguity.

## Implemented in this branch

- Canonical report documents and valid, bounded glossary.
- Optional `brief.mode` / `mode_reason` / partial-and-launch plan fields in the
  brief schema, without breaking old briefs.
- `scope_date`, checked `scope_sources` and dated, product-specific
  `scope_evidence`. `tools/select_track.py` previews or saves a track from
  de-duplicated evidence. Validation rejects a mode that conflicts with its
  evidence, and pack/logo-only requires a recorded human choice.
- Deterministic confidence, decision unlock and format-eligible parameter counts
  in `tools/report_contract.py`, with boundary tests.
- Legacy tools reject any explicit track **before writing old reports or stats**.
  Briefs without `mode` still use the old ten-section benchmark path.
- All eight skills, registry metadata, worker briefs and OpenCode wrappers
  distinguish the planned three-track contract from the runnable legacy
  path. New scopes may finish steps 1–2; instructions refuse tracked-mode
  worker jobs and report steps until their schemas/tools exist. Consistency
  tests cover the gate; these instructions do not implement the pipeline.
- `schemas/roster.schema.json`, `docs/report/CALENDAR_SPEC.md` and
  `tools/calendar_build.py` implement the standalone three-track XLSX workbook
  from sourced activity: exact Monday weeks, spanning ranges, an always-on
  band, separate broad/unknown dates, source hyperlinks and a launch Guide.
  The sample workbook is a structural reference, not imported into a run.

## Still required before this PR can be marked ready

1. Extend competitor approval, brand-material collection and complete intake
   questions: `C0` is optional in partial and absent in launch, and
   pack/site/draft material must be tagged without being scored as live ads.
   Capture and review the **full activity roster**, beyond the selected
   creatives; the standalone calendar builder cannot invent this input.
   Test all three tracks and approval gates. Track selection records supplied
   evidence; it does not search accounts or prove a negative by itself.
2. Implement mode-aware stats, decision gates, synthesis, recommendation and
   schema contracts. Do not call missing brand creatives "behind". Pilot boxes
   stay locked until evidence thresholds are met.
3. Implement the seven-section renderer, two HTML outputs
   (`report_summary.html`, `report_detailed.html`), mode-specific content and
   appendix, tooltip glossary, and 1280/390 px review in all three palettes.
   Keep any existing ten-section outputs explicitly legacy.
4. Add complete sample runs (A/B/C), review validators and end-to-end tests:
   count provenance, single-variable test cards, proof tags, per-format
   denominators, draft labels, launch plan, calendar input provenance and
   workbook inspection in a spreadsheet viewer. The calendar builder has
   structural tests and an inspected approximate image preview, but has not
   had application-rendered visual review here.
5. Only then replace the migration gates in `AGENTS.md` and the skills.

This branch is deliberately fail-closed: do not merge or call it a completed
three-track implementation until these items and the visual review pass.
