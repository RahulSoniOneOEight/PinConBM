# GPT QC record — VPS queue implementation

Reviewer: OpenAI GPT-6.1 Terra via OpenCode, read-only. No credential files were
read; no deployment or paid work was started.

## Round 1 — FAIL

Findings raised and fixed:

| Finding | Fix |
|---|---|
| Stale scope approval | Human-entered `Approved scope hash` bound to a versioned approval payload; row `Scope hash` is the current value |
| Unreviewed/stale publishing | `review.json` must pass, `review_auto.json` must have no issues, report hashes must match, and `pipeline.py <run> status` must pass |
| Repeated paid execution | Durable active-stage claim, completed-stage receipt, timeout keeps the claim, cross-process lock |
| Competitor checkbox only | `competitors.json` must be schema-valid, `approved_by_user: true`, and match `Approved competitors hash` |
| Live row changes | Paid execution and publishing rebuild the live row and compare it with the approved intake fingerprint |
| Poll overwrites authored brief | Existing brief is preserved when the intake scope is unchanged; a changed scope fails closed |
| Run identity/path traversal | Run IDs validated and resolved inside `runs/`; claim conflicts and changed Run IDs fail closed |
| Queue starvation | Eligible-row pagination plus a rotating cursor |
| Entrypoint override | `/opt/venv/bin/python` and shell overrides supported |
| Report privacy/receipts | HTTPS required, upload receipt written before Baserow write-back |

## Round 2 — FAIL (critical spend item)

The reviewer accepted the code-level fixes but kept one **critical production
blocker**: provider-side spend enforcement.

`PINCON_SPEND_AUTHORITY=provider-budget` and
`PINCON_PROVIDER_BUDGET_USD` are operator acknowledgements, not proof of a
provider hard limit.

**Resolution in this release:** paid execution is explicitly disabled in code
(`PAID_EXECUTION_ENABLED = False`); `execute_paid()` refuses every call before
any model process starts. The approval-gate code remains for a later reviewed
provider-budget integration, but it is unreachable from the shipped release.

This implementation therefore ships intake, approval gating, run-folder
management, private report publishing and deployment assets; it does **not**
claim a production-ready paid execution path.

## Round 3 — PASS WITH FIXES

Verdict for the intake-only release: **PASS WITH FIXES**. No automatic
paid-execution bypass was found. The remaining high finding was queue
starvation at the five-page fetch cap; the cap was removed and a page-6
regression test was added. Cursor updates now run under the queue lock.

## Round 4 — PASS

Narrow re-check of pagination and the paid switch: **PASS** for the intake-only
release. Page 2 and page 6 are reached, the cursor is updated under the lock,
and `execute_paid()` refuses before the model subprocess.

## Final local test evidence

`python -m pytest -q` — **236 passed in 35.52s** after adding the single
`Approved for paid run` checkbox, judgment-fill path and **$2** cap. The
deployed Coolify container was redeployed and is `running:healthy`; its
heartbeat is `idle`.
