---
name: benchmark-synthesis
description: Turn analyses into a cohort-aware benchmark and decision brief - table stakes, differentiators, white space, a double-down/fix/test/stop summary and 2-3 test cards. Step 5.
---

# Benchmark synthesis

> **Migration gate:** Legacy benchmark only. `docs/report/REPORT_TRACKS.md` defines
> different decisions and gates for partial and launch. Stop for any new
> `brief.mode` run until mode-aware stats, synthesis and review are implemented;
> do not label brand-missing parameters "behind" or invent a brand baseline.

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
5b. **Message house** (`decisions.json` → `message_house`): it is derived from the sample (B03 promise, B05 support, B16 proof), not the brand's approved house. Compare brand and market in the `brand_baseline` note and say "observed, not approved" once. Never present it as the brand's strategy.
6. **Decision summary** (`decision_summary`): 3–5 decisions total, across `double_down`, `fix`, `test`, `stop`. One stop is enough; never pad. Each sentence names the parameter/option, the cohort and the evidence. Apply the gates — a decision that fails its gate is written as `test` or left out, never softened into a claim:
   - `double_down`: evidence class is table_stakes or differentiator **and** the brand already does it (`brand.n` > 0 in `decisions.json`) **and** visible proof exists (B05 supporting fact or B16 proof) **and** it does not contradict `brief.positioning` or `insight`.
   - `fix`: class is table_stakes **and** the brand's share is clearly below the market's.
   - `test`: class is white_space or differentiator **and** the card names a job or entry point from the brief **and** the metric is first-party.
   - `stop`: the brand does it **and** (B18 claim without proof, B17 category-generic differentiation, or a brand-cue conflict in B21/S06).
   - If `brief.positioning`, `jobs` or `entry_points` is empty, keep the decision but say the gate could not be applied; do not invent a positioning.
7. **Test cards** (`test_candidates`): 2–3 cards, each with:
   - `class`: `proven`, `adjacent` or `experimental` (70/20/10). With 3 cards, at least one must be adjacent or experimental; never three proven bets.
   - `hypothesis`, `tension` (the friction the change exploits), `job` (the brief job or entry point it serves, when the brief has one), `control`, `variant` (one changed variable).
   - `metric`: first-party and laddered to `brief.success_metric`; no competitor views, likes, followers, reach or longevity.
   - `heart`: the HEART dimension the metric measures (`happiness`, `engagement`, `adoption`, `retention`, `task_success`).
   - `guardrail`: what must not get worse (brand recall/consideration, CPA, unsubscribe, brand search).
   - `priority` and `evidence` IDs.
8. **Headline findings**: 3–5 one-line decisions a brand manager should read first, each with its evidence and confidence.
9. Write `synthesis.json` and validate it. `decisions.json` must pass its schema; if it is missing or stale, rerun `stats.py` and `decide.py`.

## Rules
- Count, don't estimate: every number must match `stats.json`. Do not invent percentages.
- Product focus: check `product_match`; say when a pattern rests mostly on `Brand range` or `Same product type`.
- No performance claims: no "this works better" or "best performing." Longevity and public engagement are selection signals only.
- Recommendations are hypotheses to test, not guarantees.
