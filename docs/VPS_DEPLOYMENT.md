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

The fixture run writes `runs/foxtale-2026-12-10/` and stops at
`Awaiting scope approval`; it creates no `agent.log`. In this intake-only
release the worker stops there: approving scope does **not** start discovery,
because paid execution is disabled until a reviewed provider-budget integration.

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
| Paid stages | **Disabled in this release** (`PAID_EXECUTION_ENABLED = False`). The future path also needs a provider-side hard budget, row approvals, an unchanged scope hash and an explicit `--execute-paid` |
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
2. A person reviews the scope, copies `Scope hash` into
   `Approved scope hash`, and sets `Scope approved`, `Budget approved`,
   `Approved for paid run`, `Approved budget USD`, `Approval by` and
   `Approval date`. The paid-run checkbox is the single human run
   authorization; when it is set, the worker fills missing structural fields
   (market, product scope, platforms, 45-day window, 3 creatives) from the
   recorded judgement. It does not invent strategy fields.
3. The approved hash must match the brief the worker wrote. If any scope field
   changes, the worker writes a new `Scope hash`; the old approval no longer
   matches and the worker asks again.
4. After discovery, the worker writes `Competitor list hash`. A person reviews
   `competitors.json`, copies that hash into `Approved competitors hash` and
   sets `Competitors approved`. Only then may collection start.
5. After the report passes review, `Review passed` is set. Report links are
   withheld until private storage is configured.

## Paid canary — not available in this release

This is an **intake-only release**. `execute_paid()` refuses every call before
any model process starts:

```
Paid execution is disabled in this intake-only release
```

The paid gate code remains for a later, separately reviewed provider-budget
integration. It must not be enabled by setting environment variables in this
release. A future paid canary needs a provider-side hard limit covering every
model and stage, a separate written approval and a fixed budget. No paid run is
part of this repository change.

Future sequence (do not use until the provider integration is reviewed):

1. Set `PINCON_BUDGET_CAP_USD` to the approved amount; it must be at least the
   row's `Approved budget USD` and no larger than what the person approved.
   Set `PINCON_PROVIDER_BUDGET_USD` to a provider-side budget that is at least
   that amount, and `PINCON_SPEND_AUTHORITY=provider-budget` only after that
   budget exists. The worker refuses to start without this acknowledgement.
2. Keep `PINCON_ALLOW_PAID=1`.
3. Run one stage explicitly:
   `python tools/vps_worker.py --execute-paid --stage discovery --run-id <run>`
   then, after competitor approval, `--stage collection`.
4. Watch `agent.log`, the row status and the run folder. Stop on the first
   unexpected charge or model substitution.

## Publishing reviewed reports

After a person reviews the exact outputs, copies `Report hash` into
`Approved report hash`, sets `Review passed`, and the run has `review.json`,
`report_summary.html`, `report_detailed.html` and `activity_calendar.xlsx`:

```
python tools/vps_worker.py --publish --run-id <run>
```

The publish gate requires scope, budget and competitor approvals to still be
valid. The files are uploaded first; only if every upload succeeds are the three
links, `Status = Completed` and `Current stage = completed` written back. If the
Baserow write fails, the error names the uploaded run so a retry does not lose
the reports.

## Backups and recovery

- Back up `pincon-runs` and `pincon-state` before changing the image.
- A restart re-reads the queue ledger and the run folder; completed stages are
  kept by `tools/pipeline.py`.
- `Status = Running` is treated as terminal on restart to avoid a duplicate paid
  run. Inspect the run and clear the status deliberately before resuming.
- `tools/worker_health.py` returns non-zero when the heartbeat is older than
  `PINCON_HEALTH_MAX_AGE` (default 300 seconds).

## Known gaps before a full production run

- **Report storage credentials are not supplied.** `tools/report_store.py`
  writes links only after review; choose `local` behind an authenticated proxy
  or configure `PINCON_REPORT_STORAGE=s3` with bucket credentials. Nothing is
  published by default.
- **Competitor approval UI is manual.** The worker stops, but a person still
  edits the row and re-runs the stage.
- **One browser per worker** requires Chromium in the image and `--no-sandbox`
  in this container profile. Review the security trade-off with Coolify.
- **Model/provider pricing and quotas** are not validated by this worker;
  `tools/preflight.py` remains the pre-paid check.
- The public form's Mobile number label is currently blank in Baserow; fix it
  in the form editor without replacing the form link.
