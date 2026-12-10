---
name: brief-intake
description: Scope the brand/product, record dated brand evidence, choose benchmark/partial/launch (ask on pack/logo-only), and write brief.json. Step 1.
---

# Brief intake

## Goal
A sourced `brief.json` for a new scope, or a legacy brief for an existing
pre-migration run. Read `docs/report/REPORT_SPEC.md` (selected
`REPORT_SPEC (1).md`), `REPORT_TRACKS.md` and `docs/report/MIGRATION.md`
before creating a new brief. A new brief **must** record a mode; absence of
`mode` is only for pre-migration briefs, not a shortcut around the renderer gate.

## New scoped brief: track selection and migration gate
1. Use the base intake steps below to capture the product, model/range, market
   and window. Check the brand's own accounts and ad libraries for *this
   product*; record `scope_date`, each checked public URL in `scope_sources`
   (including pages with no matching material), and each observed item in
   `scope_evidence`: `kind`, `product_match`, `source_url`, `published` when
   known and `active` only when verified. Different-product ads are not
   product ads. A missing or inaccessible source is a coverage gap, not proof
   that nothing exists; never claim an exhaustive search.
2. One product paid ad or three product organic posts in the window selects
   `benchmark`. Fewer, an eligible old creative (up to 12 months), a draft or
   a product site page selects `partial`. Brief only selects `launch`.
   **Pack/logo only is ambiguous**: ask the client to choose partial or
   launch and record their answer; do not guess.
3. For partial/launch, gather `audience`, `price`, `where_sold` and
   `plan.promise`, `plan.proof`, `plan.assets`, `plan.channels`,
   `plan.budget_level` (plus `plan.launch_window` for launch). Ask all missing
   questions together, at most eight. Use `"not given"` for unknown
   *string* fields, `[]` for unprovided proof/assets/channels; never turn an
   unprovided proof into a claimed fact. Keep `plan.budget_level` within the
   schema's enum, including `"not given"`.
4. Write the base brief **without `mode`**, preview
   `python tools/select_track.py <run>`, verify the evidence, then
   `python tools/select_track.py <run> --apply`. For pack/logo-only run
   `--apply --mode partial` or `--apply --mode launch` only after the client
   answers. The tool saves `mode` and `mode_reason`; do not manually change
   a saved track mid-run. After discovery,
   `python tools/pipeline.py <run> track` applies the same selection and
   refuses if the sourced evidence is missing. Validate with
   `python tools/validate.py <run> brief.json`; explain the track and its
   evidence to the client in one sentence.
5. Continue to competitor discovery and its approval gate. After approval,
   steps 3–8 run the three-track pipeline: collection with `kind`, full
   roster merge, tracked stats/decisions, seven-section report and tracked
   review. Do not strip `mode` to run the legacy renderer.

## Base intake steps (fill these before track selection)
1. Read the user's request. The only required fields are **brand** and **product** (or category). If either is missing, ask for it in one short question and stop.
2. Fill the optional fields from the request when given; otherwise use these defaults:
   - `market`: "India"
   - `platforms`: ["Instagram", "Facebook", "YouTube"]
   - `time_window_days`: 90
   - `creatives_per_competitor`: 3
   - `brand_creatives`: 3 **only for legacy**. For a new launch, set 0;
      partial has no mandatory C0 quota. Never treat a pack/logo as an ad.
   - `competitors_given`: [] (step 2 will find them)
   - `brand_links`: [] (step 2 will find them)
   - `pipeline_version`: 2 (enables the strict destination, strategy and source-plan contract)
   - `destination_type`: ask for the page type the content should send people to (`product_page`, `collection_page` or `unknown`). Ask for `landing_url` when the type is known. Never guess a product page from a collection URL.
   - `success_metric`: ask for the first-party metric; never invent one.
   - `strategy_status`: `provided` when the user gave positioning, jobs or entry points; otherwise `not_provided`.
3. Set `product_type` to the generic type of the product, without brand, ingredient or variant (e.g. "Vitamin C face wash" → "face wash", "Onion hair oil" → "hair oil"). Step 3 uses it to keep creatives on the product.
4. Set `product_scope`: `"model"` when the product is one item (one SKU or one model, e.g. "Vitamin C face wash", "Airdopes 141"), `"range"` when it names a line with several models (e.g. "Airdopes", "Rockerz headphones"). If the product names a line and the user did not say which model, **ask one short question and wait**: "<product> has several models. Benchmark one model (which one?) or the whole range?" Never pick a model yourself. Use the user's answer: a model → put it in `product`, scope `"model"`; the whole range → keep the range name, scope `"range"`.
   - **If the request supplies a website link with several product groups**, open the link and list the groups before choosing a scope. If one group is clearly named, keep it as `product` with scope `"range"` (or `"model"` for one item). If more than one group is plausible, ask one question: "The site has [groups]. Which one should this report cover?" A group link is not a reason to mix categories.
   - **Never put several unrelated groups into one run.** If the client wants all groups, start one run per group (shared competitors may be reused) and say so; a portfolio average is not a benchmark. Record the supplied link in `brand_links` and the selected group in `product`.
5. Put anything else the user said in `notes`, in their words. Then fill the strategy fields **only from what the user said**; never invent them:
   - `brand_positioning` (their words), `campaign_goal`, `target_audience`, `must_keep_assets`, `success_metric`, `constraints`.
   - `positioning`: the same positioning split into `alternative` (what the customer uses instead), `category`, `unique_attribute`, `value`, `best_fit_customer`. Fill it only when the request or the brand's own site states all five; otherwise leave it out and keep the prose in `brand_positioning`.
   - `jobs` (1–3): what the customer is hiring the product for, in the user's words.
   - `entry_points` (1–3): the situations or occasions that should cue the brand.
   - `negative_persona`: who the brand does not want to serve.
   - `insight`: the tension the content should exploit, when the user states one.
   Empty is allowed (`""`, `[]` or the field absent). If `positioning`, `jobs` or `entry_points` is empty, say once in the brief summary that the decisions will be provisional rather than brand-gated. Never fill them with generic marketing language.
6. Write `brief.json` and validate it against `schemas/brief.schema.json`.
 7. Show the user the brief in 3–4 lines (brand, product and scope, competitors given or "to be found", platforms, window). For a new scope, do the track selection above before continuing to step 2.

## Output
Base `brief.json` example; new briefs also require the sourced scope and a
selected `mode`/`mode_reason` (and, for partial/launch, the plan fields):
```json
{"brand": "Mamaearth", "product": "Vitamin C face wash", "product_type": "face wash", "product_scope": "model", "brand_links": [],
 "competitors_given": [], "market": "India", "platforms": ["Instagram", "Facebook", "YouTube"],
 "time_window_days": 90, "creatives_per_competitor": 3, "brand_creatives": 3, "notes": "",
 "pipeline_version": 2, "destination_type": "product_page",
 "landing_url": "https://example.com/products/vitamin-c-face-wash",
 "brand_positioning": "", "campaign_goal": "", "target_audience": "", "must_keep_assets": [],
 "success_metric": "", "strategy_status": "not_provided", "constraints": [],
 "jobs": [], "entry_points": [], "negative_persona": "", "insight": ""}
```
