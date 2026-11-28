---
name: benchmark-synthesis
description: Turn analyses into a cohort-aware benchmark and decision brief - table stakes, differentiators, white space, a double-down/fix/test/stop summary and 2-3 test cards. Step 5.
---

# Benchmark synthesis

## Goal
`synthesis.json`: what competitors do, what is table stakes versus differentiator versus white space, what the brand should double down on, fix, test or stop, and 2–3 testable content hypotheses. Every number comes from `stats.json`; every candidate decision comes from `decisions.json`.

## Steps
1. Run `python tools/stats.py <run folder>` and then `python tools/decide.py <run folder>`. Read `brief.json`, `competitors.json`, `creatives.json`, `stats.json`, `decisions.json` and the analysis files.
   - `stats.json` gives counts, the cohort, competitor coverage and confidence.
   - `decisions.json` gives rule-based option classes, claim–proof pairs, brand cues and video sequences.
2. **State the cohort** in the competitor/brand notes: direct product first, then same product type, then brand range; paid versus organic; source window; how many competitors cover each pattern. Do not let one competitor's near-duplicate variants become "the market."
3. **Per competitor** (`competitor_notes`): `recurring` (3–5 things that repeat, with count and IDs), `standout_creatives` (1–2 with a reason), `note` (2–3 sentences on the approach).
4. **Market patterns** (`market_patterns`): use the `decisions.json` evidence class.
   - `table_stakes`: ≥60% of the comparable market. Only call it "most" when the class is table_stakes and at least 2 competitors cover it.
   - `differentiator`: 20–59%, credible and brand-fit.
   - `white_space`: <20%. Say "rare" or "unused"; do not call scarcity an opportunity by itself.
   - `insufficient`: <5 creatives or <2 competitors. Do not make a market claim; say the sample is too thin.
   - Write `common`, `rare_or_missing`, `evidence` and `stats` (`{"option", "n", "of", "group": "market"}`).
5. **Brand baseline** (`brand_baseline`): the brand's own creatives, not counted as market. `note` compares the brand with the market; `vs_market` records the useful differences with brand and market `stats`.
6. **Decision summary** (`decision_summary`): 3–5 decisions total, across:
   - `double_down`: proven pattern the brand should own;
   - `fix`: a table stake the brand misses or does weakly;
   - `test`: a white-space/differentiator hypothesis worth a controlled test;
   - `stop`: something the brand does that is common but off-brand, unsafe or irrelevant.
   One stop is enough; never pad. Each sentence names the parameter/option, the cohort and the evidence.
7. **Test cards** (`test_candidates`): 2–3 cards. Each has `hypothesis`, `control`, `variant` (one changed variable), `metric` (first-party), `guardrail`, `priority` and `evidence` IDs. Never use competitor views, likes or longevity as the success metric.
8. **Headline findings**: 3–5 one-line decisions a brand manager should read first, each with its evidence and confidence.
9. Write `synthesis.json` and validate it. `decisions.json` must pass its schema; if it is missing or stale, rerun `stats.py` and `decide.py`.

## Rules
- Count, don't estimate: every number must match `stats.json`. Do not invent percentages.
- Product focus: check `product_match`; say when a pattern rests mostly on `Brand range` or `Same product type`.
- No performance claims: no "this works better" or "best performing." Longevity and public engagement are selection signals only.
- Recommendations are hypotheses to test, not guarantees.
