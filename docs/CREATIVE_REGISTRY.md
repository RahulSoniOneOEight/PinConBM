# Creative registry: reuse without re-running the whole research cycle

## What it is

A reviewed creative analysis is worth keeping after a report ships. The next
client in a similar category should not pay again for the same shelf research.
The registry stores one record per creative:

- brand, product, product type, category, market, format, placement;
- original source URL and the date it was seen;
- the 54-parameter analysis, evidence and findings;
- checker agreement and disagreements;
- visibility (`internal` or `shareable`) and freshness.

It does **not** store downloaded images or video. Those belong to the source;
the analysis and URL are the reusable asset.

## What it does not replace

A registry record is a **lead**, not current evidence. For a new brief:

1. Search the registry by category, product type, format, brand or option.
2. Open the original URL. Confirm it still exists and matches the product.
3. If it is outside the current window, use it only as a pattern reference;
   do not put it in the new run's counts.
4. Collect at least the current-run sample. The report counts come from the
   new run's `stats.json`, never from the old record.
5. If a record is reused as a reference, say so in the run notes; never present
   another client's creative as this client's evidence.

## Proposed operating model

```
new brief
  -> search registry for category / product / format
  -> shortlist prior creatives and patterns
  -> verify URLs, dates and product match
  -> run the normal current collection (shorter, not skipped)
  -> analyse current creatives
  -> compare with registry patterns
  -> report counts only from the current run
  -> archive newly reviewed creatives
```

For a **CompanyX** run, after review:

```powershell
python tools/creative_registry.py add-run runs/companyx-2026-12-08 `
  --category "skincare" --tag "serum,launch"
```

If CompanyX's material is internal/client-confidential, keep visibility
`internal` (the default). Only use `--shareable` when the client permits it.

## Similar-client example

A new client sells a vitamin C serum in India. The registry has:

- CompanyX: 3 serum reels, `B02=Question`, `S01=Reel`;
- another client in the same category: 2 static ads, `B16=Certification`.

The flow:
1. Search `--category serum --product-type serum`.
2. Read the prior findings; verify the source posts are still live.
3. Use the registry to seed the competitor/creative shortlist.
4. Collect and analyse the new market sample normally.
5. In the report, the counts are only the new sample; prior work informs the
   hypothesis and the pattern library.

## Governance

- `visibility: internal` by default; never share client-specific analysis
  across clients without permission.
- `shareable` means the analysis can be referenced, not that the source media
  can be reused.
- `check` reports records older than 180 days as stale.
- Retire records whose source is deleted or whose product is discontinued.
- Do not archive a creative without a complete reviewed analysis.
