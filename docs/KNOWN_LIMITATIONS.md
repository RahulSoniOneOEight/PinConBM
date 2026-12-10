# Known limitations

What PinCon Benchmark does not do yet, or does only partly. Each item is a known decision or gap, not an unnoticed bug.

## Data sources
- **Facebook pages are not collected.** The saved Facebook login is used only to get past a Meta Ad Library login wall. Meta Ad Library still opens without a login, so paid Meta ads are collected; organic Facebook page posts are not.
- **No reach, spend or sales data.** "Popular" means longest-running ads and most ad versions (paid) and most views or likes (organic). These are public signals, not performance.
- **Fresh campaigns rank weakly.** When a brand's ads all started a few days ago, days running cannot separate them; the agent ranks by number of versions and logs a `GAP:` line.
- **Old paid ads can be used.** If a brand has no paid ad for the product inside the time window, the agent may use its latest one from before the window and flags it in Coverage.
- **YouTube without an API key** uses yt-dlp. It is slower and hides likes and comments on some videos.
- **Instagram Business Discovery API** needs `instagram_basic` + `pages_read_engagement` and a professional account linked to a Facebook Page; otherwise the logged-in browser is used instead.
- **API keys are optional and limited.** A YouTube key replaces yt-dlp (no login). The Meta Ad Library API needs app access and ads permissions and does not return ordinary India commercial ads, so the website remains the source.

## Measuring creatives (`tools/measure.py`, `tools/transcript.py`)
- **OCR can still misread shapes as text.** Junk lines of 1–2 characters covering over 15% of the frame, tall low-confidence lines and Chinese-script glyphs from the Latin reader are dropped. Small 1–2 character misreads can remain. Analysts check text against the frames and set misreads aside.
- **Large display numbers can be missed by OCR** (e.g. a big "42"). They are then judged by eye.
- **Pack matching finds one model.** It matches the pack photo of the product in `competitors.json`. Other models of the same range are not found, and their size is judged by eye.
- **A partial pack match has no size.** When only a small part of the pack (often the logo) matches, `pack.partial` is true, the size is left empty and the match does not count as proof of the exact product.
- **The face detector misses CGI or stylised people.** The analysts then judge talent and faces by eye.
- **Hindi and Hinglish transcripts can be garbled**, mainly over loud music. Spoken findings on those videos are checked against the frames and marked when unsure.

## Analysis
- **Accuracy against a human coder is not measured yet.** `evaluation/compare.py` scores the agent on the 8 held-out reference creatives (Creatives 3–10). That run has not been done.
- **Agreement is between the agent's own readers.** The 86% average in the test run (25–26 Nov 2026) is analyst vs independent checker, not agent vs human.
- **Some options are judgment calls.** `knowledge/option_guide.md` defines every option, and the test run's three open coding questions are now settled there:
  - `" + "` only on the listed multi-dimension and list parameters
  - a brand's own test-lab footnote is a disclaimer, not a proof point
  - a slogan with no way to buy is a soft CTA

  Runs made before this change may break the stricter one-option rule when re-validated.

## HTML reports
- **Logos come from the brands' websites.** `tools/fetch_logo.py` takes the site's largest icon; some sites only offer a small favicon or an SVG, and then the report shows the brand's initials unless a profile picture URL is given.
- **Thumbnails and key frames are chosen from saved frames.** If the frames were deleted or never saved, the report shows the creative without a picture and links to the original.
- **Charts are drawn by the report kit,** not by Mermaid, so the files stay small and open offline.

## Decisions and frameworks
- **Framework names are gates, not measurements.** Positioning, JTBD, CEP, message house and 70/20/10 are used to decide (double down / fix / test / stop) and to label test cards. None of them is a 55th parameter, and none is presented as evidence in the report.
- **The message house is observed, not approved.** It is derived from B03, B05 and B16 in this run's creatives and says what the sample shows, not what the brand has signed off.
- **Decisions are gated only when the brief has the inputs.** With no `positioning`, `jobs` or `entry_points`, a decision is still written but marked provisional; the agent never invents these to make a gate pass.
- **No effectiveness prediction.** The tool does not pretest ads (System1) or diagnose persuasion (Kantar Link). Test cards are the next step; only a real experiment can settle them.
- **No brand-building or budget claims.** The sample is selected for longevity and public engagement and leans to activation; 60:40 and 95:5 are used as caveats, never as a computed split.
- **Spend-based measures are out of scope.** ESOV, Share of Search and MMM/geo-holdout incrementality need spend, search or geo data the run does not collect.
- **Runs made before 29 Nov 2026 do not carry the new fields** (`message_house`, test-card `class`/`tension`/`heart`, idea `role`/`stage`/`format`). Re-run steps 5–7 to add them; validation flags them, which is intended.

## Engineering
- **Small contract test suite only.** `tests/test_contracts.py`, `tests/test_decisions.py` and `tests/test_frameworks.py` cover option parsing, validation rules, the brief schema, the accuracy harness, report-stat checks, decision classification, the brief strategy fields, evidence classes, gate checks, test-card rules and portfolio coverage (29 tests). It is not an end-to-end run test; the tools were also tested by hand on copies of real runs and generated cases.
- **Cost.** A full run (about 15-20 creatives at the 3-per-company default, with 2 analysts, 1 checker and a resolver per creative) makes many model calls. Cost depends on the models set in `opencode.jsonc` and `.opencode/agents/*.md`; the default uses DeepSeek V4.1 Flash with an OpenAI checker. Check current prices in OpenCode's `/models`. Progress is saved in the run folder, so a stopped run continues where it left off.
- **Run outputs are not in the repository.** `runs/` holds other brands' ads and is git-ignored. Reports are for internal use.
