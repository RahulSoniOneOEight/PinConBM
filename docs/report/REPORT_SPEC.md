# Benchmark report: format and rules

**For:** the agent that writes the report (step 7, `report-document`) and the agent that checks it
(`report-review`).
**Goes with:** `WRITING_STYLE.md` (how to write) and `VISUAL_GUIDE.md` (how it looks).
**Reference:** the Blue Tokai detailed report (v6) is the worked example of this format.
**Tracks:** this file describes the **benchmark** track (the brand has live ads). For a brand with only
some material, or only a brief, read `REPORT_TRACKS.md` first: it says what changes in each section.

Each run delivers three files:

| File | What it is | Who builds it |
|---|---|---|
| `report_summary.html` | Sections 01–07: the answer, the evidence, the plan | `tools/render_tracked.py` from `report_content.json` |
| `report_detailed.html` | The combined report: sections 01–07 plus Appendix A and B | same |
| `activity_calendar.xlsx` | The three-tab tracked workbook: **Summary**, **Past Activity Calendar** (weekly + monthly + creative focus) and **90-Day Plan** | `tools/workbook_build.py` from `roster.json`, `report_content.json` and `recommendations.json`; legacy runs use `tools/calendar_build.py` |

`report_detailed.html` is the combined report: the executive summary comes first, then the
sections and appendices. `report_summary.html` is the short version of the same report.
Tracked runs also author `report_content.ideas.weeks` as a 13-week plan; the same labels,
modules and gates appear in the HTML and in the **90-Day Plan** workbook tab.

The agent writes **only words and choices** into `report_content.json`. Layout, charts, counts,
thumbnails, colours and links are made by the tools. Never write HTML.

---

## 1. Ground rules

0. **Read the track first.** `brief.json` → `mode` is `benchmark`, `partial` or `launch`. Section
   titles, decision boxes, scorecard columns and words differ by track (`REPORT_TRACKS.md`).

1. **Every number has a source in this run.** Prevalence and option counts come from `stats.json`
   and `decisions.json`; creative facts come from `creatives.json`; brief facts such as price and
   launch date come from `brief.json`; measured facts such as contrast come from the saved measures.
   Never count by hand, round differently, or carry a number from memory or another run.
   When you state an option count, add a `stats` entry so `review_tracked.py` can check it.
2. **One fact, one value.** If a number appears twice (e.g. in a finding and in the scorecard), it
   must be the same number with the same base ("2 of 3", not "2 of 3" and "67%").
3. **Name the creative.** Every claim about an ad cites its id in brackets, e.g. "(C0-1)". The tools
   turn ids into thumbnails and links.
4. **Say how sure we are, once.** The confidence level is stated in the hero badge and in At a glance.
   Do not tag every row "thin sample". Match your verbs to it (see `WRITING_STYLE.md` §6).
5. **Missing is not weak.** If the brand has no creative of a format, the status is **Not covered**,
   never **Behind**.
6. **Facts in draft copy are flagged.** Any fact in suggested ad copy (a date, origin, rating, rank,
   comparison with rivals) gets a `VERIFY` tag.
7. **Nothing internal reaches the client.** No file paths, tool field names, retries, deleted files,
   model names or notes from other runs.
8. **Plain English.** Follow `WRITING_STYLE.md`. Explain hard words on first use.

---

## 2. Structure at a glance

The report reads top-down: **answer first, then evidence, then plan, then reference.**

| Part | # | Section | The question it answers | Summary | Detailed |
|---|---|---|---|---|---|
| — | | **Hero** | What is this, and how sure is it? | ✓ | ✓ |
| The answer | 01 | **At a glance** | What did we learn and what should we do? | ✓ | ✓ |
| | 02 | **What to do next** | Which moves, and how do we test them? | ✓ | ✓ |
| The evidence | 03 | **What we compared** | Who, which ads, and what is missing? | ✓ | ✓ |
| | 04 | **Key findings** | What stands out across the sample? | ✓ | ✓ |
| | 05 | **[Brand] vs the market** | Where does the brand lead, match or lag? | ✓ | ✓ |
| | 5.1 | Where [Brand] stands | Message, main gaps and leads, positioning, funnel | ✓ | ✓ |
| | 5.2 | Scorecard: all N parameters | Every parameter with its status | ✓ | ✓ |
| | 06 | **Competitor profiles** | How does each rival play? | ✓ | ✓ |
| The plan | 07 | **Content ideas** | What should the brand make? | ✓ | ✓ |
| Appendix | A | **Creative-by-creative notes** | What exactly is in each ad? | | ✓ |
| | B | **Method and glossary** | How was it scored, and what do the words mean? | | ✓ |

Section titles are fixed (only `[Brand]` changes, using the brand's **short name**). Do not rename,
merge or drop sections. If a section has nothing to show, it still appears with one sentence saying why.

---

## 3. Section by section

Lengths are targets. `review_tracked.py` checks sentence length and the
review skill checks the guide lengths; a field far over its guide is shortened.

### Hero (`hero`)

| Field | What to write | Length |
|---|---|---|
| `hero.title` | A short claim naming the brand and the shelf it competes on. "Blue Tokai vs the specialty shelf". Not the product name. | ≤ 7 words |
| `hero.subtitle` | Product and report type. "Roasted & Ground Coffee · content benchmark". | ≤ 8 words |
| `dek` | What was compared, on how many creatives, and what kind of answer it gives. "Blue Tokai against two competitors, one creative each: a pilot that shows direction, not a market rule." | ≤ 25 words |

The tools add: market, date range, the platforms **actually collected**, the confidence badge
("Pilot · 3 creatives · low confidence"), the brand colour line and the creative collage.

### 01 At a glance (`glance`)

The only section a busy reader may read. It must stand alone.

| Field | What to write | Length |
|---|---|---|
| `glance.learned[3]` | The three most important findings. Each: `headline` (bold, the point), `text` (the numbers that prove it), `link` (the finding it comes from). | headline ≤ 12, text ≤ 30 words |
| `glance.actions[3]` | The three most important actions, each tied to a learned item. Each: `kind` (Test / Fix / Stop / Double down), `headline`, `text`, `link` (the decision or test). | headline ≤ 12, text ≤ 20 words |
| `glance.confidence` | How sure we are, in plain words, and why. Mention locked decision types. | ≤ 50 words |

Rules: each learned item has a number. Each action starts with a verb. Pick the three by impact on
the brand, not by order in the report. The tools add the mini pictograms and the scorecard link.

### 02 What to do next (`decisions`)

**Decision board.** Four boxes, always in this order, always shown:

| Box | Plain meaning (rendered as the first line) | Gate (from `decisions.json`) |
|---|---|---|
| Double down | Something the brand does that the market also rewards, so do more of it. | needs a market pattern |
| Fix | Something most competitors do that the brand does not, so buyers may miss it. | needs a market pattern |
| Test | Something few or no competitors do: an open space worth a controlled test. | needs a market pattern |
| Stop | Something the brand does that is unbacked or risky. Judged now. | brand uses a risk option |

- Copy each decision from `synthesis.json` as **one sentence** that names the parameter in words.
  The tools add the evidence line (option, counts) from `decisions.json`.
- **Locked boxes.** When a box is empty because the sample is too small (`decisions.json` →
  `pilot: true`), the tools show it as locked with progress meters. Write `empty_reasons.<box>` in
  plain words: what it would hold, why it is empty, and how much more data unlocks it ("Collect at
  least 3 more competitor creatives"). Never write "None in this run".
- If Test is empty but test cards exist, the box points to the cards.

**Test cards** (`decisions.tests`, copied from `test_candidates`). Each card must pass these checks
before it is written:

| Field | Rule |
|---|---|
| `hypothesis` | One sentence: "Doing X instead of Y will raise [metric] among [audience], because [reason]." |
| `tension` | Why this is worth testing now, with the finding behind it. ≤ 35 words. |
| `control` | Today's ad, by id, as it runs. |
| `variant` | Starts with "One change, the [thing]:". Exactly **one** thing differs from the control. |
| `metric` | One first-party number, measured **where the ad sends people** when a landing URL exists. For an organic or awareness post with no landing URL, name an owned channel metric and how it will be measured. If neither is available, mark the test blocked on measurement; never substitute public competitor engagement. |
| `guardrail` | One number that must not get worse, with its direction: costs "must not rise", rates "must not fall". |
| `class` | adjacent or experimental. "proven" only when the evidence class is table stake or differentiator. |
| `priority` | high / medium / low. Rendered as "Priority: high" so it is not read as confidence. |
| `note` (optional) | What is deliberately left out of this test and where it goes instead. |

The tools add the "How to read a test card" box above the cards.

### 03 What we compared (`brief`, `competitors`, `why_selected`)

| Block | Field | What to write | Length |
|---|---|---|---|
| Scope | `brief.paragraphs` | Brand, product, market, period, the platforms actually collected, competitors and matched products. | ≤ 90 words |
| Comparability | `brief.comparability` | Only when the sample mixes paid and organic, or formats: say which and how to read it. | ≤ 50 words |
| The brands | `competitors.why`, `baseline_why` | One reason per competitor (rank, price band, product type). | ≤ 25 words each |
| How picked | `competitors.creative_rule` | Exact product → same type → range; paid by days running and versions, organic by engagement. | ≤ 60 words |
| The creatives | `why_selected` | Why each creative was picked. Do not repeat the numbers on the tile. | ≤ 14 words each |
| Not covered | `competitors.gaps` | Only **coverage** gaps: what the report cannot compare and why. Never pipeline housekeeping. | ≤ 30 words each |

### 04 Key findings (`findings`, `annotations`, `swatches`)

**Annotated creative** (first block). Pick the brand's lead creative. Write 3–6 `annotations`:

| Field | Rule |
|---|---|
| `n` | 1, 2, 3 … in reading order (top to bottom). |
| `x`, `y` | Position as a fraction of the frame (0–1), **from the measures** (OCR box, pack box). Pins at least 0.06 apart. |
| `kind` | `problem` (red pin) or `note` (grey pin). |
| `title` | The point, in bold. ≤ 10 words. |
| `text` | The measured fact behind it. ≤ 25 words. |

Add `swatches` for each contrast finding: `label`, `fg`, `bg` (hex from the measures), `ratio`,
`threshold` (3 for large text, 4.5 for body text).

**Finding cards** (`findings.items`, 3–7, most important first, never padded):

| Field | Rule | Length |
|---|---|---|
| `headline` | The point, as a statement. | ≤ 9 words |
| `stat` | The one number that proves it (`value`, `of`, `label`). | |
| `key_line` | The finding in one sentence, with its numbers. | ≤ 30 words |
| `highlight` | The exact words in `key_line` to mark. | ≤ 8 words |
| `detail` | What it means for the brand, or the exception. | ≤ 40 words |
| `creatives` | 1–3 ids that show it. | |

The proof tiles under the cards are automatic. **Proof** means third-party proof only (B16, plus B05
"Proof point"). A spec or ingredient line is support, not proof.

### 05 [Brand] vs the market

The section opens with two jump cards (5.1, 5.2). Both sub-sections are always present.

**5.1 Where [Brand] stands**

| Block | Field | What to write |
|---|---|---|
| Message house | `message_house` (auto from B03, B05, B16) | Nothing to write; label it "observed in this sample". |
| Behind / leads | `brand_vs_market.gaps`, `.strengths` | 2–4 each, strongest first. `title` ≤ 9 words, `meaning` ≤ 30 words. The `stats` option must be the option the title talks about. |
| Positioning map | `positioning_map` | The two parameters that separate brands most; `reason` ≤ 35 words; axis ends in words. |
| Funnel | `funnel_note` | One sentence on what the funnel shows for the brand. ≤ 25 words. |

**5.2 Scorecard: all N parameters** (`scorecard`)

One table for every parameter, grouped by theme: Message · Offer, CTA and funnel · Proof and claims ·
Brand presence · Visual craft · Video. Per row:

| Field | Rule | Length |
|---|---|---|
| `market` | What the competitors do, with counts. | ≤ 25 words |
| `brand` | What the brand does. | ≤ 20 words |
| `status` | `ahead` · `parity` · `different` · `behind` · `not_covered` (see Appendix B). | |
| `meaning` | What it means for the brand, in plain words. | ≤ 25 words |
| `stats` | One entry per count stated. | |

The status grid, counts bar and "In plain words" box are automatic.

### 06 Competitor profiles (`competitor_notes`)

| Field | What to write | Length |
|---|---|---|
| `summary` | How the competitors differ from each other. | ≤ 60 words |
| `brands[].strategy` | Its approach. | ≤ 35 words |
| `brands[].repeats` | 2–4 things it does again and again, each with `n` of `of`. | ≤ 15 words each |
| `brands[].standout` | One creative id and why it stands out (becomes the banner). | ≤ 25 words |
| `brands[].does_not` | 1–3 things it never does. | ≤ 15 words each |

### 07 Content ideas (`ideas`)

Same order as `recommendations.json`. Per idea:

| Field | Rule | Length |
|---|---|---|
| `type` | "Seen in rivals" (pattern), "Fill a gap" (white space), "New stage or format". Never "Proven" in a pilot. | |
| `title` | The idea in words; any number in the title matches the spec ("four frames" = 4 cards). | ≤ 9 words |
| `why` | The finding behind it, with its number. | ≤ 35 words |
| copy lines | Facts get `VERIFY`. Never copy a competitor's format, structure and look together; say how it differs. | |

### Appendix A Creative-by-creative notes (`creatives`, `hooks`, `story`)

- One note per creative: frames, hook, story beats, and every parameter **that applies to its format**
  (44 for a photo, 54 for a video). Not-applicable parameters are not listed as weaknesses.
- `finding` text is plain English for the client. Measurement detail goes in `evidence`, never in
  `finding`.
- Hooks are quoted as written, in their own script, with `translation` when not English.
- Durations to one decimal ("10.6 s"), the same everywhere.

### Appendix B Method and glossary (`method`)

Mostly fixed text from the framework. The agent fills only: `method.picked` (≤ 60 words) and
`method.scored` (≤ 60 words). The tools add: decision rules, status meanings, confidence bands, and
the **plain-language glossary** from `knowledge/glossary.json`.

---

## 4. Confidence and pilot mode

| n competitor creatives | Confidence | Report behaviour |
|---|---|---|
| < 5, or < 2 competitor brands | Low (pilot) | Hero badge "Pilot"; Double down / Fix / Test locked; ideas framed as tests; no "proven". |
| ≥ 5, ≥ 2 competitor brands (but not high) | Medium | All boxes open; "proven" allowed for table stakes. |
| ≥ 15, ≥ 3 brands | High | Prevalence charts allowed (see `VISUAL_GUIDE.md`). |

Apply the high rule first, then medium, otherwise low. The launch track uses its higher
unlock threshold (≥ 9 competitor creatives from ≥ 3 brands) before opening decision boxes;
its confidence badge does not imply the benchmark decision gate.

---

## 5. Explanations

- Every hard term is in `knowledge/glossary.json` (term, plain meaning ≤ 25 words). The tools
  underline its first use in each section and show the meaning on hover or tap, and list all terms in
  Appendix B. If you use a hard term that is not in the glossary, add it.
- Fixed "In plain words" / "How to read" boxes sit above the test cards and the scorecard.
- Each decision box opens with its plain meaning (§3, 02).
- If a sentence needs a term the reader may not know and no tooltip fits, explain it in brackets
  right after: "a superlative claim (a 'best' or 'number one' claim)".

---

## 6. Schema changes this format needs

The tracked schemas implement the contract as `tracked_report.schema.json`,
`tracked_synthesis.schema.json`, `tracked_recommendations.schema.json`,
`tracked_decisions.schema.json` and `roster.schema.json`. They carry the
track `mode`, `hero{title, subtitle, badge}`, `glance`, `actions` (decision
boxes and test cards), `brief{paragraphs, comparability, method_note}`,
`annotations[]`, `swatches[]`, `scorecard[]` (A/B, including
`not_covered`/`different`) or `market_standards[]` (C), `pack_check`,
`brand_material`, `plan_card`, `positioning_map`, `competitor_notes`,
`ideas` (4–6, with launch weeks), gallery, hooks/story and
`appendix{method, coverage}`. The glossary is `knowledge/glossary.json`.

---

## 7. Before you hand over: checklist

Run `python tools/review_tracked.py <run>`, then check by eye at 1280 and
390 px in all three palettes:

- [ ] Every count matches `stats.json`; no count appears with two values.
- [ ] Each 05 gap or strength uses the option its title names.
- [ ] No Behind on a video parameter when the brand has no video.
- [ ] Every test card changes one thing; guardrails have the right direction; metric is on the landing page.
- [ ] No "proven" in a pilot; no "None in this run"; locked boxes say how to unlock.
- [ ] All facts in draft copy carry `VERIFY`.
- [ ] Platforms in the hero match what was collected.
- [ ] No internal words (paths, field names, tool names, "aborted", "null").
- [ ] Writing passes `WRITING_STYLE.md` §9 (sentence length, banned words, readability).
- [ ] Screenshots in all three palettes at 1280 and 390 px look right.
