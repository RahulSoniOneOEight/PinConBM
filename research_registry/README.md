# Creative research registry

A durable index of **reviewed creative analyses** for reuse on similar briefs.
It is not current-run evidence and it does not store downloaded media.

## Add a reviewed run

```powershell
python tools/creative_registry.py add-run runs/companyx-2026-12-08 --category "skincare" --tag "serum,launch"
```

- Only `ad`, `organic` and `draft` creatives with a complete version-2 analysis are archived.
- `pack_shot` and `site_page` are never archived as ads.
- Default visibility is `internal`; use `--shareable` only when the client/source permits reuse.
- Source media is not copied. The original URL, date, selection reason and findings are kept.

## Find prior work

```powershell
python tools/creative_registry.py search --category skincare --format Video
python tools/creative_registry.py search --parameter B02 --option Question
python tools/creative_registry.py show <record_id>
```

## Rules for reuse

1. A registry hit is a **lead**, not current evidence.
2. Open the source URL and confirm the creative still exists, is the same product/format, and is inside the current date window.
3. Reuse the **analysis method and pattern**, not the competitor's creative or a stale count.
4. The new run's `stats.json` must count only creatives collected and verified for that run.
5. Mark a record `shareable` only when the client and source permit cross-client reference.
6. Re-verify after 180 days; `check` reports stale records.

## Maintenance

```powershell
python tools/creative_registry.py check
python tools/creative_registry.py reindex
python tools/creative_registry.py mark-verified <record_id>
python tools/creative_registry.py retire <record_id>
```
