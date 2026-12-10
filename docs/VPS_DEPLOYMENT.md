# PinakaContent VPS queue worker

Baserow Cloud hosts the public form and request table. The VPS runs one private
worker that turns an eligible row into a resumable benchmark run. A form
submission is never approval and never starts paid work.

## Implementation status

Implemented and tested locally: intake mapping, 45-day default, assumption and
question records, scope/budget/competitor/review gates, idempotent queue worker,
run-folder resume marker, Baserow REST client, private report storage adapter,
Coolify image/compose assets and health check. **Not yet done:** the Coolify
deployment, a Baserow database token, VPS provider login, report-bucket
credentials and any paid canary. None of those are required to run the fixture
test below.

```
python -m pytest -q
python tools/vps_worker.py --fixture tests/fixtures/foxtale_request.json --row-id 1
```

The fixture run writes `runs/foxtale-2026-12-10/` and stops at intake; it
creates no `agent.log`. Paid execution is enabled by default but still needs
the single checkbox, the $2 cap and an explicit stage invocation.

## Flow

```
Baserow form -> request row -> intake validation -> brief.json + questions
             -> human scope/budget approval -> discovery
             -> human competitor approval -> collection and analysis
             -> human report review -> private report links
```

The worker only advances the row; the eight benchmark steps still follow
`AGENTS.md` and `skills/registry.json`. All **54 parameters**, the independent
checker, the competitor gate and the report review remain in force.

## Trust boundaries

| Boundary | Rule |
|---|---|
| Form | Public intake only; no approval or budget fields |
| Baserow token | Table-scoped; read rows and update request fields only. No schema, delete or workspace administration |
| Worker | One replica. No public port. Coolify injects secrets; nothing secret is in Git |
| Paid stages | Enabled by default; requires the single checkbox, `$2` worker cap, unchanged scope hash and an explicit `--execute-paid`. `PINCON_PAID_EXECUTION=0` disables it |
| Reports | Private storage only. Report links are not written until the storage adapter is configured |

## Intake rules

- The lookback defaults to **45 days** when the form and row are empty.
- The form's product field becomes `product`; the product scope is assumed from
  the description and listed as a question.
- The market defaults to `India` and is listed as a question. Change
  `PINCON_DEFAULT_MARKET` if the business default changes.
- Platforms come from the form's select field; if that is empty, they are
  inferred from supplied Instagram, Facebook, YouTube and Google Ads links.
- Missing brand link, product, contact email or any platform is a blocker.
- Every assumption is written to `intake.json` and `approval_request.md`.

## Baserow setup

1. Create a database token limited to **read rows** and **update rows** for the
   `Benchmark Requests` table. Do not grant schema, delete or workspace access.
2. Put the token in Coolify as `BASEROW_TOKEN`; the table is `BASEROW_TABLE_ID`
   (currently `1373378`).
3. Keep the approval fields internal: `Scope approved`, `Budget approved`,
   `Approved for paid run`, `Approved budget USD`, `Approval by`, `Approval date`,
   `Competitors approved`, `Review passed`, `Run ID`, `Status`, `Scope hash`,
   `Approved scope hash`, `Competitor list hash`, `Approved competitors hash`,
   `Report hash`, `Approved report hash`.

The worker refuses to run if required fields are missing or the wrong type:

```
python tools/baserow_client.py --check
python tools/vps_worker.py --check
```

`--check` needs only the token and table id; it does not poll or update rows.

## Coolify deployment

1. Create a new **private** resource from this repository, using
   `deploy/Dockerfile` (or `deploy/compose.yaml`).
2. Set one replica. Do not add a public port or domain.
3. Add the environment variables from `deploy/coolify.env.example`. Keep
   `PINCON_BUDGET_CAP_USD=0` and `PINCON_ALLOW_PAID=0` for the first deployment.
4. Create persistent volumes:
   - `pincon-runs:/app/runs` — run folders and resumable state
   - `pincon-state:/app/.worker-state` — queue ledger and heartbeat
   - `pincon-opencode-data:/home/pincon/.local/share/opencode` — provider auth and sessions
   - `pincon-opencode-config:/home/pincon/.config/opencode`
   - `pincon-secrets:/run/secrets/pincon:ro` — `auth.json` and optional `.env`
5. Put the Playwright storage state at
   `/run/secrets/pincon/auth.json` on the volume. It is mounted read-only and
   symlinked into `/app/auth.json`; it is never baked into the image.
6. Connect the model providers inside the container once:
   `docker exec -it <container> opencode auth login` (or configure provider
   environment variables in Coolify). OpenCode data lives on the volume.
7. Start with a read-only smoke test by overriding the command:
   `/opt/venv/bin/python tools/vps_worker.py --fixture /app/tests/fixtures/foxtale_request.json`
   or `--once --dry-run` against the live table. `--dry-run` writes local run
   files but no Baserow fields.
8. Remove the override. The default command polls every
   `PINCON_POLL_SECONDS` and writes a heartbeat for the container health check.

Coolify's terminal is enough; no inbound SSH to the container is needed.

## Approval sequence

1. Worker writes `brief.json`, `intake.json` and `approval_request.md`, then sets
   `Status = Awaiting scope approval`.
2. A person reviews the row and ticks **`Approved for paid run`**. That is the
   single human approval. The worker fills `Scope approved`, `Budget approved`,
   `Approved budget USD` (the **$2 worker cap**), `Approval by`,
   `Approval date` and `Approved scope hash`, plus missing structural fields
   (market, product scope, platforms, 45-day window, 3 creatives). It does not
   invent strategy fields.
3. The recorded hash must match the brief the worker wrote. If any scope field
   changes, the worker writes a new `Scope hash`; the old approval no longer
   matches and the worker asks again.
4. After discovery, the worker writes `Competitor list hash`. A person reviews
   `competitors.json`, copies that hash into `Approved competitors hash` and
   sets `Competitors approved`. Only then may collection start.
   With `PINCON_AUTO_REVIEW=1`, the worker runs
   `tools/auto_review.py` after discovery. It approves only a clean list:
   3–5 competitors, matching products, a stated price, at least two public
   sources and a planned source list. A weak list stays at
   `Awaiting competitor approval` with the reasons in `auto_review.json`.
5. After the report passes review, `Review passed` is set. Report links are
   withheld until private storage is configured.

## Auto-review for unattended runs

`PINCON_AUTO_REVIEW=1` lets the worker review the competitor list after the
discovery stage without waiting for a person. It is a gate, not a rubber stamp:

- 3–5 competitors, unique names, client brand excluded.
- Each competitor names a matching product and a stated price/offer.
- If `brief.price` is present, the competitor price band must overlap it.
- At least two public source URLs and at least two planned/collected public
  sources in `source_plan`.
- The brand record must match `brief.brand` and should have a source plan.

On success the worker sets `approved_by_user`, writes the matching
`Competitor list hash` / `Approved competitors hash`, and moves the row to
`Ready for paid work`. On failure it writes `auto_review.json`, leaves the row
at `Awaiting competitor approval`, and surfaces the reasons in `Last error`.
The module is also usable directly:

```
python tools/auto_review.py runs/<run>
python tools/auto_review.py runs/<run> --apply
```

## Auto-start paid stages

`PINCON_AUTO_PAID=1` lets the poll loop start the two paid stages without a
separate `--execute-paid` command:

- **Discovery** starts when the row is scope-approved and the discovery gate
  passes.
- **Collection** starts only after discovery, track selection and competitor
  approval pass (including auto-review when enabled).

The normal guards still apply: the `Approved for paid run` checkbox, matching
scope hash, approved budget within the worker cap, `PINCON_ALLOW_PAID=1`, a
provider-budget spend authority and the provider budget. Any failed gate leaves
the row at its current status and records `Auto-start …` in `Last error`.
`PINCON_AUTO_PAID=0` restores explicit stage invocation.

## Paid execution — default enabled, $2 cap

Paid execution is now enabled by default (`PAID_EXECUTION_ENABLED = True`).
`PINCON_PAID_EXECUTION=0` is a kill switch. A stage still requires the single
`Approved for paid run` checkbox, the matching scope hash, `PINCON_ALLOW_PAID=1`
and an explicit `--execute-paid` invocation. The worker does not auto-start
model work on a poll.

`PINCON_BUDGET_CAP_USD=2` is the per-run cap. The worker fills
`Approved budget USD` from that cap when the checkbox is set. A row cannot
exceed the cap.

`PINCON_ACKNOWLEDGE_UNPRICED=1` lets preflight proceed when the checker model
has no OpenCode price metadata. It does not raise the cap; inspect the provider
bill and the model policy first.

**Known limitation:** the $2 cap is enforced by the worker, not by the model
provider. Granting paid execution therefore assumes the provider account is
also constrained; the worker cannot prevent a provider from billing beyond $2.
Use `PINCON_PAID_EXECUTION=0` whenever that assumption is not acceptable.

Sequence:

1. Tick `Approved for paid run`; the worker fills the approval fields and
   `Approved budget USD = 2.00`.
2. Keep `PINCON_BUDGET_CAP_USD=2`, `PINCON_PROVIDER_BUDGET_USD=2` and
   `PINCON_SPEND_AUTHORITY=provider-budget` as the operator acknowledgement.
3. Keep `PINCON_ALLOW_PAID=1`.
4. With `PINCON_AUTO_PAID=0`, run one stage explicitly:
   `python tools/vps_worker.py --execute-paid --stage discovery --run-id <run>`
   then, after competitor approval, `--stage collection`.
   With `PINCON_AUTO_PAID=1`, the poll loop starts discovery and then collection
   automatically when each gate passes; no stage command is needed.
5. Watch `agent.log`, the row status and the run folder. Stop on the first
   unexpected charge or model substitution.

## Publishing reports to GitHub Pages + Notion

Rendered HTML and the calendar are published to the **dedicated public report
repository**; Notion gets a private cover page linking to them.

```text
PINCON_REPORT_STORAGE=pages_notion
PAGES_TOKEN=...
PAGES_REPO=pinakacom/pinaka-content-reports
PAGES_BASE_URL=https://pinakacom.github.io/pinaka-content-reports
PAGES_BRANCH=main
NOTION_TOKEN=...
NOTION_PARENT_PAGE_ID=...
```

The report repository is public, so the Pages URLs are public. The Notion parent
page must be shared with the Notion integration. After review and
`Review passed`, run:

```
python tools/vps_worker.py --publish --run-id <run>
```

`tools/pages_store.py` commits only `reports/<run>/` files to the report repo;
`tools/pages_notion_store.py` creates the Notion link page. Baserow stores the
Notion page URL in `Summary report URL`, the detailed Pages URL in
`Detailed report URL`, and the calendar Pages URL in `Calendar URL`.

`notion`, `local` and optional `s3` backends remain available but are not used
when `PINCON_REPORT_STORAGE=pages_notion`.

## Backups and recovery

- Back up `pincon-runs` and `pincon-state` before changing the image.
- A restart re-reads the queue ledger and the run folder; completed stages are
  kept by `tools/pipeline.py`.
- `Status = Running` is treated as terminal on restart to avoid a duplicate paid
  run. Inspect the run and clear the status deliberately before resuming.
- `tools/worker_health.py` returns non-zero when the heartbeat is older than
  `PINCON_HEALTH_MAX_AGE` (default 300 seconds).

## Known gaps before a full production run

- **Notion credentials are not supplied yet.** Create an internal integration,
  share the parent page with it, and set `NOTION_TOKEN` plus
  `NOTION_PARENT_PAGE_ID`. Without those, link-page publishing is blocked.
- **GitHub Pages is public.** The dedicated report repository is public; do not
  use it for confidential reports without an access-controlled proxy.
- **Competitor approval UI is manual.** The worker stops, but a person still
  edits the row and re-runs the stage.
- **One browser per worker** requires Chromium in the image and `--no-sandbox`
  in this container profile. Review the security trade-off with Coolify.
- **Model/provider pricing and quotas** are not validated by this worker;
  `tools/preflight.py` remains the pre-paid check.
- The public form's Mobile number label is currently blank in Baserow; fix it
  in the form editor without replacing the form link.
