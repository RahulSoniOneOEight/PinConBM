# Creative registry

`tools/creative_registry.py` keeps reviewed creatives as reusable **leads**. It stores
structured analysis, checker results, source identity and provenance, but never copies
media. It must never feed `stats.json` or report rendering: a current benchmark counts only
the current run.

The database defaults to `registry/registry.sqlite` and is Git-ignored because it contains
third-party analysis. Use `--registry <path>` for another database.

Access control is filesystem-level in this CLI: only accounts that can write the registry
file can import, verify, merge or retire records. Keep it on a controlled volume, use one
registry per client where needed, and do not expose the SQLite file or JSONL exports as a
public artifact. The tool has no built-in user authentication.

## Import a reviewed run

The run must have a passed `review.json` with no open manual checks, plus an analysis and
checker file for every creative.

```bash
python tools/creative_registry.py add-run runs/companyx-2026-12-08 \
  --category skincare \
  --tag serum \
  --tag launch \
  [--legacy] \
  [--source-status live|login_wall|dead|changed|unverified]
```

`--legacy` is inferred when the brief has no `pipeline_version: 2`. Legacy records remain
readable but are excluded from search by default. Importing the same run twice is
idempotent when the review hash is unchanged.

## Search

```bash
python tools/creative_registry.py search --category skincare --format Video
python tools/creative_registry.py search --parameter B02 --option Question
python tools/creative_registry.py search --category skincare --tag serum
python tools/creative_registry.py search --source-status live --fresh-days 180
python tools/creative_registry.py search --category skincare --include-legacy --json
```

The parameter option must be one of the canonical options in `knowledge/parameters.json`.
Search excludes legacy records by default and excludes retired records unless
`--include-retired` is passed. Dead sources are hidden; `--source-status` selects one status,
and `--fresh-days` requires a recorded verification date. Results are historical leads, not
evidence. Open the source, confirm the product and window, then collect the current sample
independently.

## Inspect and maintain

```bash
python tools/creative_registry.py show <record_id|analysis_id>
python tools/creative_registry.py check
python tools/creative_registry.py mark-verified <record_id> \
  --status live --method manual --checked-at 2026-12-20 --note "..."
python tools/creative_registry.py retire <record_id> --reason "..."
python tools/creative_registry.py use <run_id> <analysis_id> --for "format lead" --run-folder runs/<run>
python tools/creative_registry.py export backup/registry-2026-12.jsonl
python tools/creative_registry.py --registry new.sqlite import backup/registry-2026-12.jsonl
```

`export` writes every table as JSONL; it does not write media. `import` restores into an
empty database; `--replace` is required to overwrite one.

`mark-verified` records an audit event. It does not prove the source still matches unless
the person actually opens and checks it. `retire` is a soft delete. `use` refuses a record
that has not been verified live or login-walled, writes `registry_leads.json` and a
`REGISTRY:` line in the run's `log.md`.

## Vocabulary

Category and tag values are controlled after the first import. Add a new value explicitly:

```bash
python tools/creative_registry.py vocab-add category skincare --alias "skin care"
python tools/creative_registry.py vocab-add tag serum --alias serums
python tools/creative_registry.py vocab-list
```

`add-run` rejects an unknown category or tag after the vocabulary exists. Use
`--allow-new-vocabulary` only when you intend to extend it.

## Patterns

Patterns are derived hypotheses, not evidence, and expire:

```bash
python tools/creative_registry.py pattern-add --category skincare --parameter B02 \
  --option Question --n 1 --of 2 --class insufficient --run-id companyx-2026-12-08
python tools/creative_registry.py pattern-list
python tools/creative_registry.py pattern-list --include-expired
python tools/creative_registry.py pattern-retire <pattern_id> --reason "..."
```

Patterns default to a 90-day expiry. They are never read by `stats.py`.

## Freshness and retention

Verification older than 180 days warns in `check`; a record older than 730 days gets a
retention-review warning. Search excludes dead and retired sources by default. These are
warnings, not silent deletions; `retire` remains a human action.

## Storage model

The SQLite database keeps:

- `runs`: category, tags, manifest, review hash, versions and status
- `creatives`: source identity, brand/product, format, source status, media fingerprint
- `run_creatives`: which creatives belong to each run
- `analyses`: full analysis, measures, transcript and checker JSON
- `findings`: normalized parameter/option rows for exact search
- `events`: verification and retirement audit trail
- `usage`: which prior analyses informed a later run
- `vocabulary`: controlled category and tag values
- `patterns`: derived hypotheses with expiry
- `registry_meta`: schema version and migration state
- `creatives.merged_into`: soft-link for merged duplicate records

No media is copied. `media_fingerprint` is a hash of the collected media at import time;
`measures.json` and transcript text are stored because they are small and useful for review.

## Reuse rules

1. Search by category, product type, format or parameter.
2. Treat results as leads, not current evidence.
3. Open the source; confirm it is live, the right product and in the current window.
4. Still collect the current sample.
5. Count only the current run's `stats.json`.
6. Archive newly reviewed creatives afterwards.

When a record informs a new run, log the reference:

```json
{"analysis_id": "an_...", "used_for": "format lead", "source_verified_at": "2026-12-20"}
```

Do not copy registry counts into the new report.
