---
name: benchmark-synthesis
description: Build mode-aware stats, decision candidates and synthesis: brand comparison for benchmark/partial, market-only Must-haves/Ownable spaces for launch, with unlock gates. Step 5.
---

# Benchmark synthesis

## Which tool to run
Read `brief.json` → `mode`. If `mode` is present, this is a tracked run:
run `python tools/tracked_stats.py <run>` and
`python tools/tracked_decide.py <run>` (not `stats.py`/`decide.py`), then
write `synthesis.json` against `schemas/tracked_synthesis.schema.json`.
If `mode` is absent, the legacy procedure at the end still applies.

## Tracked synthesis
1. Read `stats.json` (`mode`, `confidence`, `parameters`, `cohort`,
   `unscored_material`) and `decisions.json` (`parameter_decisions`,
   `claim_proof_pairs`, `risk_candidates`, `message_house`).
2. **Benchmark/partial:** `market_patterns` use classes `table_stakes`
   (≥60%), `differentiator` (20–59%), `white_space` (<20%) and
   `insufficient` (<5 answers or <2 competitors). `brand_baseline` compares
   only parameters the brand material supports; absent material is
   "Not covered", never "behind". Partial groups missing production needs
   in `decision_summary.before_you_advertise`, each with what to make.
   Drafts stay labelled as drafts in every note.
3. **Launch:** no brand baseline (`brand_baseline: null`). Use
   `market_standard` (≥60%), `common` (20–59%), `rare` (<20%) and
   `insufficient`. Decision boxes are `must_haves` (positive market
   standards), `ownable` (rare, positive, and backed by a proof in
   `brief.plan.proof` or a clearly stated proof need), `launch_tests` and
   `avoid` (observed `risk_candidates`, not invented traps). Every
   ownable item names its proof; no brand score words anywhere.
4. Confidence counts **competitor creatives only** (`stats.confidence`).
   Below the unlock threshold (5 creatives/2 brands for A/B; 9/3 for C),
   mark the run pilot in `coverage` and keep decision boxes locked.
5. `test_candidates`: 1–3. Each has a single changed variable
   (`variant_a` vs `variant_b`), a first-party `metric` laddered to the
   brief's success metric where given, a `guardrail`, and a `heart`
   dimension. Launch cards are A/B launch variants, not brand control
   comparisons. Public views/likes/days-running are never metrics.
6. Copy every number from `stats.json` with its denominator and source
   IDs. No spend, reach or sales claims. `headline_findings`: 3–5 plain
   sentences for a manager. `competitor_notes`: one per competitor.
7. Validate `synthesis.json`; do not write `recommendations.json` yet.

## Legacy goal (brief without `mode`)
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
   - Also write the structured `option`, `evidence_class` and `n`/`of` for the pattern. The review gate checks that the class matches `decisions.json`; prose must not upgrade a thin sample into a market rule.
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
      Specify the direction correctly: costs must not rise; recall, conversions and redemption must not fall unless there is a stated reason. A guardrail is not a performance claim.
    - `guardrail_direction`: `must_not_rise`, `must_not_fall` or `must_not_change`, matching the first guardrail clause.
    - `metric_type`: `first_party`; `public` is never a valid test metric.
    - `changed_variable`: a one-item list naming exactly one changed variable, e.g. `["quality copy block"]`; two items or a phrase naming two changes fail the gate.
    - `priority` and `evidence` IDs.
8. **Headline findings**: 3–5 one-line decisions a brand manager should read first, each with its evidence and confidence.
9. Write `synthesis.json` and validate it. `decisions.json` must pass its schema; if it is missing or stale, rerun `stats.py` and `decide.py`.

## Rules
- Count, don't estimate: every number must match `stats.json`. Do not invent percentages.
- Product focus: check `product_match`; say when a pattern rests mostly on `Brand range` or `Same product type`.
- No performance claims: no "this works better" or "best performing." Longevity and public engagement are selection signals only.
- Proof means a visible, readable source, not merely a badge, an asterisk or an unsupported superlative. If the qualifying text cannot be read, say so rather than guessing B18 compliance.
- A stop about B18 asterisked terms must add `risk_observations.B18` with the measured readability evidence (contrast, size and position). The option alone never proves that the terms are unreadable.
- When a pilot's sample is below a decision gate, describe the observation and its limitation; do not recast it as a market-wide rule.
- Recommendations are hypotheses to test, not guarantees.
