# Model policy

**Status:** binding · **Version:** 1.0 · **Date:** 2026-11-29

This is the single source of truth for model choice in this project. The live configuration in `opencode.jsonc` and `.opencode/agents/*.md` must match it. If they differ, the configuration is wrong.

## 1. Default run

| Role | Model | Why |
|---|---|---|
| Main agent | `deepseek/deepseek-flash` | Vision, tools, 1M context, low cost |
| Collector | `deepseek/deepseek-flash#medium` | Reads pages and frames at lower effort |
| Analyst (B/S) | `deepseek/deepseek-flash#high` | Tested on text, positions, colours and shapes |
| Checker | `openai/gpt-6.1-terra#high` | Independent model family; tested; quality gate |
| Resolver | `deepseek/deepseek-flash#high` (the analyst agent handles `resolve`) | Same as the analyst; escalate only hard disagreements |

This is the **cost/quality default**. Do not use Gemini, a local model, or an OpenAI flagship for a full run without an explicit policy change.

## 2. Vision rules

- **DeepSeek V4 Pro is text-only.** Never use `deepseek/deepseek-v4-pro` for an analyst, checker or any image task.
- The analyst and checker **must accept images**. If a model cannot see images, stop before step 4 and switch to a vision model.
- The checker must come from a **different model family** from the analyst. The default is DeepSeek analysts + OpenAI checker, so mistakes do not correlate.
- The OpenCode agent files enforce this: analysts and checkers have no web tools, and the checker's read permission denies `runs/**/analysis/**`.
- Exact numbers — OCR text, positions, faces, colours, safe zones, pack size — come from `tools/measure.py`. The VLM interprets; it does not replace measurement.
- Do not change a worker's model mid-run without telling the user.

## 3. Local models

- Use **Qwen3-VL 4B** through Ollama: 3.3 GB, 256K context, vision, tools.
- **Offline spot checks only:** one creative or a few frames. Never use a local model for a full run.
- **Never use a local model above 8B.** 4B is the spot-check default; 8B is the absolute ceiling.
- Do not change the project defaults for a spot check. Use `/models` or `opencode run --model ollama/qwen3-vl:4b ...` in a separate session.
- Keep local results outside `runs/` and treat them as **unofficial**. Do not cite them as report evidence.
- Qwen3-VL requires **Ollama 0.12.7+**. The first install/pull needs internet; after caching, it runs offline.
- This machine is CPU-only (Intel UHD 630, 16 GB). Expect tens of seconds to a few minutes per image; keep the context small and send one frame at a time.

## 4. Free tier and subscriptions

### Google AI Studio free tier

Free-tier vision models:

- `gemini-4-hydrogen` — best free Gemini option; tested accurately on images
- `gemini-3.8-flash` — free; tested accurately on images
- `gemini-3.6-flash` — free; older
- `gemini-3.5-flash-lite` — free; cheapest paid Gemini if upgraded

Paid-only Gemini models:

- `gemini-4-carbon`, `gemini-4-argon`, `gemini-4-neon`
- `gemini-3.1-pro-preview`

Free-tier rules:

- Rate limits are per project and shown in **AI Studio → Rate limits**. The free tier is rate-limited; use it for spot checks or a small test, not a full 20–25 creative run unless it fits.
- **Free-tier prompts and outputs may be used to improve Google products.** Paid tier is not. Do not put confidential client material through the free tier.
- The free tier is separate from **Google AI Plus**. AI Plus is an app subscription (Gemini app, Notebook, Flow); it does **not** provide API keys or API quota for OpenCode.
- `GEMINI_API_KEY` in `.env` is a Google AI Studio key; it is not the AI Plus subscription.

### OpenAI

- There is **no free OpenAI API tier**. ChatGPT Free/Plus/Pro/Business are app subscriptions and do not provide API tokens for OpenCode.
- Cheapest relevant API model: **`openai/gpt-6-luna`** ($0.10/$0.50 per 1M). It read the test image; it misplaced one position, so use it for collectors or a first pass, not the checker.
- Independent checker: **`openai/gpt-6.1-terra`** ($1/$5).
- Hard-case escalation: `openai/gpt-6.2-sol` ($2/$10) or `openai/gpt-6.2-astra` ($8/$40).

### DeepSeek

- **No free API tier.** DeepSeek V4.1 Flash is open-weight, so self-hosting is possible, but this machine cannot run a large MoE model.
- Vision: `deepseek/deepseek-flash` only. `deepseek/deepseek-v4-pro` is text-only.
- Off-peak pricing is half of peak pricing; peak is 01:00–04:00 and 06:00–10:00 UTC, Monday–Friday.

### Free alternative outside these providers

- `opencode/nemotron-3.5-super-vl-free` — free hosted, open weights, vision, 1M context; tested accurately. This is the recommended free/independent checker alternative.

## 5. Cost comparison

Per 1M tokens, USD. Prices checked 2026-11-29; providers can change them.

| Model | Free tier | Paid input / output | Vision | Use |
|---|---|---|---|---|
| **Gemini 4 Hydrogen** | **Yes** | $1.50 / $7.50 | Yes | Best free Gemini; paid is expensive |
| **Gemini 3.8 Flash** | **Yes** | $0.75 / $3.75 to 2026-12-31; $1.50 / $7.50 from 2027-01-01 | Yes | Fast free option |
| **Gemini 3.6 Flash** | **Yes** | $0.75 / $3.75 to 2026; then $1.50 / $7.50 | Yes | Older; 3.8 preferred |
| **Gemini 3.5 Flash-Lite** | **Yes** | $0.30 / $2.50 | Yes | Cheapest paid Gemini |
| **Gemini 3.1 Pro** | No | $2.00 / $12.00 | Yes | Paid only; skip for this project |
| **Gemini 4 Carbon** | No | $2.00 / $10.00 to 2026-11-30; **$4.00 / $20.00 from 2026-12-01** | Yes | Hard-case escalation only |
| **Gemini 4 Argon** | No | Same as Carbon | Yes | Hard-case escalation only |
| **Gemini 4 Neon** | No | $3.00 / $15.00 | Yes | Expensive; skip by default |
| **DeepSeek V4.1 Flash** | No free API | **$0.15 / $0.60 off-peak**; $0.30 / $1.20 peak; cache hit $0.003 / $0.006 | Yes | **Default vision workhorse** |
| **DeepSeek V4 Pro** | No free API | $0.66 / $1.98 off-peak; $1.32 / $3.96 peak | **No** | Text-only; not for vision |
| **GPT-6 Luna** | No free API | **$0.10 / $0.50** | Yes | Cheapest OpenAI; collector/pre-screen |
| **GPT-6.1 Terra** | No free API | $1.00 / $5.00 | Yes | **Default checker** |
| **GPT-6.2 Sol** | No free API | $2.00 / $10.00 | Yes | Newer mid-tier; hard cases |
| **GPT-6.2 Astra** | No free API | $8.00 / $40.00 | Yes | Flagship; hard cases only |
| **Nemotron 3.5 Super VL** | **Free hosted** | $0 | Yes | Free open-weight checker |

**Cost rules**

- DeepSeek Flash off-peak is ~5× cheaper on input and ~6.25× cheaper on output than paid Gemini 3.8 Flash.
- Gemini free tier is $0 but rate-limited and uses free-tier data for product improvement.
- Use DeepSeek Flash for the expensive vision work; use GPT-6.1 Terra only for the independent check.
- The number of frames per creative is a bigger cost lever than the model choice. Reduce frames/key frames before downgrading the checker.
- Escalate a **single hard creative** to GPT-6.2 Sol/Astra or Gemini 4 Carbon; never switch the whole run.

## 6. Change control

Any change to the default model policy requires all of:

1. Update this file.
2. Update the summary in `README.md` and `AGENTS.md`.
3. Update `opencode.jsonc` and/or `.opencode/agents/*.md`.
4. Run the changed model on at least one real creative and compare the output.
5. Do not change a model mid-run; finish the current run or resume with the new configuration.

## 7. Configuration map

| File | What it controls |
|---|---|
| `opencode.jsonc` | Main-agent model and browser MCP servers |
| `.opencode/agents/collector.md` | Collector model |
| `.opencode/agents/analyst.md` | Analyst/resolver model |
| `.opencode/agents/checker.md` | Checker model |
| `.env` | `GEMINI_API_KEY` and other optional keys; never committed |
| `README.md` / `AGENTS.md` | Human and agent summaries of this policy |

## 8. Sources

- Google AI Studio pricing and rate limits, checked 2026-11-29.
- DeepSeek API pricing, checked 2026-11-29.
- OpenAI model catalog/pricing via models.dev, checked 2026-11-29.
- Project vision tests on a synthetic 1080×1350 frame, 2026-11-29.
