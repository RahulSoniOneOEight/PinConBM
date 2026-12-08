"""Store reviewed creative analyses for reuse across similar briefs.

    python tools/creative_registry.py add-run runs/<brand-date> [--shareable]
    python tools/creative_registry.py search --category skincare --format Video
    python tools/creative_registry.py search --parameter B02 --option Question
    python tools/creative_registry.py check
    python tools/creative_registry.py mark-verified <record_id>
    python tools/creative_registry.py retire <record_id>

The registry stores facts and source links, not downloaded media. It is a
research accelerator, not current-run evidence: a reused record must still be
opened, dated and re-checked before it contributes to a live report.
"""

import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from options import split_options
from validate import PARAMS, analysis_errors, schema_errors

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY = ROOT / "research_registry"
SCORED = {"ad", "organic", "draft"}
INDEX_VERSION = 1
FRESH_DAYS = 180


def slug(value, limit=40):
    text = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
    return (text or "brand")[:limit].strip("-")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def fingerprint(creative, analysis):
    return hashlib.sha256(canonical({
        "source_url": creative.get("source_url") or creative["link"],
        "findings": analysis["findings"],
    }).encode("utf-8")).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def record_path(registry, record_id):
    return registry / "creatives" / f"{record_id}.json"


def quality(run, cid, analysis):
    path = run / "checks" / f"{cid}.json"
    if not path.exists():
        return {"checker_present": False, "agreement_rate": None,
                "disagreements": 0, "unresolved": 0}
    checks = load(path)
    from check_compare import options
    total, agree = 0, 0
    for pid, answer in checks.get("answers", {}).items():
        mine = analysis["findings"].get(pid, {"visible": False})
        total += 1
        if options(mine, pid) == options(answer, pid):
            agree += 1
    disagreements = checks.get("disagreements", [])
    return {
        "checker_present": True,
        "agreement_rate": round(agree / total, 3) if total else None,
        "disagreements": len(disagreements),
        "unresolved": sum(1 for d in disagreements if not d.get("resolution")),
    }


def build_record(run, cid, registry, visibility="internal", tags=None, category="", today=None):
    run = Path(run)
    brief = load(run / "brief.json")
    comps = load(run / "competitors.json")
    creatives = {c["id"]: c for c in load(run / "creatives.json")["creatives"]}
    creative = creatives.get(cid)
    if not creative:
        raise ValueError(f"{cid} is not in creatives.json")
    if creative.get("kind") not in SCORED:
        raise ValueError(f"{cid} is {creative.get('kind')!r}; only ad/organic/draft is archived")
    if creative.get("paid_or_organic") == "Not an ad":
        raise ValueError(f"{cid} is not an ad")
    analysis_path = run / "analysis" / f"{cid}.json"
    if not analysis_path.exists():
        raise ValueError(f"{cid} has no reviewed analysis")
    analysis = load(analysis_path)
    errors = schema_errors(analysis, "analysis") + analysis_errors(analysis)
    if errors:
        raise ValueError(f"{cid} analysis is not complete: {errors[0]}")
    if analysis.get("version") != 2:
        raise ValueError(f"{cid} analysis is not version 2")
    brand = creative["competitor"]
    date_seen = creative["date_seen"]
    base_id = f"{slug(brand)}__{cid}__{date_seen}"
    fp = fingerprint(creative, analysis)
    record_id = base_id
    existing = record_path(registry, record_id)
    if existing.exists() and load(existing)["fingerprint"] != fp:
        record_id = f"{base_id}__{fp[:8]}"
    today = today or date.today().isoformat()
    tags = list(dict.fromkeys([*(tags or []), creative.get("kind"), creative.get("format", "").lower(),
                               slug(brief.get("product_type", "")), slug(category) if category else ""]))
    return {
        "schema_version": 1,
        "record_id": record_id,
        "fingerprint": fp,
        "creative": {
            "id": cid, "brand": brand,
            "product": brief["product"], "product_type": brief["product_type"],
            "category": category or brief.get("product_type", ""),
            "market": brief["market"], "format": creative["format"], "kind": creative["kind"],
            "platform": creative["platform"], "placement": creative["placement"],
            "paid_or_organic": creative["paid_or_organic"],
            "source_url": creative["link"], "published": creative.get("published"),
            "date_seen": date_seen, "product_match": creative["product_match"],
            "product_shown": creative["product_shown"],
            "selection_reason": creative.get("selection_reason", ""),
        },
        "analysis": {"version": 2, "format": analysis["format"], "findings": analysis["findings"]},
        "quality": quality(run, cid, analysis),
        "tags": [t for t in tags if t],
        "visibility": visibility,
        "provenance": {
            "run": run.name,
            "run_mode": brief.get("mode", "legacy"),
            "added_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "analysis_path": str(analysis_path.relative_to(run)).replace("\\", "/"),
            "source_note": "Reviewed analysis imported without media",
        },
        "freshness": {"last_verified": today, "verify_after_days": FRESH_DAYS, "status": "active"},
    }


def index_row(registry, record):
    options = []
    for pid, f in record["analysis"]["findings"].items():
        if not f.get("visible") or not f.get("option"):
            continue
        for option in split_options(f["option"], PARAMS.get(pid, {}).get("options", [])):
            options.append(f"{pid}:{option}")
    return {
        "record_id": record["record_id"],
        "path": f"creatives/{record['record_id']}.json",
        "brand": record["creative"]["brand"], "product": record["creative"]["product"],
        "product_type": record["creative"]["product_type"], "category": record["creative"]["category"],
        "market": record["creative"]["market"], "format": record["creative"]["format"],
        "kind": record["creative"]["kind"], "paid_or_organic": record["creative"]["paid_or_organic"],
        "source_url": record["creative"]["source_url"], "date_seen": record["creative"]["date_seen"],
        "visibility": record["visibility"], "status": record["freshness"]["status"],
        "tags": record["tags"], "options": options,
        "added_at": record["provenance"]["added_at"],
    }


def rebuild_index(registry):
    records = []
    for path in sorted((registry / "creatives").glob("*.json")):
        records.append(index_row(registry, load(path)))
    write_json(registry / "index.json", {
        "version": INDEX_VERSION, "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "records": sorted(records, key=lambda r: (r["date_seen"], r["record_id"]), reverse=True),
    })
    return len(records)


def add_record(registry, record, overwrite=False):
    path = record_path(registry, record["record_id"])
    if path.exists() and not overwrite:
        raise FileExistsError(f"{record['record_id']} already exists")
    write_json(path, record)
    rebuild_index(registry)
    return path


def add_run(run, registry=DEFAULT_REGISTRY, visibility="internal", tags=None, category="", overwrite=False):
    run = Path(run)
    if not (run / "creatives.json").exists():
        raise FileNotFoundError("creatives.json missing")
    creatives = load(run / "creatives.json")["creatives"]
    ids = [c["id"] for c in creatives if c.get("kind") in SCORED]
    if not ids:
        raise ValueError("run has no ad/organic/draft creatives to archive")
    added, skipped = [], []
    for cid in sorted(ids):
        try:
            record = build_record(run, cid, registry, visibility, tags, category)
            add_record(registry, record, overwrite)
            added.append(record["record_id"])
        except (ValueError, FileExistsError) as exc:
            skipped.append(f"{cid}: {exc}")
    return added, skipped


def load_index(registry):
    path = registry / "index.json"
    if not path.exists():
        return {"version": INDEX_VERSION, "updated_at": None, "records": []}
    return load(path)


def search(registry, brand=None, category=None, product_type=None, format_=None,
           parameter=None, option=None, tag=None, include_stale=False):
    rows = load_index(registry)["records"]
    out = []
    for row in rows:
        if row["status"] != "active" and not include_stale:
            continue
        if brand and brand.casefold() not in row["brand"].casefold():
            continue
        if category and category.casefold() not in (row.get("category") or "").casefold():
            continue
        if product_type and product_type.casefold() not in (row.get("product_type") or "").casefold():
            continue
        if format_ and row["format"].casefold() != format_.casefold():
            continue
        if parameter and option and f"{parameter.upper()}:{option}" not in row["options"]:
            continue
        if tag and tag.casefold() not in {t.casefold() for t in row.get("tags", [])}:
            continue
        out.append(row)
    return out


def check_registry(registry):
    issues, stale = [], []
    today = date.today()
    seen = set()
    for path in sorted((registry / "creatives").glob("*.json")):
        try:
            record = load(path)
        except json.JSONDecodeError as exc:
            issues.append(f"{path.name}: invalid JSON ({exc})")
            continue
        issues += [f"{path.name}: {e}" for e in schema_errors(record, "creative_archive")]
        rid = record.get("record_id")
        if rid in seen:
            issues.append(f"duplicate record_id {rid}")
        seen.add(rid)
        if path.stem != rid:
            issues.append(f"{path.name}: record_id does not match filename")
        if record.get("fingerprint") != fingerprint(record["creative"], record["analysis"]):
            issues.append(f"{path.name}: fingerprint does not match content")
        try:
            verified = date.fromisoformat(record["freshness"]["last_verified"])
            if (today - verified).days > record["freshness"]["verify_after_days"]:
                stale.append(rid)
        except (ValueError, KeyError):
            issues.append(f"{path.name}: invalid freshness date")
    return issues, stale


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    cmd = argv[0]
    registry = DEFAULT_REGISTRY
    args = argv[1:]
    if "--registry" in args:
        i = args.index("--registry")
        registry = Path(args[i + 1])
        args = args[:i] + args[i + 2:]
    try:
        if cmd == "add-run":
            if not args:
                raise ValueError("add-run needs a run folder")
            visibility = "shareable" if "--shareable" in args else "internal"
            overwrite = "--overwrite" in args
            tags = []
            if "--tag" in args:
                tags = args[args.index("--tag") + 1].split(",")
            category = args[args.index("--category") + 1] if "--category" in args else ""
            added, skipped = add_run(args[0], registry, visibility, tags, category, overwrite)
            for record in added:
                print(f"archived {record}")
            for line in skipped:
                print("skipped", line)
            print(f"{len(added)} archived, {len(skipped)} skipped; index {registry / 'index.json'}")
        elif cmd == "search":
            def val(flag):
                return args[args.index(flag) + 1] if flag in args else None
            rows = search(registry, val("--brand"), val("--category"), val("--product-type"),
                          val("--format"), val("--parameter"), val("--option"), val("--tag"),
                          "--include-stale" in args)
            for row in rows:
                print(f'{row["record_id"]}  {row["brand"]}  {row["format"]}  {row["date_seen"]}  '
                      f'{row["visibility"]}  {row["product_type"]}')
            print(f"{len(rows)} records")
        elif cmd == "show":
            row = next((r for r in load_index(registry)["records"] if r["record_id"] == args[0]), None)
            if not row:
                raise KeyError(args[0])
            print(json.dumps(load(registry / row["path"]), ensure_ascii=False, indent=1))
        elif cmd == "check":
            issues, stale = check_registry(registry)
            for issue in issues:
                print("ISSUE", issue)
            for rid in stale:
                print("STALE", rid)
            print(f"{len(issues)} issues, {len(stale)} stale records")
            return 1 if issues else 0
        elif cmd == "reindex":
            print(f"indexed {rebuild_index(registry)} records")
        elif cmd in ("mark-verified", "retire"):
            path = next((registry / "creatives" / p.name for p in (registry / "creatives").glob("*.json")
                         if load(p)["record_id"] == args[0]), None)
            if not path:
                raise KeyError(args[0])
            record = load(path)
            record["freshness"]["last_verified"] = date.today().isoformat()
            record["freshness"]["status"] = "active" if cmd == "mark-verified" else "retired"
            write_json(path, record)
            rebuild_index(registry)
            print(f"{cmd}: {args[0]}")
        else:
            print(__doc__)
            return 1
    except (IndexError, KeyError, ValueError, FileNotFoundError, FileExistsError) as exc:
        print(f"Registry not changed: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
