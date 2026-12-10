# PinCon Benchmark · Agent 1 — Content Benchmark Research Agent

> **Three-track report path available.** New scoped briefs choose
> benchmark, partial or launch and use `render_tracked.py` with the
> `tracked_*` schemas to produce `report_summary.html`,
> `report_detailed.html` and the three-tab `activity_calendar.xlsx`
> (Summary / Past Activity Calendar / 90-Day Plan). The legacy
> ten-section renderer remains for pre-migration briefs without `mode`.
> See [`docs/report/MIGRATION.md`](docs/report/MIGRATION.md) and
> [`docs/report/REPORT_SPEC.md`](docs/report/REPORT_SPEC.md).

Give it a brand and a product. It finds the competitors, collects their strongest recent ads and organic posts (plus the brand's own as a baseline), analyses every creative on 54 creative benchmark parameters (story beat × layer × assets), compares the brand with the market, and writes a combined HTML report for the brand's marketing team (executive summary first, then the detailed sections and every creative's notes), plus a short summary, with content recommendations. It reviews both before calling the run done.

The agent is a folder, not an app: Markdown instructions, a skill registry, knowledge files and small read-only Python tools. **OpenCode is the supported host**; Claude Code, Gemini CLI and the ChatGPT / Gemini apps remain optional. The AI you run it in does the thinking; no separate model key is needed in the project, though OpenCode/provider usage may be billed.

An overview of the design for readers is in [`docs/PinCon_Benchmark_Agent1.html`](docs/PinCon_Benchmark_Agent1.html) (open in a browser), with the run flow in [`docs/PinCon_Benchmark_Run_Flow.html`](docs/PinCon_Benchmark_Run_Flow.html). The frameworks the agent uses, and the ones it refuses, are in [`docs/FRAMEWORKS.md`](docs/FRAMEWORKS.md). What it does not do yet is listed in [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md). The reviewed-creative registry is documented in [`docs/creative-registry.md`](docs/creative-registry.md).

## How a run works

| # | Step (skill) | Output | Done by |
|---|---|---|---|
| 1 | brief-intake | `brief.json` | main agent |
| 2 | competitor-discovery | `competitors.json` (you approve the list) | main agent |
| 3 | creative-collection | `creatives.json`, `roster.json`, `media/` with frames, transcripts and measures | collectors, one per brand, in parallel |
| 4 | creative-analysis | `analysis/<id>.json`, `checks/<id>.json` (scored kinds only) | 2 analysts (Business, Style) + 1 independent checker per creative |
| 5 | benchmark-synthesis | `stats.json`, `decisions.json`, `synthesis.json` | main agent |
| 6 | content-recommendation | `recommendations.json` (ideas, CTA, planning fields) | main agent |
| 7 | report-document | `report_content.json`, `report_summary.html`, `report_detailed.html`, `activity_calendar.xlsx` (3-tab) | main agent |
| 8 | report-review | `review.json` | main agent |

Unattended worker runs can set `PINCON_AUTO_REVIEW=1` and
`PINCON_AUTO_PAID=1`. The poll loop then starts discovery and collection once
their gates pass; after discovery it reviews the competitor list with
`tools/auto_review.py`. A clean 3–5 competitor list is approved automatically,
while a weak list stays at `Awaiting competitor approval` with the reasons
recorded. The paid-run checkbox, scope/budget gates and $2 cap still apply.

Everything a run writes goes to `runs/<brand>-<date>/`, so a stopped run resumes where it left off. Once the review passes, the downloaded videos are deleted to save space (about 1 GB per run); frames, measures, transcripts and the report stay, about 100 MB per run. The reports are two self-contained HTML files in the run folder (fonts, icons and creative thumbnails built in, so each opens offline as one file):

- `report_summary.html` (tracked summary): the seven sections 01–07, with the track badge, confidence, decisions/launch plan, findings, scorecard or market standards, competitor profiles, content ideas and gallery.
- `report_detailed.html` (tracked detailed): **the combined report** — the same sections, plus Appendix A creative notes and Appendix B method and glossary.
- `activity_calendar.xlsx`: the tracked workbook with exactly three tabs — **Summary**, **Past Activity Calendar** (weekly + monthly + creative focus) and **90-Day Plan** (phases, cadence, 13-week sprint, modules, scorecard and triggers). Legacy runs keep the older Guide / Calendar / Activity log workbook.

Pre-migration briefs without `mode` still produce the legacy `report.html`, `report_detailed.html`, `report.md` and `creative_notes.md`.

Accuracy features: creatives are picked for the exact product first; on-screen text, safe zones, faces, colours, product sightings, cuts and sound are measured by code rather than guessed; every finding cites its evidence; a checker re-reads each creative without seeing the analysis and every disagreement is resolved; all counts in the report come from code; `evaluation/compare.py` scores the agent against manual analyses.

## Folder structure

```
AGENTS.md              the agent: role, setup and capability checks, 8-step run, team, rules (read by every AI)
CLAUDE.md, GEMINI.md   pointers to AGENTS.md for Claude Code and Gemini CLI
opencode.jsonc         OpenCode: four isolated Playwright browsers (browser1-browser4)
requirements.txt       Python packages for the tools
.env.example           API keys template (copied to .env by the setup check; never commit .env)
auth.json              your saved Instagram / Facebook logins (made once, never committed)
agents/                worker briefs: collector.md, analyst.md, checker.md
.opencode/agents/      the three workers registered as OpenCode sub-agents
setup/claude-code/     the same sub-agents, browsers and tool permissions for Claude Code (copied by the setup check)
skills/                8 skills (SKILL.md + skill.json each) and registry.json
knowledge/             54 parameters, story beats, layers, assets, option guide (codebook), 2 worked examples
schemas/               JSON schema for every file a run writes
templates/report.md    markdown report layout
report_kit/            HTML report kit: styles, scripts, fonts, icons and page layouts (reusable for other reports)
tools/                 Python tools (see "Tools"); models are downloaded into tools/models/ on first use
evaluation/            10 manually analysed reference creatives, test briefs, compare.py
runs/                  run outputs, one folder per run (not committed)
docs/                  overview page, run-flow diagram and model policy for readers
```

## Before your first run

Run the setup check in this folder. It lists what is ready and what is missing, says what each gap costs the run, and fixes what it can by itself:

```
python tools/setup_check.py --fix
```

The agent runs the same check at the start of every run and does not start collecting until it prints `READY`.

| Item | Needed? | If missing | How to set it up |
|---|---|---|---|
| Python 3.10+ | Required | Tools do not run | python.org |
| Python packages | Required | No frames, measures or YouTube lists | Fixed by `--fix` (`pip install -r requirements.txt`) |
| ffmpeg + ffprobe | Required | No frames, cut times or sound facts | Windows: `winget install ffmpeg`, then open a new terminal |
| Node.js 18+ and Google Chrome | Required | Browsers cannot start | nodejs.org, google.com/chrome |
| Instagram login | Required | Instagram posts and Reels are lost | See "Saved logins" below |
| Facebook login | Strongly recommended | Meta Ad Library when it asks for a login (organic Facebook pages are not collected in this version) | See "Saved logins" below |
| Claude Code files (optional) | Only if you use Claude Code | Claude Code gets no workers or browsers, or stops at every tool for approval; OpenCode does not need these | Fixed by `--fix` (copies `setup/claude-code` to `.claude/agents`, `.claude/settings.json` and `.mcp.json`) |
| faster-whisper | Recommended | Spoken words of Instagram, Facebook and ad videos are not transcribed | Fixed by `--fix` (large download) |
| Speech model (Whisper small, about 0.5 GB) | Recommended | Downloaded in the middle of the run instead | Fixed by `--fix` |
| yt-dlp up to date | Recommended | Video downloads fail when sites change | Fixed by `--fix` (updates a yt-dlp older than 45 days) |
| Face, sound and Hindi OCR models | Recommended | Faces, music vs speech and Hindi text are judged by eye | Fixed by `--fix` (downloaded into `tools/models/`) |
| Free disk space (3 GB+) | Required | Videos and frames may not save | Free some space |
| Internet: YouTube, Instagram, Ad Library, Google Ads | Required | Those sources are lost | Check the connection, VPN or firewall |
| `YOUTUBE_API_KEY` | Optional | YouTube lists come from yt-dlp (works, slower) | Google Cloud Console → enable "YouTube Data API v3" → API key → put it in `.env` |
| `IG_USER_ID`, `IG_ACCESS_TOKEN` | Optional | Organic posts are read through the logged-in browser | Instagram Business Discovery: a professional Instagram account linked to a Facebook Page and a Meta app token, in `.env` |
| `GEMINI_API_KEY` | Optional | Gemini models still use OpenCode's Google provider for agent runs; the key is available for direct Gemini API calls/experiments | Google AI Studio → API key → `.env` (separate from Google AI Plus) |

**API keys are optional and do not automatically replace a login.** `YOUTUBE_API_KEY` is the preferred YouTube route (no login). `IG_USER_ID` + `IG_ACCESS_TOKEN` replace the Instagram browser only when Business Discovery works (it needs `instagram_basic` + `pages_read_engagement`, and a professional account linked to a Facebook Page); otherwise the browser login is used. The Meta Ad Library API needs app access and ads permissions and does not return ordinary India commercial ads, so the Ad Library website plus the Facebook login remains the source. `GEMINI_API_KEY` is a Google AI Studio key; **Google AI Plus and ChatGPT subscriptions are app-only and do not provide API access**.

### Saved logins (`auth.json`)

Instagram and often the Meta Ad Library show a login wall to a fresh browser. Save a login once, using a spare account, not your personal one (automated browsing can get an account flagged). The Facebook login is used only for the Ad Library login wall; organic Facebook page posts are not collected in this version:

```
npx -y playwright@latest codegen --channel chrome --save-storage=auth.json https://www.instagram.com
```

(Windows PowerShell: use `npx.cmd` instead of `npx`.) In the window that opens, log in to Instagram, then open facebook.com in the same window and log in there too, then close the window. Run `python tools/setup_check.py --fix` again: it points all four browsers at `auth.json`, then restart the AI tool. Logins expire after some weeks; the check and the agent tell you when to save them again.

During a run keep the computer awake and plugged in. If a run stops (sleep, usage limit, network), say "Resume runs/<run folder>": it continues from the last finished step.

`.env` and `auth.json` hold your keys and logins: never share them or commit them (both are in `.gitignore`). The agent never types a password; it only uses the saved logins.

The Meta Ad Library is read on its website: the official API does not return commercial ads shown only in India.

## VPS request queue (PinakaContent)

The public Baserow form feeds a private queue worker; a submission is intake,
not approval. The worker writes a resumable run folder and waits for scope,
budget and competitor approvals before any paid stage. See
[`docs/VPS_DEPLOYMENT.md`](docs/VPS_DEPLOYMENT.md), [`docs/QC_GPT.md`](docs/QC_GPT.md),
`deploy/` and `tools/vps_worker.py`. Paid execution is enabled by default with a
**$2 worker cap** and a single `Approved for paid run` checkbox; rendered
reports go to the public GitHub Pages report repo with links in Notion
(`tools/pages_store.py` and `tools/pages_notion_store.py`).

## Run it

Ask: **"Run the content benchmark for <brand>, <product>."** Optional: competitors, market, platforms, time window, creatives per competitor, brand creatives.

| AI | How |
|---|---|
| **OpenCode (supported host)** | Run `opencode` in this folder. It reads `AGENTS.md`, the skills, the sub-agents in `.opencode/agents/` and the browsers in `opencode.jsonc`. |
| Claude Code / Claude desktop (optional, legacy) | Open this folder (the setup check copies the team and browser files once). |
| Gemini CLI (optional) | Run `gemini` in this folder. |
| ChatGPT / Gemini app | Upload `AGENTS.md`, `agents/`, `skills/` and `knowledge/` to a Project, Custom GPT or Gem with the instruction "Follow AGENTS.md". Without Python the agent does the tools' work by hand and says what it could not measure. |

Step 5 also writes `decisions.json`: cohort-aware classifications (table stakes, differentiator, white space, insufficient), claim–proof pairs, brand cues, video sequences and a derived message house. `synthesis.json` turns those into a short double-down/fix/test/stop summary and 2–3 test cards; the markdown and HTML reports lead with those decisions.

The decisions are gated, not just described: a double-down needs a pattern the brand already does with visible proof, a fix needs a table stake the brand misses, a test needs white space or a differentiator with a named job, and every test card must carry a first-party metric, a HEART dimension and a guardrail. With three cards, at least one must be adjacent or experimental. If the brief has no positioning, jobs or entry points, the decisions are marked provisional rather than invented.

The agent first runs the setup check, then checks what the AI can do (web, images, files, Python, sub-agents, browsers) and adapts. It stops once for your approval of the competitor list and finishes only after review has passed.

## Models (OpenCode)

OpenCode is the supported host. The default set is:

| Role | Model | Why |
|---|---|---|
| Main agent | `deepseek/deepseek-flash` | vision, tools, report writing |
| Collector | `deepseek/deepseek-flash#low` | reads pages and frames |
| Analyst | `deepseek/deepseek-flash#high` | reads frames and measures |
| Checker | `openai/gpt-6.1-terra#high` | independent second reading from another model family |

**Binding policy:** [`docs/MODEL_POLICY.md`](docs/MODEL_POLICY.md). The short version:

- **Full run:** DeepSeek V4.1 Flash for main/collector/analyst; GPT-6.1 Terra for the independent checker. Model usage runs through OpenCode and may be billed by the provider.
- **Free spot checks:** Gemini 4 Hydrogen or Gemini 3.8 Flash on the Google AI Studio free tier. The free tier is rate-limited and its prompts/outputs may be used to improve Google products; do not use it for confidential data or a full run.
- **Local:** Qwen3-VL 4B via Ollama, never above 8B, offline spot checks only.
- **Escalation:** GPT-6.2 Sol/Astra or Gemini 4 Carbon/Argon for one hard creative, never a whole run.
- **Never for vision:** `deepseek/deepseek-v4-pro` is text-only.
- **Subscriptions:** Google AI Plus and ChatGPT plans are app-only; they provide no API quota for OpenCode.

Change the main model in `opencode.jsonc` and worker models in `.opencode/agents/*.md`, or use `/models` for a session. The analyst and checker must accept images, and the checker must stay in a different model family from the analyst.

### Local spot checks (optional)

For **offline spot checks**, use **Qwen3-VL 4B** through Ollama. It is 3.3 GB, vision-capable, 256K context, and small enough for a 16 GB CPU-only machine. It is **not the run default** and should not be used for a full 20–25 creative run on this hardware.

```powershell
winget install Ollama.Ollama
ollama pull qwen3-vl:4b
ollama run qwen3-vl:4b
```

OpenCode discovers Ollama at `127.0.0.1:11434` as `ollama/qwen3-vl:4b`. Use `/models` for a session, or `opencode run --model ollama/qwen3-vl:4b ...` — do not change the project defaults in `opencode.jsonc` or `.opencode/agents/` for a temporary spot check. 8B is the local ceiling; 4B is the spot-check default.

Guardrails:

- The first install and `ollama pull` need internet; after the model is cached, it runs offline.
- Qwen3-VL requires **Ollama 0.12.7 or newer**; check `ollama --version` before pulling.
- A spot check means **one creative or a few frames**, not a full run. Keep local results outside `runs/` and treat them as unofficial.
- On this CPU, keep the context small and send one frame at a time; the advertised 256K context is not practical locally.
- Exact numbers (OCR, faces, colours, safe zones, pack size) still come from `tools/measure.py`, not the local model.

## Team: main agent and workers

The main agent runs steps 1, 2 and 5–8 and hands the slow steps to workers, up to 4 at a time:

- **Collectors** (step 3): one per brand, each with its own browser, writing `parts/C<n>.json`, `parts/roster-C<n>.json` and its own media; `tools/merge_parts.py` and `tools/merge_roster.py` join the parts. In OpenCode, use `collector1`–`collector4`; each agent is locked to its matching browser.
- **Analysts** (step 4): one for the 29 Business and one for the 25 Style parameters per creative, evidence first, measured facts first.
- **Checker** (step 4): an independent second reading per creative; `tools/check_compare.py` lists disagreements and an analyst resolves each one.

Each worker writes only its own files and checks them with `tools/validate.py`. Without sub-agents (for example in a plain chat app) the main agent does the same jobs one after another; with a single browser, collectors take turns.
The four-worker limit applies to all workers; it is not just a browser limit. Use OpenCode's child-completion notifications rather than timed shell sleeps. Default checker coverage remains complete: with seed 42, retrospective `check_sampling.py` on the Blue Tokai pilot misses 14 of 31 known disagreements at the proposed 20% audit setting; treat that number as a dated experiment, not a production sampling rule.

## Tools

```
python tools/setup_check.py [--fix]               what this machine is missing before a run; fixes what it can
python tools/preflight.py runs/<run>                approved packs, models/variants and pricing before collection
python tools/preflight.py runs/<run> --stage analysis  verify again before paid analysis
python tools/pipeline.py runs/<run> <collection|analysis|canary|derive|render|status|verify>  safe deterministic handoffs
python tools/run_state.py runs/<run> <record|verify|show> [stage]  SHA-256 stage manifest
python tools/creative_registry.py add-run|search|show|check|mark-verified|retire|use|export|import|merge|vocab-*|pattern-*  reviewed creative leads
python tools/resolver_packet.py runs/<run> <id>     compact unresolved evidence for resolver only
python tools/check_sampling.py runs/<run>           retrospective experiment, never a production checker
python tools/registry.py list | search <text> | show <name> | check | build    skill registry
python tools/validate.py runs/<run> [<file>]       steps done, errors, where to resume; or one worker's file
python tools/frames.py <link or video> runs/<run>/media/<id>     download, frames, cut times
python tools/transcript.py <video or YouTube link> <out.json>     words, sound facts, speech/music tags
python tools/measure.py runs/<run>/media/<id> --pack <pack photo> --hindi   text, safe zones, faces, colours, pack
python tools/youtube.py videos --channel <channel> --days 90       recent videos and Shorts with views
python tools/merge_parts.py runs/<run> [--analysis <id>]           join workers' parts
python tools/merge_roster.py runs/<run>            join per-brand activity roster parts
python tools/check_compare.py runs/<run> <id>      analysis vs checker
python tools/stats.py runs/<run>                   legacy option counts, cohort and coverage
python tools/decide.py runs/<run>                  legacy table stakes / differentiator / white-space candidates
python tools/tracked_stats.py runs/<run>           mode-aware counts for a tracked run
python tools/tracked_decide.py runs/<run>          mode-aware decision candidates
python tools/render_tracked.py runs/<run>          build report_summary.html, report_detailed.html and the calendar
python tools/review_tracked.py runs/<run>          track-aware review; --write saves review.json
python tools/render_report.py runs/<run>           rebuild legacy report.md and creative_notes.md
python tools/fetch_logo.py runs/<run> C<n> <website or image URL>   save a brand logo for the HTML reports
python tools/render_html.py runs/<run>             build legacy report.html and report_detailed.html
python tools/review.py runs/<run> --links          legacy cross-file checks and link check
python tools/clean_media.py runs/<run>             after review passes: delete downloaded videos, keep frames and evidence
```

`pipeline.py status` runs the shared stage gates, then exits 0 only when all eight stages and
`review.py` pass; exit 2 means incomplete. It checks that checker answers have not silently changed,
the manual review has no open checks, the report is the current render of `report_content.json`,
and derived/report files are newer than their inputs. A v2 brief uses `run_state.json` SHA-256
hashes instead of trusting timestamps; changing timestamps alone is not a repair. Run
`pipeline.py canary` after one image and one video are resolved, and `pipeline.py verify` before
the final review to write `review_auto.json`.
For an unattended OpenCode invocation, the calling host must still enforce its own worker deadline and
wait for active child-job notifications before shutting down. The script does not cancel or retrieve
accepted background jobs and cannot override an external shell timeout.

## Accuracy check

```
python evaluation/compare.py <folder of "Creative N.json"> --report accuracy.md
```

Scores the agent's analyses of the reference creatives in `evaluation/reference_creatives.json` against the manual analyses: exact and partial option match, kappa (agreement above guessing) and layer overlap, with the weakest parameters and every disagreement. Creatives 1–2 are the worked examples, so test on Creatives 3–10, fix what it shows in `knowledge/option_guide.md`, and test again.

## Knowledge source

`knowledge/` and `evaluation/reference_creatives.json` are exported read-only from the Creative Benchmark Parameters workbook. When the workbook changes, export again instead of editing the JSON:

```
python tools/export_knowledge.py "<path to Creative_Benchmark_Parameters.xlsx>" knowledge
python tools/export_reference.py "<path to Creative_Benchmark_Parameters.xlsx>" evaluation/reference_creatives.json
python tools/registry.py build
```

## Data and sharing

- The agent is read-only on the web: it never signs in, posts, likes, follows or buys.

## License

Copyright 2026 Pinaka Intelligence. All rights reserved. See [`LICENSE`](LICENSE).
