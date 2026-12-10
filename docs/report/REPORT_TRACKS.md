# Report tracks: benchmark, partial, launch

**For:** every agent in the run (scope, collection, analysis, synthesis, report, review).
**Goes with:** `REPORT_SPEC.md` (format), `WRITING_STYLE.md` (words), `VISUAL_GUIDE.md` (look).
`REPORT_SPEC.md` describes the **benchmark** track in full. This file says what changes in the other
two, and how to choose.

---

## 1. The three tracks

| Track | Client has | The report answers | Brand is scored? |
|---|---|---|---|
| **A · Benchmark** | Live ads or posts for the product (at least 1 paid ad, or 3 organic posts, in the window) | How do we compare, and what should we change? | Yes, every parameter |
| **B · Partial** | Some brand material but too little for A: pack shots, website, a few old or organic posts, a draft ad | How do we compare where we can, and what is missing before we advertise? | Only where material exists |
| **C · Launch** | Only a brief (maybe a pack or logo); no ads yet | What does it take to enter this shelf, and where can we stand out? | No. The brief stands in for the brand |

The track is chosen once, at scope (step 1), written to `brief.json` → `mode`, and shown in the
hero badge. Every later step reads it. The track never changes mid-run; if new material arrives,
start a new run.

**One subject per run.** A run covers one product, one product line, or one product group.
If a supplied website contains several groups, ask which group the report is for; never average
groups into one benchmark. The client can ask for one run per group. `product_scope` has
`model` and `range`; use `range` for the selected group/page when it contains several models,
and keep the exact chosen group in `product`.

---

## 2. Choosing the track (step 1, scope)

```
Does the brand have creatives for this product, live or published in the window?
├─ Yes: ≥ 1 paid ad or ≥ 3 organic posts  ──────────────► A · Benchmark
├─ Some: fewer than that, OR site pages / draft or
│        older creatives (≤ 12 months)             ──────► B · Partial
├─ Pack/logo only (B and C overlap)                ──────► ASK CLIENT: partial or launch?
└─ None: only a brief                              ──────► C · Launch
```

Rules:
- Check, don't assume: search the brand's ad libraries and accounts before asking the client.
- A creative for a **different product** of the same brand counts only as "brand range" material
  (track B for this product), never as the product itself.
- Tell the client the track and why in the scope approval message, in one sentence:
  "We found no live ads for Dhak Blend, so this will be a launch report: the market only, with your
  brief as the plan."

---

## 3. What the brief must give us

All tracks need the base fields. B and C need more, because the brief does part of the brand's job.

| Field (`brief.json`) | A | B | C | Ask if missing |
|---|---|---|---|---|
| `brand`, `product`, `category`, `market` | ✓ | ✓ | ✓ | "Which product is this for, and in which market?" |
| `price`, `where_sold` (own site, marketplaces, shops) | ✓ | ✓ | ✓ | "What will it cost, and where will people buy it?" |
| `competitors` (3–5) or permission to choose | ✓ | ✓ | ✓ | "Which brands do you lose sales to? Or shall we choose?" |
| `audience` | — | ✓ | ✓ | "Who is it for, in one line?" |
| `plan.promise` | — | ✓ | ✓ | "What is the one thing you want people to believe?" |
| `plan.proof[]` (only things the brand can show) | — | ✓ | ✓ | "What can you prove: certifications, origin, awards, tests, reviews?" |
| `plan.assets[]` (logo, colours, pack, photos; draft is fine) | — | ✓ | ✓ | "Do you have a logo, colours or pack design yet? Please share." |
| `plan.channels[]`, `plan.budget_level` (organic / small paid / full launch) | — | ✓ | ✓ | "Where will you advertise, and roughly how big is the launch?" |
| `plan.launch_window` | — | — | ✓ | "When do you plan to launch?" |
| `plan.tone` (optional), `plan.no_go[]` (optional) | — | — | ✓ | "Anything you will never say or show?" |

Ask **all missing questions in one message**, at most 8. If the client does not answer, carry on
with what you have, write `"not given"` in the field, and say so in section 03. Never invent a
promise, proof or price.

---

## 4. Collection and sample size

| | A · Benchmark | B · Partial | C · Launch |
|---|---|---|---|
| Brand | Its creatives (as today) | Everything that exists: posts, ads, pack shots, site hero images, draft ads (marked `draft`) | Pack and logo only, if given (`pack_check`) |
| Competitors | 1–3 creatives each | 2–4 each | **3–5 each**, at least 3 competitors |
| Full roster (for the calendar) | Yes | Yes | Yes, and it matters most here |
| Unlock threshold (decisions open) | ≥ 5 competitor creatives, ≥ 2 brands | same | ≥ 9 competitor creatives, ≥ 3 brands |

In C the market is the whole evidence, so the bar is higher. Below the threshold the report runs in
pilot mode (locked boxes, "Pilot" badge), as in `REPORT_SPEC.md` §4.

Brand material in B is tagged by kind in `creatives.json` → `kind`: `ad`, `organic`, `pack_shot`,
`site_page`, `draft`. Only `ad` and `organic` are scored as ads. `pack_shot` and `site_page` get the
pack check (§6). `draft` is scored but labelled "Draft, not yet live" everywhere it appears.

---

## 5. Analysis and decisions (steps 4–6)

### Statuses in the scorecard

| Status | A | B | C |
|---|---|---|---|
| Ahead / Parity / Different / Behind | ✓ | ✓ where material exists | ✗ never |
| Not covered (no brand material of that kind) | ✓ | ✓ (common) | ✗ |
| **Market standard** (≥ 60% of competitor creatives) | — | — | ✓ |
| **Common** (20–59%) | — | — | ✓ |
| **Rare** (< 20%) | — | — | ✓ |
| **Plan fit** (from the brief): Planned · Not decided · Conflicts | — | optional column | ✓ |

`Plan fit` rules (C, and B when the brief has a plan):
- **Planned**: the brief says the brand will do this (e.g. promise = quality and the market standard is quality).
- **Not decided**: the brief says nothing about it.
- **Conflicts**: the brief says something that goes against a market standard (e.g. price-led promise on a quality-led shelf). Not wrong, but must be a choice, so say so.

### Decision boxes

| A · Benchmark / B · Partial | C · Launch | Gate in C |
|---|---|---|
| **Double down** | **Ownable spaces**: things few or no competitors do that fit the brief and its proof | option is Rare, positive, and the brief has the proof to back it |
| **Fix** | **Must-haves**: things buyers will expect because most competitors do them | option is a Market standard and positive |
| **Test** | **Launch tests**: what to test in the first 4–8 weeks | from Ownable spaces and Not decided items |
| **Stop** | **Avoid**: traps seen in the market (unbacked superlatives, unreadable small print, generic claims, missing brand cues) | risk option seen in ≥ 1 competitor creative |

In B, add one more box: **Before you advertise**: gaps that exist because material is missing (no
video, no proof line, no logo lockup), with what to make. This replaces many Not covered rows with
actions.

### Synthesis (`benchmark-synthesis`)

- Read `brief.json` → `mode` first. Use the box names and gates for that track.
- In C, every Ownable space and every idea must name the proof from `plan.proof` that backs it. If no
  proof exists, say what proof is needed: "You need a third-party award or rating before you can claim this."
- In C, a market pattern is described as what buyers are used to seeing, never as what is "right".

---

## 6. Pack check (B and C, when a pack or logo is given)

A light check, never called an ad score. It answers: will the pack and logo read and stand out next
to the competitors?

| Check | How |
|---|---|
| Logo legibility | contrast of the logo on the pack and on its likely background (≥ 3:1) |
| Name legibility | product name height and contrast on a phone-size thumbnail (≥ 4.5:1, ≥ 2.5% of height) |
| Shelf stand-out | the pack's dominant colours vs each competitor's (Euclidean OKLab distance × 100; flag if < 10 from any competitor). Record the sampled colours and measured distance; this is a similarity screen, not proof of shelf performance. |
| Brand cues | logo, colour, distinctive shape or pattern present? |
| Proof on pack | certification, origin or award marks visible? |

Shown in section 03 (C) or 5.1 (B) as a strip of the brand's pack next to competitor packs, with
pass / check marks.

---

## 7. The report, section by section

`REPORT_SPEC.md` gives the full benchmark (A) rules. Only differences are listed here.

### Hero

| | A | B | C |
|---|---|---|---|
| `hero.title` | "[Brand] vs the [shelf]" | "[Brand] vs the [shelf]: what exists and what is missing" | "Entering the [shelf]: what [Brand] needs to launch" |
| Badge | "Benchmark · n creatives · confidence" | "Partial benchmark · n brand items · confidence" | "Launch plan · market only · n competitor creatives · confidence" |
| Collage | brand ad in front | brand material in front (draft label if draft) | competitor ads only, brand pack in front if given |

### 01 At a glance

- A: 3 learned + 3 actions.
- B: 3 learned + 3 actions, and one line: "We could compare n of m applicable parameters; the rest need material you do not have yet." Compute `m` from the formats in this run (44 for photo-only, 54 when video is present); exclude parameters that cannot apply.
- C: **3 things the market does** (with counts) + **3 launch moves** (each tied to Must-have,
  Ownable space or Avoid). Confidence note says the report is market-only.

### 02 What to do next

- A: as in `REPORT_SPEC.md`.
- B: four boxes + **Before you advertise** (listing the missing material, each with "make this").
- C: **Must-haves · Ownable spaces · Launch tests · Avoid**. Each box opens with its plain meaning:
  - Must-haves: "What buyers expect, because most competitors do it. Skip these only by choice."
  - Ownable spaces: "What few or no competitors do and your brief can back. Your best chances to stand out."
  - Launch tests: "What to try in your first weeks, one change at a time."
  - Avoid: "Mistakes we saw in competitor ads. Don't copy them."
- Test cards in C have no brand control. Use an **A/B pair of launch variants**: `variant_a`,
  `variant_b` (one difference), metric, guardrail.

### 03 What we compared

- A: as in spec.
- B: add a **Brand material** table: each item, its kind (ad, organic, pack shot, site page, draft),
  date, and what it could be scored on.
- C: replace the brand with a **Your plan** card from the brief (promise, audience, price, where sold,
  proof, channels, launch window), with "not given" where missing. Add the pack check strip if a pack exists.

### 04 Key findings

- A: annotated brand ad first.
- B: annotated brand item (draft or pack shot is fine, labelled).
- C: **two annotated competitor ads**: "Learn from" (the strongest, by days running or engagement)
  and "Avoid" (the one with the clearest trap). Findings describe the market and end with what it
  means for the launch.

### 05 [Brand] vs the market → C: "The market and your plan"

- **5.1** A/B: Where [Brand] stands. C: **What the market says and where your plan fits**: market
  message house next to the planned one from the brief; positioning map with competitors as solid dots
  and the brand's **planned** spot as a hollow, dashed dot labelled "Planned"; funnel of the market.
- **5.2** A: Scorecard with statuses. B: same, with many Not covered rows grouped at the end under
  "Needs material". C: **Market standards** table: parameter · what competitors do · how common
  (Market standard / Common / Rare with counts) · Plan fit · what it means for the launch.

### 06 Competitor profiles

Same in all tracks. In C, each profile adds one line: "What to take from them" and "What to avoid".

### 07 Content ideas

- A, B: as in spec. In B, ideas that need missing material say so ("Needs a 9:16 video").
- C: **Launch content plan**: the first 4–6 creatives in the order to make them, grouped by funnel
  stage (Awareness, Consideration, Action), each with format and platform, hook, the proof it uses
  (from `plan.proof`), the Must-have or Ownable space it serves, and the launch test it belongs to.
  Add a **13-week plan**: weeks 1–4 prove, 5–9 scale, 10–13 compound, adjusted to
  the calendar. Author it in `report_content.ideas.weeks`; the workbook uses
  the same labels, modules, KPIs and gates. Only avoid a festival push when
  its timing is separately verified; a few recorded competitor posts do not
  establish a quiet market.

### Appendix A and B

- A: notes for all creatives. B: brand items get notes only for parameters their kind supports.
  C: competitor notes only; pack check details if a pack exists.
- Appendix B states the track, why it was chosen, and the unlock threshold for that track.

### Activity workbook (all tracks)

Built from sourced, human-reviewed `roster.json` (see `CALENDAR_SPEC.md`).

- **Tracked runs:** `tools/workbook_build.py` writes **Summary**,
  **Past Activity Calendar** and **90-Day Plan**. The weekly and monthly
  matrices carry 2–3 observations plus tags per brand cell; the creative
  focus carries every record and source link; the plan carries the
  13-week sprint. The Summary's benchmark block uses this run's findings,
  not a benchmark workbook from another category.
- **Legacy runs:** `tools/calendar_build.py` keeps Guide / Calendar /
  Activity log. In C the Guide shows the fewest/most **recorded starts**
  by week, not a recommendation or proof of quiet advertising.

Festival and paid-budget information needs separate evidence; do not infer
it from this roster. In B, mark the brand's own activity rows so gaps are
visible.

---

## 8. Words to use and avoid per track

| | A · Benchmark | B · Partial | C · Launch |
|---|---|---|---|
| Brand comparisons | "Blue Tokai leads / matches / is behind" | same, plus "we could not compare this yet" | Never compare. "Most competitors…", "Your plan…" |
| Market patterns | "both competitor creatives…" | same | "buyers on this shelf are used to…" |
| Recommendations | "Test…", "Stop…" | add "Make… before you advertise" | "Launch with…", "Plan for…", "Avoid…" |
| Never | — | "Behind" for missing material | "Behind", "Ahead", "Parity", "your ad", any brand score |

All `WRITING_STYLE.md` rules apply to every track.

---

## 9. Schema and tool changes (implemented)

| File | Change |
|---|---|
| `schemas/brief.schema.json` | `mode` (benchmark / partial / launch), `mode_reason`, `audience`, `plan{promise, proof[], assets[], channels[], budget_level, launch_window, tone, no_go[]}` |
| `schemas/creatives.schema.json` | `kind` (ad / organic / pack_shot / site_page / draft) |
| `schemas/report_content.schema.json` | `plan_card`, `pack_check[]`, `before_you_advertise[]`, `learn_from`, `avoid_example`, `launch_plan{items[], weeks[]}`, test `variant_a`/`variant_b`; section titles chosen by mode |
| `schemas/decisions.schema.json` | `mode`; boxes `must_haves`, `ownable`, `launch_tests`, `avoid` for C; `before_you_advertise` for B |
| `tools/tracked_stats.py` | C: market-only stats, market-standard/common/rare; B: brand stats only over scoreable kinds |
| `tools/tracked_decide.py` | gates per mode (§5); C unlock threshold 9 creatives, 3 brands |
| `tools/render_tracked.py` | seven sections, scale/different statuses, scorecard or market standards, planned hollow dot, plan card, 13-week plan by mode |
| `tools/workbook_build.py` | three-tab Summary / Past Activity Calendar / 90-Day Plan workbook from the roster, report content and recommendations |
| `tools/review_tracked.py` | per-mode checks (§10), including the three-tab workbook and 13-week plan |
| `skills/*` | each skill reads `mode` first; `report-document` and `benchmark-synthesis` link to this file |

---

## 10. Review checks per track

All tracks: everything in `REPORT_SPEC.md` §7 and `WRITING_STYLE.md` §9.

| Check | A | B | C |
|---|---|---|---|
| Hero badge names the track | ✓ | ✓ | ✓ |
| No status on parameters the brand has no material for (Not covered instead) | ✓ | ✓ | — |
| Draft items labelled "Draft, not yet live" wherever shown | — | ✓ | — |
| "Before you advertise" box present and each item says what to make | — | ✓ | — |
| No brand score words: Ahead, Behind, Parity, "your ad" | — | — | ✓ FAIL |
| Every Ownable space and idea names proof from `plan.proof`, or says what proof is needed | — | — | ✓ FAIL |
| "Planned" dot is hollow and labelled; never solid | — | — | ✓ |
| Plan card shows "not given" for missing brief fields, never a guess | — | ✓ | ✓ |
| Launch plan has 4–6 items in make-order, each tied to a Must-have or Ownable space | — | — | ✓ |
| Calendar Guide has a source-qualified observed-starts note | — | — | ✓ |

---

## 11. Quick examples (coffee)

**B · Partial.** Brand has pack shots and two organic posts from last year, no ads.
Hero: "Sleepy Owl vs the specialty shelf: what exists and what is missing". Before you advertise:
"Make one 9:16 video: every competitor runs one, and you have none to compare." Scorecard: 31
parameters compared, 23 grouped under "Needs material".

**C · Launch.** Brief only: a single-estate filter coffee at ₹750, D2C, launching in January.
Hero: "Entering the specialty shelf: what Kaapi Co. needs to launch". Must-have: "Show the pack
large in the first second: 11 of 12 competitor creatives do." Ownable space: "Show the estate and
roast date: 1 of 12 competitors does, and your brief can prove both." Avoid: "Unsourced 'bestseller'
badges: 3 of 12 competitor creatives use them with no proof." Launch plan item 1: "Awareness · 9:16
reel · Hook: the estate at sunrise · Proof: single-estate, roast date on pack · Serves: Ownable space 1."
