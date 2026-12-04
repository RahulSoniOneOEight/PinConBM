# Writing style for benchmark reports

**Reader:** a brand or marketing manager in India. Busy, reads on a laptop or phone, often in a
second language, and not a researcher. They want to know what to do and why, fast.

**Goal:** they understand every sentence on the first read.

---

## 1. Sentences

- **One idea per sentence.** If a sentence has "and", "which" or "while" joining two ideas, split it.
- **Aim for 12–18 words. Never more than 25.** Tables and cards: 10–15.
- **Paragraphs of 1–3 sentences.** Start with the point; detail follows.
- **Active voice, present tense, a clear subject.** The brand or the ad does something.

| Instead of | Write |
|---|---|
| A discount-led approach is observed in the brand's creative. | Blue Tokai leads with a discount. |
| The superlative claim, which is not substantiated by any third-party proof, appears alongside a T&C that is printed at a contrast level below the recommended minimum. | The "BESTSELLER" badge has no source. The offer's small print is too faint to read on a phone. |
| It is recommended that consideration be given to testing… | Test… |

## 2. Words

Use the everyday word. Keep the precise word only when the plain one would change the meaning.

| Avoid | Use |
|---|---|
| utilise, leverage | use |
| demonstrate, exhibit | show |
| approximately | about |
| prior to / subsequent to | before / after |
| in order to | to |
| a majority of, the bulk of | the count: "8 of 15", or "most (8 of 15)" |
| substantiate | back up, prove |
| optimal | best |
| facilitate | help |
| commence | start |
| salient, prominent | clear, large |
| aforementioned | this, that |
| consumer-facing communication | ad |
| visual real estate | space |

**Never use:** powerful, seamless, game-changer, unlock (except "Locked" boxes), robust, synergy,
cutting-edge, best-in-class, holistic, delve, landscape, journey (except "funnel"), "In conclusion",
"It is worth noting", "Interestingly", exclamation marks, rhetorical questions.

**Spelling:** Indian/British English: colour, organise, centre, programme, favourite.

## 3. Hard words: explain or replace

Marketing and design terms are fine **if the reader is told what they mean**. Three ways, in order
of preference:

1. **Replace it** when a plain word works: "packshot" → "photo of the pack" in running text.
2. **Use the glossary tooltip.** The term must be in `knowledge/glossary.json`; the report underlines
   its first use in each section and explains it on hover or tap.
3. **Explain it in brackets** on first use: "a call to action (CTA), the step the ad asks you to take".

Never use an abbreviation without one of these. Never use tool or framework words in client text:
parameter codes stay in grey labels ("B18"), never in the sentence ("B18 is Superlative" ✗ →
"the ad claims to be a bestseller" ✓).

**Starter glossary terms:** table stake, white space, differentiator, parity, superlative, third-party
proof, contrast (and 3:1, 4.5:1), CTA, T&C, control, variant, metric, guardrail, HEART, adjacent,
experimental, sound-off, 9:16 / 4:5 / 1:1, UGC, packshot, supers, message house, product-aware,
funnel (Awareness, Consideration, Action), collection page, D2C, organic, pilot, hero / hub / hygiene.

## 4. Numbers

- **Counts, not vague words.** "2 of 2 competitors", never "most" or "the market". Use a percentage
  only when the base is 10 or more, and then give the base: "60% (9 of 15)".
- **Digits for all numbers** in reports, including 1–9 in counts ("2 of 3"). Words for numbers in
  titles of ideas when they are part of a name ("Seven roasts") – then the spec must match.
- **Ratios:** "2.1:1". Say what they mean on first use: "2.1:1 contrast, too faint to read".
- **Time:** "10.6 s" (one decimal), "running 59 days", "29 Nov 2026".
- **Money:** "₹650". Ranges with an en dash: "₹650–940".
- **Large numbers:** "15.4 million views" in text; tables may use Indian grouping (1,54,00,000).
- **Same number, same form,** everywhere in the report.

## 5. Names and references

- Brand **full name once** (hero and section 03), **short name after**: "Blue Tokai", "Third Wave",
  "Araku".
- Creatives by id in brackets after the description: "the Dhak Blend ad (C0-1)".
- Quotes from ads exactly as printed, in straight quotes: "FOR 10% OFF*". Keep the original script;
  add a translation in brackets when not English.

## 6. Match words to confidence

| Confidence | Say | Never say |
|---|---|---|
| Low (pilot) | "in this sample", "both competitor creatives", "suggests", "worth testing" | "the market does", "proves", "always", "buyers prefer" |
| Medium | "most competitors (8 of 12)", "a clear pattern", "likely" | "proves", "always" |
| High | "the category standard (14 of 16)", "consistently" | "always", "never" (unless 0 of n) |

State the caveat once, where the report says how sure it is. Do not repeat "thin sample" in every
line, and do not hedge every sentence.

## 7. Headlines and labels

- **Headlines say the point** as a short statement: "Rivals sell the coffee; Blue Tokai sells 10%
  off." Not a topic: "Value proposition analysis".
- **Sentence case.** No ALL CAPS labels in text, no title case.
- **Actions start with a verb:** "Test a coffee-first headline", "Stop the unsourced badge".
- **No puns, no questions, no colons with teasers.**

## 8. Tone

Calm, direct and fair. Describe competitors without praise or mockery. Say what the brand does well
as plainly as what it does badly. Advice, not orders: "Test…", "Consider…" only when it truly is
optional. Never blame the reader's team.

## 9. Self-check before handing over

`review_tracked.py` and the manual checks in `report-review` run these on
every client-facing field; fix every FAIL.

| Check | Rule |
|---|---|
| Sentence length | FAIL over 25 words; WARN if a field's average is over 18. |
| Readability | Flesch reading ease ≥ 50 on long fields (≥ 40 words). |
| Banned words | FAIL on any word in §2 "Never use". |
| Plain-word swaps | WARN on any word in the §2 "Avoid" column. |
| Unexplained terms | WARN on an abbreviation or glossary-like term not in `knowledge/glossary.json`. |
| Passive voice | WARN on "is/are/was/were + past participle" more than once per field. |
| Vague quantities | FAIL on "most", "many", "majority", "the market" without a count nearby. |
| Internal words | FAIL on paths, field names, tool names, "null", "aborted", "option guide", "measure". |

## 10. Before and after (from the Blue Tokai report)

| Before | After |
|---|---|
| "One reel scored on its own; neither competitor makes a superlative claim (1 of 1 versus 1 each of 2)." | "Neither competitor claims to be a bestseller (0 of 2). Blue Tokai does, with no source." |
| "The pack-size reading is `pack.size_pct` 10.8 with the 30–59% band governing C0-1." | "The pouch fills about half the frame's height, so it is the largest thing in the ad." |
| "An aborted collection left eight unused PNGs in media/C1-1; they were deleted." | *(remove: internal, not a coverage gap)* |
| "Stop leaving brand colour out of the frame." | "Stop running the white logo on the terracotta wall: it is the hardest thing to read in the ad." |
| "Cost per first order and coupon redemption share must not fall." | "Cost per first order must not rise." |
| "Video-only: Brand is behind." | "Not covered: Blue Tokai has no video in the sample." |
| "Proven pattern" (on a 2-creative sample) | "Seen in rivals" |
| "The variant leads with quality and moves the code to the end card." (two changes) | "One change, the lead line: the blend and its tasting notes become the tallest line." |
