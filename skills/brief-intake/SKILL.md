---
name: brief-intake
description: Turn the user's request (brand + product, optional competitors and settings) into a complete research brief. Step 1 of the content benchmark run.
---

# Brief intake

## Goal
A complete `brief.json` in the run folder, so later steps never have to ask the user again.

## Track migration gate
For a new brief, read `docs/report/REPORT_TRACKS.md` before selecting a mode. Search the
brand's accounts and ad libraries for product-specific material in the window; do not
assume the brand has ads. Record `mode` and `mode_reason` in the brief. One paid ad or
three organic posts in the window qualifies for benchmark. Fewer posts, drafts, a
recent old ad or a product site page qualifies for partial. A brief with no ads is
launch; **a pack or logo alone fits both partial and launch in the current specification,
so ask which report the client wants rather than guessing**. For partial/launch, ask
for the additional fields listed in the tracks spec, up to eight grouped questions.
Record unanswered facts as `"not given"`; never invent a promise, proof or price.
Record `scope_date`, every checked URL in `scope_sources` (including searches with no
matches), and each item in `scope_evidence` with a public `source_url`,
`product_match` (`this_product`, `other_product`, `unknown`), and `kind`
(`paid_ad`, `organic_post`, `old_creative`, `draft`, `site_page`, `pack_shot`,
`logo`). Dated posts and old creatives need `published` (YYYY-MM-DD).
A paid ad with no published date must have verified `active: true`.
Do not count the same URL twice. Preview with `python tools/select_track.py <run>`;
once checked, use `--apply` to save the track. For pack/logo-only, ask the client
and pass `--mode partial` or `--mode launch` **only after the answer**.
Validate with `python tools/validate.py <run> brief.json`.
After the brief is validated, **stop**: collection, synthesis, renderer and review for
explicit tracks are not yet implemented (see `docs/report/MIGRATION.md`). The
benchmark-only steps below are for old runs without `mode`.

## Steps
1. Read the user's request. The only required fields are **brand** and **product** (or category). If either is missing, ask for it in one short question and stop.
2. Fill the optional fields from the request when given; otherwise use these defaults:
   - `market`: "India"
   - `platforms`: ["Instagram", "Facebook", "YouTube"]
   - `time_window_days`: 90
   - `creatives_per_competitor`: 5
   - `brand_creatives`: 5 (the brand's own creatives, the baseline)
   - `competitors_given`: [] (step 2 will find them)
   - `brand_links`: [] (step 2 will find them)
3. Set `product_type` to the generic type of the product, without brand, ingredient or variant (e.g. "Vitamin C face wash" → "face wash", "Onion hair oil" → "hair oil"). Step 3 uses it to keep creatives on the product.
4. Set `product_scope`: `"model"` when the product is one item (one SKU or one model, e.g. "Vitamin C face wash", "Airdopes 141"), `"range"` when it names a line with several models (e.g. "Airdopes", "Rockerz headphones"). If the product names a line and the user did not say which model, **ask one short question and wait**: "<product> has several models. Benchmark one model (which one?) or the whole range?" Never pick a model yourself. Use the user's answer: a model → put it in `product`, scope `"model"`; the whole range → keep the range name, scope `"range"`.
5. Put anything else the user said in `notes`, in their words. Then fill the strategy fields **only from what the user said**; never invent them:
   - `brand_positioning` (their words), `campaign_goal`, `target_audience`, `must_keep_assets`, `success_metric`, `constraints`.
   - `positioning`: the same positioning split into `alternative` (what the customer uses instead), `category`, `unique_attribute`, `value`, `best_fit_customer`. Fill it only when the request or the brand's own site states all five; otherwise leave it out and keep the prose in `brand_positioning`.
   - `jobs` (1–3): what the customer is hiring the product for, in the user's words.
   - `entry_points` (1–3): the situations or occasions that should cue the brand.
   - `negative_persona`: who the brand does not want to serve.
   - `insight`: the tension the content should exploit, when the user states one.
   Empty is allowed (`""`, `[]` or the field absent). If `positioning`, `jobs` or `entry_points` is empty, say once in the brief summary that the decisions will be provisional rather than brand-gated. Never fill them with generic marketing language.
6. Write `brief.json` and validate it against `schemas/brief.schema.json`.
7. Show the user the brief in 3–4 lines (brand, product and scope, competitors given or "to be found", platforms, window). Do not wait for approval; continue to step 2.

## Output
`brief.json`, for example:
```json
{"brand": "Mamaearth", "product": "Vitamin C face wash", "product_type": "face wash", "product_scope": "model", "brand_links": [],
 "competitors_given": [], "market": "India", "platforms": ["Instagram", "Facebook", "YouTube"],
 "time_window_days": 90, "creatives_per_competitor": 5, "brand_creatives": 5, "notes": "",
 "brand_positioning": "", "campaign_goal": "", "target_audience": "", "must_keep_assets": [],
 "success_metric": "", "constraints": [],
 "jobs": [], "entry_points": [], "negative_persona": "", "insight": ""}
```
