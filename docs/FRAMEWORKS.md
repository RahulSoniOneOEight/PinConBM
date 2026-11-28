# Frameworks used in PinCon Benchmark

The 54 parameters are the measurement. Frameworks are not parameters: they decide what a finding
means and what to do about it. A framework earns a place here only if it passes three tests:

1. it maps to an existing parameter or a brief field,
2. it changes a decision, a test card or a report claim,
3. it does not need data this run does not collect (reach, spend, sales, panels).

**Evidence grade and local relevance are different axes.** Binet & Field and Ehrenberg-Bass rest on
large replicated datasets, but they describe market-level effects a 15-creative sample cannot
identify; they are used as constraints and caveats, not as scores. Most practitioner frameworks are
useful wording, not evidence.

Grades: **A** peer-reviewed or institute research · **P** named practitioner book or paper ·
**X** proprietary, internal or blog-only convention.

## Implemented (10)

| # | Framework | Grade | Where it lives | What it changes |
|---|---|---|---|---|
| 1 | Positioning (Dunford) | P | `brief.positioning` (alternative, category, unique attribute, value, best-fit customer) | Feeds the double-down and white-space judgement and competitor discovery; a positioning conflict is a manual review check |
| 2 | JTBD | A/P | `brief.jobs` (1–3), `test_candidates[].job` | A test must name the job it serves; review rejects a test with no job when the brief has jobs |
| 3 | Category Entry Points | A | `brief.entry_points` (1–3), B12 occasion, `test_candidates[].job` | A test names a job or entry point; B12 is the observable proxy (occasion, not need-state) |
| 4 | Message house | X | `decisions.json` → `message_house` | Derived promise (B03), pillars (B05) and proofs (B16) for brand and market; always labelled observed, not approved |
| 5 | 70/20/10 | X | `test_candidates[].class` | proven / adjacent / experimental; with 3 cards, review rejects three proven |
| 6 | HEART + North Star | A/X | `test_candidates[].heart`, `metric`, `guardrail`; `brief.success_metric` | First-party metric only, HEART dimension named, guardrail required; the metric should ladder to the brief's success metric when one is given |
| 7 | 60:40 + 95:5 | A | Fixed method-note caveat (`tools/report_text.py`) | The sample is activation-skewed; the report says it is not a brand plan and computes no budget split |
| 8 | Hero / Hub / Hygiene | P | `recommendations[].role` | At most one hero, at least one hygiene; shown as a tag on each idea |
| 9 | Audience × journey × format (See-Think-Do-Care) | X/P | `recommendations[].stage`, `.format` | Review requires ≥2 funnel stages, ≥2 formats and no duplicate idea text |
| 10 | Insight → tension → idea | P | `brief.insight`, `test_candidates[].tension` | Every test card states the friction it exploits, not just the tactic |

## Used as a lens (no field, no check)

| Framework | How it is used |
|---|---|
| ABT (And–But–Therefore) | Wording in synthesis notes; B28 already encodes hook–context–problem–solve |
| AIDA / PAS / FAB | Already inside B28's options; named only when explaining a pattern, never counted twice |
| See-Think-Do-Care | Vocabulary for stage in recommendations |
| PESO | Channel role in idea wording; placement already names the platform |
| USP / single-minded proposition | B04 measures it; "one thing remembered" is a test-card rule |
| Voice & tone | S01–S25 and `brand_baseline` measure it; the report shows the observed signature, not a style guide |
| Creative territories | Grouping of the 5 ideas in report prose |
| Content scorecard | Per-asset review language in step 8 |

## Not used, and why

| Framework | Reason |
|---|---|
| StoryBrand SB7, Story Spine, brand archetypes, Golden Circle | Formula or cliché risk; not observable in a 15-creative sample. B28 already measures structure |
| Cultural strategy | High risk, unattributable in a benchmark; festivals and occasions are handled through B12/CEP |
| Brand key / onion | Enterprise governance tool; accepted as input text, not an artifact |
| Topic clusters, search intent, E-E-A-T | SEO programme, not creative execution |
| Content pyramid, COPE, lifecycle, ops maturity, flywheel, Bullseye | Content operations, not creative decisions |
| RACE, AARRR | B10 funnel stage already covers the useful part |
| Barcelona Principles | PR measurement |
| ESOV, Share of Search, MMM / geo-holdouts | Need spend, search or geo data the run does not collect |
| System1 5-star, Kantar Link | Proprietary pretest panels; the tool does not predict ad effectiveness |
| 1,000 true fans | Wrong business model for CPG/enterprise |

## Decision gates

| Decision | Gate | Frameworks behind it |
|---|---|---|
| **Double down** | class is table_stakes or differentiator **and** brand.n > 0 **and** visible proof (B05/B16) **and** no positioning conflict | Positioning, message house |
| **Fix** | class is table_stakes **and** brand share is below the market | CEP, positioning |
| **Test** | class is white_space or differentiator **and** a job or entry point is named **and** the metric is first-party | JTBD, CEP, HEART |
| **Stop** | brand does it **and** (B18 claim without proof, B17 category-generic, or a B21/S06 brand conflict) | Message house, USP |

`tools/review.py` enforces the parameter part of each gate: every decision line must name a
parameter ID whose row in `decisions.json` passes. Proof (B05/B16), positioning conflicts and
"off-brand" for a stop are manual checks in step 8. If the brief has no positioning, jobs or entry
points, the decision stands but is marked provisional; the agent never invents inputs to pass a gate.

## Rules for changing this page

1. **No framework becomes parameter 55.** The codebook stays at 54 so results stay comparable with
   the manual benchmark and the accuracy harness.
2. **A new gate needs a test.** Add it to `tests/test_frameworks.py`; a gate without a test is a wish.
3. **A framework name is never a finding.** The report may say "most competitors use a bold claim";
   it may not say "bold claims work".
4. **Remove what does not change a decision.** A framework that only adds vocabulary is shelfware.
