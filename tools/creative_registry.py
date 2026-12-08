"""Reusable creative registry for reviewed benchmark runs.

Phase 1:
  python tools/creative_registry.py add-run runs/<run> --category <category> [--tag ...]
  python tools/creative_registry.py search [filters]
  python tools/creative_registry.py show <record_id|analysis_id>
  python tools/creative_registry.py check

The registry stores structured analysis, checker results, source identity and
provenance. It never copies media. Registry records are leads, not current
evidence: stats.json and report rendering never read this database.
"""
import argparse
import difflib
import hashlib
import json
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from options import split_options  # noqa: E402
from validate import applies  # noqa: E402

PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge" / "parameters.json").read_text(encoding="utf-8"))}
PARAMETERS_HASH = hashlib.sha256((ROOT / "knowledge" / "parameters.json").read_bytes()).hexdigest()
DEFAULT_REGISTRY = ROOT / "registry" / "registry.sqlite"
SCHEMA_VERSION = 2
DEFAULT_FRESH_DAYS = 180
DEFAULT_RETENTION_DAYS = 730
DEFAULT_PATTERN_DAYS = 90
TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|igshid$|ref$|ref_src$|mc_cid$|mc_eid$)", re.I)

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  category TEXT NOT NULL,
  tags_json TEXT NOT NULL DEFAULT '[]',
  manifest_json TEXT NOT NULL,
  review_hash TEXT NOT NULL,
  reviewed_at TEXT,
  pipeline_version INTEGER NOT NULL DEFAULT 1,
  analysis_version INTEGER NOT NULL DEFAULT 2,
  parameters_hash TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS creatives (
  record_id TEXT PRIMARY KEY,
  source_key TEXT NOT NULL UNIQUE,
  brand TEXT NOT NULL,
  product TEXT NOT NULL,
  product_shown TEXT,
  product_type TEXT NOT NULL,
  product_scope TEXT,
  category TEXT NOT NULL,
  tags_json TEXT NOT NULL DEFAULT '[]',
  market TEXT,
  format TEXT NOT NULL,
  placement TEXT,
  paid_or_organic TEXT,
  source_url TEXT NOT NULL,
  platform TEXT,
  source_status TEXT NOT NULL DEFAULT 'unverified',
  first_seen TEXT,
  last_verified_at TEXT,
  media_fingerprint TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  merged_into TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_creatives (
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  record_id TEXT NOT NULL REFERENCES creatives(record_id),
  creative_id TEXT NOT NULL,
  PRIMARY KEY (run_id, record_id)
);
CREATE TABLE IF NOT EXISTS analyses (
  analysis_id TEXT PRIMARY KEY,
  record_id TEXT NOT NULL REFERENCES creatives(record_id),
  run_id TEXT NOT NULL REFERENCES runs(run_id),
  analysis_version INTEGER NOT NULL,
  parameters_hash TEXT NOT NULL,
  analysis_json TEXT NOT NULL,
  measures_json TEXT,
  transcript_json TEXT,
  checker_json TEXT,
  checker_judged INTEGER NOT NULL DEFAULT 0,
  checker_agreed INTEGER NOT NULL DEFAULT 0,
  checker_not_visible INTEGER NOT NULL DEFAULT 0,
  disagreements_json TEXT NOT NULL DEFAULT '[]',
  review_hash TEXT NOT NULL,
  reviewed_at TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
  analysis_id TEXT NOT NULL REFERENCES analyses(analysis_id),
  parameter TEXT NOT NULL,
  option_raw TEXT,
  option TEXT NOT NULL DEFAULT '',
  visible INTEGER NOT NULL DEFAULT 0,
  evidence_class TEXT,
  confidence TEXT,
  finding_text TEXT,
  evidence_json TEXT,
  where_json TEXT,
  resolution TEXT,
  PRIMARY KEY (analysis_id, parameter, option)
);
CREATE TABLE IF NOT EXISTS events (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  action TEXT NOT NULL,
  record_id TEXT,
  run_id TEXT,
  status TEXT,
  method TEXT,
  note TEXT,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
  run_id TEXT NOT NULL,
  analysis_id TEXT NOT NULL,
  used_for TEXT NOT NULL,
  verified_at TEXT,
  created_at TEXT NOT NULL,
  PRIMARY KEY (run_id, analysis_id, used_for)
);
CREATE TABLE IF NOT EXISTS vocabulary (
  kind TEXT NOT NULL,
  value TEXT NOT NULL,
  aliases_json TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL,
  PRIMARY KEY (kind, value)
);
CREATE TABLE IF NOT EXISTS patterns (
  pattern_id TEXT PRIMARY KEY,
  category TEXT NOT NULL,
  product_type TEXT,
  parameter TEXT NOT NULL,
  option TEXT NOT NULL,
  cohort TEXT,
  n INTEGER NOT NULL,
  of INTEGER NOT NULL,
  evidence_class TEXT NOT NULL,
  run_ids_json TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active'
);
CREATE TABLE IF NOT EXISTS registry_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_creatives_category ON creatives(category);
CREATE INDEX IF NOT EXISTS idx_creatives_product_type ON creatives(product_type);
CREATE INDEX IF NOT EXISTS idx_creatives_format ON creatives(format);
CREATE INDEX IF NOT EXISTS idx_findings_parameter_option ON findings(parameter, option);
CREATE INDEX IF NOT EXISTS idx_analyses_record ON analyses(record_id);
"""


class RegistryError(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def migrate(db):
    columns = [row[1] for row in db.execute("PRAGMA table_info(creatives)")]
    if "merged_into" not in columns:
        db.execute("ALTER TABLE creatives ADD COLUMN merged_into TEXT")
    db.execute("INSERT OR REPLACE INTO registry_meta(key, value) VALUES ('schema_version', ?)",
               (str(SCHEMA_VERSION),))
    db.commit()


def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript(SCHEMA)
    migrate(db)
    return db


def normalize_url(url):
    """Remove tracking parameters, keep ad/post ids and other query fields."""
    parsed = urlparse(url)
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
             if not TRACKING.match(k)]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", urlencode(query), ""))


def source_key(creative):
    key = f'{creative.get("platform", "")}|{creative.get("competitor", "")}|{normalize_url(creative["link"])}'
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def media_fingerprint(run, creative):
    paths = list(creative.get("media", [])) + [f["file"] for f in creative.get("frames", []) if f.get("file")]
    entries = []
    for rel in sorted(set(paths)):
        path = Path(run) / rel
        if path.is_file():
            entries.append({"path": rel, "sha256": sha(path), "bytes": path.stat().st_size})
    return sha_text(json.dumps(entries, sort_keys=True)) if entries else None


def review_gate(run, review):
    if not review.get("passed"):
        raise RegistryError("review.json is not passed")
    open_checks = [c for c in review.get("manual_checks", []) if c.get("result") == "open"]
    if open_checks:
        raise RegistryError(f"review.json has {len(open_checks)} open manual check(s)")
    if not review.get("manual_checks"):
        raise RegistryError("review.json has no manual checks")
    if not review.get("checked_at"):
        raise RegistryError("review.json has no checked_at")


def build_manifest(run, brief, competitors, review, review_hash, category, tags):
    artifacts = {}
    for name in ("brief.json", "competitors.json", "creatives.json", "stats.json", "decisions.json",
                 "synthesis.json", "recommendations.json", "report_content.json", "report.md",
                 "report.html", "report_detailed.html", "creative_notes.md"):
        path = run / name
        if path.is_file():
            artifacts[name] = sha(path)
    analyses = {}
    analysis_dir = run / "analysis"
    if analysis_dir.is_dir():
        for path in sorted(analysis_dir.glob("*.json")):
            analyses[path.stem] = sha(path)
    pipeline_version = brief.get("pipeline_version", 1)
    analysis_version = 2
    for path in (run / "analysis").glob("*.json") if (run / "analysis").is_dir() else []:
        try:
            analysis_version = max(analysis_version, int(load(path).get("version", 2)))
        except (OSError, ValueError):
            pass
    return {
        "registry_version": 1,
        "run_id": run.name,
        "category": category,
        "tags": tags,
        "created_at": now(),
        "reviewed_at": review.get("checked_at"),
        "pipeline_version": pipeline_version,
        "legacy": pipeline_version < 2,
        "analysis_version": analysis_version,
        "parameters_hash": PARAMETERS_HASH,
        "review_hash": review_hash,
        "brief": brief,
        "competitors": competitors,
        "artifacts": artifacts,
        "analysis_hashes": analyses,
    }


def creative_product(competitors, creative, brief):
    if creative.get("competitor") == competitors.get("brand", {}).get("name"):
        return competitors.get("brand", {}).get("product_name") or brief["product"]
    for entry in competitors.get("competitors", []):
        if entry.get("name") == creative.get("competitor"):
            return entry.get("product_name") or brief["product"]
    return brief["product"]


def decision_lookup(run):
    path = run / "decisions.json"
    if not path.is_file():
        return {}
    rows = load(path).get("parameter_decisions", [])
    return {(r.get("parameter"), r.get("option")): r for r in rows}


def checker_summary(checks):
    answers = checks.get("answers", {})
    disagreements = checks.get("disagreements", [])
    judged = len(answers)
    not_visible = sum(1 for a in answers.values() if not a.get("visible", True))
    return judged, max(0, judged - len(disagreements)), not_visible, disagreements


def normalize_label(value):
    return " ".join(str(value or "").strip().lower().split())


def ensure_vocabulary(db, category, tags, allow_new=False):
    values = [("category", category)] + [("tag", tag) for tag in tags]
    count = db.execute("SELECT COUNT(*) FROM vocabulary").fetchone()[0]
    missing = []
    for kind, value in values:
        row = db.execute("SELECT 1 FROM vocabulary WHERE kind = ? AND value = ?", (kind, value)).fetchone()
        if row:
            continue
        missing.append(f"{kind}:{value}")
        if count == 0 or allow_new:
            db.execute("INSERT OR IGNORE INTO vocabulary(kind, value, created_at) VALUES (?,?,?)",
                       (kind, value, now()))
    if missing and count and not allow_new:
        raise RegistryError("unknown vocabulary; add it with vocab-add or pass --allow-new-vocabulary: "
                            + ", ".join(missing))


def vocab_add(db, kind, value, aliases=()):
    if kind not in ("category", "tag"):
        raise RegistryError("kind must be category or tag")
    value = normalize_label(value)
    if not value:
        raise RegistryError("value must not be empty")
    db.execute("INSERT OR IGNORE INTO vocabulary(kind, value, aliases_json, created_at) VALUES (?,?,?,?)",
               (kind, value, json.dumps(sorted({normalize_label(a) for a in aliases if normalize_label(a)})), now()))
    db.commit()
    print(f"vocabulary {kind}: {value}")


def vocab_list(db):
    rows = db.execute("SELECT kind, value, aliases_json FROM vocabulary ORDER BY kind, value").fetchall()
    for row in rows:
        aliases = json.loads(row["aliases_json"])
        print(f'{row["kind"]}: {row["value"]}' + (f' (aliases: {", ".join(aliases)})' if aliases else ""))
    print(f"{len(rows)} vocabulary entries")
    return 0


def add_run(run, registry, category, tags, legacy=False, dry_run=False, source_status="unverified",
            allow_new_vocabulary=False):
    category = normalize_label(category)
    if not category:
        raise RegistryError("category must not be empty")
    tags = sorted({normalize_label(t) for t in tags if normalize_label(t)})
    run = Path(run).resolve()
    for name in ("brief.json", "competitors.json", "creatives.json", "review.json"):
        if not (run / name).is_file():
            raise RegistryError(f"{run / name} missing")
    review = load(run / "review.json")
    review_gate(run, review)
    brief = load(run / "brief.json")
    competitors = load(run / "competitors.json")
    creatives = load(run / "creatives.json").get("creatives", [])
    if not creatives:
        raise RegistryError("creatives.json has no creatives")
    pipeline_version = brief.get("pipeline_version", 1)
    legacy = legacy or pipeline_version < 2
    review_hash = sha(run / "review.json")
    manifest = build_manifest(run, brief, competitors, review, review_hash, category, tags)
    manifest["legacy"] = legacy
    if dry_run:
        print(json.dumps({"manifest": manifest, "creatives": len(creatives)}, indent=1))
        return 0
    decisions = decision_lookup(run)
    db = connect(registry)
    added, linked, skipped = 0, 0, 0
    try:
        existing = db.execute("SELECT review_hash FROM runs WHERE run_id = ?", (run.name,)).fetchone()
        if existing:
            if existing["review_hash"] == review_hash:
                print(f"already imported: {run.name}")
                return 0
            raise RegistryError("run already imported with a different review hash; use a new run id")
        ensure_vocabulary(db, category, tags, allow_new=allow_new_vocabulary)
        db.execute(
            "INSERT INTO runs(run_id, category, tags_json, manifest_json, review_hash, reviewed_at, "
            "pipeline_version, analysis_version, parameters_hash, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (run.name, category, json.dumps(tags), json.dumps(manifest), review_hash, review.get("checked_at"),
             pipeline_version, manifest["analysis_version"], PARAMETERS_HASH, now()))
        for creative in creatives:
            cid = creative.get("id")
            if not cid:
                raise RegistryError("creative without id")
            analysis_path = run / "analysis" / f"{cid}.json"
            check_path = run / "checks" / f"{cid}.json"
            if not analysis_path.is_file() or not check_path.is_file():
                raise RegistryError(f"{cid}: analysis or checks missing")
            analysis = load(analysis_path)
            checks = load(check_path)
            if not analysis.get("findings"):
                raise RegistryError(f"{cid}: analysis has no findings")
            expected = {pid for pid, p in PARAMS.items() if applies(p, analysis.get("format"))}
            missing = expected - set(analysis["findings"])
            if missing:
                raise RegistryError(f"{cid}: analysis is missing {len(missing)} applicable parameters")
            for field in ("competitor", "link", "format"):
                if not creative.get(field):
                    raise RegistryError(f"{cid}: creative has no {field}")
            judged, agreed, not_visible, disagreements = checker_summary(checks)
            skey = source_key(creative)
            row = db.execute("SELECT record_id FROM creatives WHERE source_key = ?", (skey,)).fetchone()
            if row:
                record_id = row["record_id"]
                linked += 1
            else:
                record_id = "cr_" + skey
                db.execute(
                    "INSERT INTO creatives(record_id, source_key, brand, product, product_type, product_scope, "
                    "category, tags_json, market, format, placement, paid_or_organic, source_url, platform, "
                    "source_status, first_seen, media_fingerprint, created_at, product_shown) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (record_id, skey, creative["competitor"], creative_product(competitors, creative, brief),
                     brief["product_type"],
                     brief.get("product_scope"), category, json.dumps(tags), brief.get("market"),
                     creative["format"], creative.get("placement"), creative.get("paid_or_organic"),
                     normalize_url(creative["link"]), creative.get("platform"), source_status,
                     creative.get("date_seen"), media_fingerprint(run, creative), now(),
                     creative.get("product_shown")))
                added += 1
            db.execute("INSERT OR IGNORE INTO run_creatives(run_id, record_id, creative_id) VALUES (?,?,?)",
                       (run.name, record_id, cid))
            version = int(analysis.get("version", 2))
            analysis_id = "an_" + sha_text(f"{record_id}|{run.name}|{version}|{PARAMETERS_HASH}")
            if db.execute("SELECT 1 FROM analyses WHERE analysis_id = ?", (analysis_id,)).fetchone():
                skipped += 1
                continue
            measures_path = run / "media" / cid / "measures.json"
            transcript_path = run / "media" / cid / "transcript.json"
            db.execute(
                "INSERT INTO analyses(analysis_id, record_id, run_id, analysis_version, parameters_hash, "
                "analysis_json, measures_json, transcript_json, checker_json, checker_judged, checker_agreed, "
                "checker_not_visible, disagreements_json, review_hash, reviewed_at, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (analysis_id, record_id, run.name, version, PARAMETERS_HASH, json.dumps(analysis),
                 measures_path.read_text(encoding="utf-8") if measures_path.is_file() else None,
                 transcript_path.read_text(encoding="utf-8") if transcript_path.is_file() else None,
                 json.dumps(checks), judged, agreed, not_visible, json.dumps(disagreements), review_hash,
                 review.get("checked_at"), now()))
            resolution_by_pid = {d.get("parameter"): d.get("resolution") for d in disagreements}
            for pid, finding in analysis.get("findings", {}).items():
                if pid not in PARAMS:
                    continue
                raw = finding.get("option") or ""
                options = split_options(raw, PARAMS[pid]["options"]) if raw else [""]
                if not finding.get("visible") or not raw:
                    options = [""]
                for option in options:
                    decision = decisions.get((pid, option)) or decisions.get((pid, raw)) or {}
                    db.execute(
                        "INSERT OR IGNORE INTO findings(analysis_id, parameter, option_raw, option, visible, "
                        "evidence_class, confidence, finding_text, evidence_json, where_json, resolution) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (analysis_id, pid, raw or None, option, 1 if finding.get("visible") else 0,
                         decision.get("evidence_class"), decision.get("confidence"), finding.get("finding"),
                         json.dumps(finding.get("evidence", [])), json.dumps(finding.get("where", [])),
                         resolution_by_pid.get(pid)))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    (run / "run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
                                           encoding="utf-8")
    print(f"imported {run.name}: {added} new creatives, {linked} linked, {skipped} analyses skipped")
    return 0


def canonical_option(pid, option):
    if pid not in PARAMS:
        raise RegistryError(f"unknown parameter {pid!r}")
    options = PARAMS[pid]["options"]
    if option in options:
        return option
    matches = difflib.get_close_matches(option, options, n=3, cutoff=0.5)
    hint = f"; did you mean: {', '.join(matches)}" if matches else ""
    raise RegistryError(f"option {option!r} is not valid for {pid}{hint}")


def search(db, args):
    params, where = [], ["1=1"]
    base = ("SELECT DISTINCT c.record_id, a.analysis_id, c.brand, c.product, c.product_type, c.category, "
            "c.market, c.format, c.placement, c.paid_or_organic, c.source_url, c.source_status, c.product_shown, "
            "c.last_verified_at, c.status AS creative_status, a.analysis_version, a.reviewed_at, "
            "r.pipeline_version, r.status AS run_status "
            "FROM analyses a JOIN creatives c ON c.record_id = a.record_id "
            "JOIN runs r ON r.run_id = a.run_id")
    if args.option and not args.parameter:
        raise RegistryError("--option requires --parameter")
    if args.parameter:
        if args.parameter not in PARAMS:
            raise RegistryError(f"unknown parameter {args.parameter!r}")
        if args.option:
            canonical_option(args.parameter, args.option)
            base += " JOIN findings f ON f.analysis_id = a.analysis_id AND f.parameter = ? AND f.option = ?"
            params += [args.parameter, args.option]
        else:
            base += " JOIN findings f ON f.analysis_id = a.analysis_id AND f.parameter = ?"
            params += [args.parameter]
    for column, value in (("c.category", args.category), ("c.product_type", args.product_type),
                          ("c.format", args.format), ("c.brand", args.brand), ("c.market", args.market)):
        if value:
            where.append(f"lower({column}) = lower(?)")
            params.append(normalize_label(value))
    if args.tag:
        where.append("EXISTS (SELECT 1 FROM json_each(c.tags_json) WHERE lower(value) = lower(?))")
        params.append(normalize_label(args.tag))
    if args.analysis_version:
        where.append("a.analysis_version = ?")
        params.append(args.analysis_version)
    if args.source_status:
        where.append("c.source_status = ?")
        params.append(args.source_status)
    else:
        where.append("c.source_status != 'dead'")
    if not args.include_legacy:
        where.append("r.pipeline_version >= 2")
    if not args.include_retired:
        where.append("c.status = 'active' AND r.status = 'active'")
    if args.fresh_days:
        where.append("c.last_verified_at IS NOT NULL AND date(c.last_verified_at) >= date('now', ?)")
        params.append(f"-{args.fresh_days} days")
    sql = base + " WHERE " + " AND ".join(where) + " ORDER BY a.reviewed_at DESC, c.brand, c.product LIMIT ?"
    params.append(args.limit)
    rows = [dict(r) for r in db.execute(sql, params).fetchall()]
    if not args.all_analyses:
        latest = {}
        for row in rows:
            if row["record_id"] not in latest:
                latest[row["record_id"]] = row
        rows = list(latest.values())
    return rows


def print_rows(rows, as_json):
    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    if not rows:
        print("no matching records")
        return
    for row in rows:
        status = row.get("source_status") or "unknown"
        verified = row.get("last_verified_at") or "unverified"
        print(f'{row["record_id"]}  {row["analysis_id"]}  {row["brand"]} / {row["product"]}  '
              f'{row["format"]}  {row["category"]}  v{row["analysis_version"]}  '
              f'source={status} ({verified})  reviewed={row.get("reviewed_at") or "?"}')


def show(db, record):
    if record.startswith("an_"):
        row = db.execute("SELECT * FROM analyses WHERE analysis_id = ?", (record,)).fetchone()
        if not row:
            raise RegistryError("analysis not found")
        creative = db.execute("SELECT * FROM creatives WHERE record_id = ?", (row["record_id"],)).fetchone()
        analysis_id = record
    else:
        row = db.execute("SELECT * FROM creatives WHERE record_id = ?", (record,)).fetchone()
        if not row:
            raise RegistryError("record not found")
        analysis = db.execute("SELECT * FROM analyses WHERE record_id = ? ORDER BY reviewed_at DESC LIMIT 1",
                              (record,)).fetchone()
        if not analysis:
            raise RegistryError("creative has no analysis")
        creative, row, analysis_id = row, analysis, analysis["analysis_id"]
    out = {"creative": dict(creative), "analysis": dict(row)}
    for key in ("analysis_json", "measures_json", "transcript_json", "checker_json", "disagreements_json"):
        if out["analysis"].get(key):
            try:
                out["analysis"][key] = json.loads(out["analysis"][key])
            except ValueError:
                pass
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def check(db):
    issues, warnings = [], []
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        issues.append(f"SQLite integrity_check: {integrity}")
    version = db.execute("SELECT value FROM registry_meta WHERE key = 'schema_version'").fetchone()
    if not version or int(version["value"]) != SCHEMA_VERSION:
        issues.append(f"registry schema version is {version['value'] if version else 'missing'}, "
                      f"expected {SCHEMA_VERSION}")
    for row in db.execute("SELECT * FROM runs"):
        try:
            json.loads(row["manifest_json"])
        except (TypeError, ValueError):
            issues.append(f'{row["run_id"]}: invalid manifest_json')
        if not row["review_hash"]:
            issues.append(f'{row["run_id"]}: missing review_hash')
    for row in db.execute("SELECT * FROM creatives"):
        if not row["source_url"]:
            issues.append(f'{row["record_id"]}: missing source_url')
        if not row["source_status"]:
            issues.append(f'{row["record_id"]}: missing source_status')
        if row["source_status"] == "unverified":
            warnings.append(f'{row["record_id"]}: source has not been verified')
        if row["source_status"] == "live" and not row["last_verified_at"]:
            warnings.append(f'{row["record_id"]}: live source has no verification date')
        if row["source_status"] == "dead" and row["status"] == "active":
            warnings.append(f'{row["record_id"]}: dead source is still active')
        if row["last_verified_at"] and row["status"] == "active":
            try:
                age = (date.today() - date.fromisoformat(row["last_verified_at"])).days
                if age > DEFAULT_FRESH_DAYS:
                    warnings.append(f'{row["record_id"]}: verification is {age} days old')
            except ValueError:
                warnings.append(f'{row["record_id"]}: invalid last_verified_at')
        if row["status"] == "active" and row["created_at"]:
            try:
                age = (date.today() - date.fromisoformat(row["created_at"][:10])).days
                if age > DEFAULT_RETENTION_DAYS:
                    warnings.append(f'{row["record_id"]}: retention review due ({age} days old)')
            except ValueError:
                pass
    for row in db.execute("SELECT * FROM analyses"):
        for key in ("analysis_json", "checker_json"):
            try:
                json.loads(row[key])
            except (TypeError, ValueError):
                issues.append(f'{row["analysis_id"]}: invalid {key}')
        if row["parameters_hash"] != PARAMETERS_HASH:
            warnings.append(f'{row["analysis_id"]}: parameters_hash differs from current codebook')
        if not row["review_hash"]:
            issues.append(f'{row["analysis_id"]}: missing review_hash')
        if not db.execute("SELECT 1 FROM findings WHERE analysis_id = ? LIMIT 1", (row["analysis_id"],)).fetchone():
            warnings.append(f'{row["analysis_id"]}: no indexed findings')
    for row in db.execute("SELECT * FROM patterns"):
        if row["parameter"] not in PARAMS:
            issues.append(f'{row["pattern_id"]}: unknown parameter {row["parameter"]}')
        elif row["option"] not in PARAMS[row["parameter"]]["options"]:
            issues.append(f'{row["pattern_id"]}: invalid option {row["option"]}')
        if row["n"] > row["of"] or row["of"] < 1:
            issues.append(f'{row["pattern_id"]}: invalid count {row["n"]} of {row["of"]}')
        if row["status"] == "active" and row["expires_at"] < date.today().isoformat():
            warnings.append(f'{row["pattern_id"]}: expired pattern is still active')
    for row in db.execute("SELECT source_key, COUNT(*) AS n FROM creatives GROUP BY source_key HAVING n > 1"):
        issues.append(f'duplicate source_key: {row["source_key"]} ({row["n"]})')
    for row in db.execute("SELECT media_fingerprint, COUNT(DISTINCT record_id) AS n FROM creatives "
                          "WHERE media_fingerprint IS NOT NULL GROUP BY media_fingerprint HAVING n > 1"):
        warnings.append(f'duplicate media fingerprint across {row["n"]} records: {row["media_fingerprint"][:16]}...')
    for issue in issues:
        print("ERROR", issue)
    for warning in warnings:
        print("WARN", warning)
    print(f"{len(issues)} issues, {len(warnings)} warnings")
    return 1 if issues else 0


def mark_verified(db, record, status, method, checked_at, note):
    creative = db.execute("SELECT 1 FROM creatives WHERE record_id = ?", (record,)).fetchone()
    if not creative:
        raise RegistryError("record not found")
    db.execute("UPDATE creatives SET source_status = ?, last_verified_at = ? WHERE record_id = ?",
               (status, checked_at, record))
    db.execute("INSERT INTO events(action, record_id, status, method, note, created_at) VALUES (?,?,?,?,?,?)",
               ("mark-verified", record, status, method, note, now()))
    db.commit()
    print(f"verified {record}: {status} at {checked_at}")


def retire(db, record, reason):
    creative = db.execute("SELECT 1 FROM creatives WHERE record_id = ?", (record,)).fetchone()
    if not creative:
        raise RegistryError("record not found")
    db.execute("UPDATE creatives SET status = 'retired' WHERE record_id = ?", (record,))
    db.execute("INSERT INTO events(action, record_id, status, note, created_at) VALUES (?,?,?,?,?)",
               ("retire", record, "retired", reason, now()))
    db.commit()
    print(f"retired {record}: {reason}")


def use_record(db, run_id, analysis_id, used_for, run_folder=None):
    row = db.execute(
        "SELECT a.record_id, c.source_status, c.last_verified_at "
        "FROM analyses a JOIN creatives c ON c.record_id = a.record_id "
        "WHERE a.analysis_id = ?", (analysis_id,)).fetchone()
    if not row:
        raise RegistryError("analysis not found")
    if row["source_status"] not in ("live", "login_wall") or not row["last_verified_at"]:
        raise RegistryError("source must be marked live or login_wall with a verification date before reuse")
    db.execute("INSERT OR REPLACE INTO usage(run_id, analysis_id, used_for, verified_at, created_at) "
               "VALUES (?,?,?,?,?)", (run_id, analysis_id, used_for, row["last_verified_at"], now()))
    db.commit()
    folder = Path(run_folder) if run_folder else ROOT / "runs" / run_id
    if folder.is_dir():
        path = folder / "registry_leads.json"
        data = {"run_id": run_id, "refs": []}
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            data.setdefault("refs", [])
        ref = {"analysis_id": analysis_id, "record_id": row["record_id"],
               "used_for": used_for, "source_verified_at": row["last_verified_at"]}
        if ref not in data["refs"]:
            data["refs"].append(ref)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        log = folder / "log.md"
        line = f"REGISTRY: {analysis_id} used as {used_for}; source verified {row['last_verified_at']}"
        if log.is_file():
            text = log.read_text(encoding="utf-8")
            if line not in text:
                log.write_text(text.rstrip() + "\n- " + line + "\n", encoding="utf-8")
        print(f"recorded {analysis_id} as {used_for} for {run_id}; wrote {path}")
    else:
        print(f"recorded {analysis_id} as {used_for} for {run_id}; run folder not found")


def merge_records(db, winner, loser):
    if winner == loser:
        raise RegistryError("cannot merge a record into itself")
    for record in (winner, loser):
        if not db.execute("SELECT 1 FROM creatives WHERE record_id = ?", (record,)).fetchone():
            raise RegistryError(f"record not found: {record}")
    for row in db.execute("SELECT run_id, creative_id FROM run_creatives WHERE record_id = ?", (loser,)):
        db.execute("INSERT OR IGNORE INTO run_creatives(run_id, record_id, creative_id) VALUES (?,?,?)",
                   (row["run_id"], winner, row["creative_id"]))
    db.execute("DELETE FROM run_creatives WHERE record_id = ?", (loser,))
    db.execute("UPDATE analyses SET record_id = ? WHERE record_id = ?", (winner, loser))
    db.execute("UPDATE creatives SET status = 'retired', merged_into = ? WHERE record_id = ?",
               (winner, loser))
    db.execute("INSERT INTO events(action, record_id, status, note, created_at) VALUES (?,?,?,?,?)",
               ("merge", loser, "merged", winner, now()))
    db.commit()
    print(f"merged {loser} into {winner}")


def pattern_add(db, category, product_type, parameter, option, cohort, n, of, evidence_class,
                run_ids=(), expires_at=None):
    canonical_option(parameter, option)
    if evidence_class not in ("table_stakes", "differentiator", "white_space", "insufficient"):
        raise RegistryError("invalid evidence_class")
    if of < 1 or n < 0 or n > of:
        raise RegistryError("pattern count must satisfy 0 <= n <= of and of >= 1")
    category = normalize_label(category)
    expires = expires_at or (date.today() + timedelta(days=DEFAULT_PATTERN_DAYS)).isoformat()
    pattern_id = "pt_" + sha_text(f"{category}|{product_type}|{parameter}|{option}|{cohort}")
    db.execute("INSERT OR REPLACE INTO patterns(pattern_id, category, product_type, parameter, option, cohort, "
               "n, of, evidence_class, run_ids_json, created_at, expires_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (pattern_id, category, normalize_label(product_type), parameter, option, cohort, n, of,
                evidence_class, json.dumps(sorted(set(run_ids))), now(), expires))
    db.commit()
    print(f"pattern {pattern_id}: {parameter}={option} ({n} of {of}), expires {expires}")
    return pattern_id


def pattern_list(db, category=None, parameter=None, include_expired=False):
    where, params = ["1=1"], []
    if category:
        where.append("lower(category) = lower(?)")
        params.append(normalize_label(category))
    if parameter:
        where.append("parameter = ?")
        params.append(parameter)
    if not include_expired:
        where.append("status = 'active' AND date(expires_at) >= date('now')")
    rows = db.execute("SELECT * FROM patterns WHERE " + " AND ".join(where) +
                      " ORDER BY category, parameter, option", params).fetchall()
    for row in rows:
        print(f'{row["pattern_id"]}  {row["category"]}/{row["product_type"] or "*"}  '
              f'{row["parameter"]}={row["option"]}  {row["n"]} of {row["of"]}  '
              f'{row["evidence_class"]}  expires={row["expires_at"]}  {row["status"]}')
    print(f"{len(rows)} patterns")
    return 0


def pattern_retire(db, pattern_id, reason):
    row = db.execute("SELECT 1 FROM patterns WHERE pattern_id = ?", (pattern_id,)).fetchone()
    if not row:
        raise RegistryError("pattern not found")
    db.execute("UPDATE patterns SET status = 'retired' WHERE pattern_id = ?", (pattern_id,))
    db.execute("INSERT INTO events(action, record_id, status, note, created_at) VALUES (?,?,?,?,?)",
               ("pattern-retire", pattern_id, "retired", reason, now()))
    db.commit()
    print(f"retired pattern {pattern_id}: {reason}")


EXPORT_TABLES = ("runs", "creatives", "run_creatives", "analyses", "findings", "events", "usage",
                 "vocabulary", "patterns")


def import_db(db, path, replace=False):
    path = Path(path)
    if not path.is_file():
        raise RegistryError(f"{path} missing")
    existing = db.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
    if existing and not replace:
        raise RegistryError("registry is not empty; pass --replace to restore into it")
    if replace:
        for table in reversed(EXPORT_TABLES):
            db.execute(f"DELETE FROM {table}")
    rows = 0
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            item = json.loads(line)
            if item.get("type") == "meta":
                if item.get("registry_version") != 1:
                    raise RegistryError("unsupported registry export version")
                continue
            table = item.get("table")
            if table not in EXPORT_TABLES:
                raise RegistryError(f"unknown export table {table!r}")
            row = item["row"]
            columns = list(row)
            db.execute(f"INSERT OR REPLACE INTO {table}({','.join(columns)}) "
                       f"VALUES ({','.join('?' for _ in columns)})", [row[c] for c in columns])
            rows += 1
    db.commit()
    print(f"imported {path} ({rows} rows)")
    return 0


def export_db(db, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as out:
        out.write(json.dumps({"type": "meta", "registry_version": 1,
                              "exported_at": now()}, ensure_ascii=False) + "\n")
        for table in EXPORT_TABLES:
            for row in db.execute(f"SELECT * FROM {table}"):
                out.write(json.dumps({"type": "row", "table": table, "row": dict(row)},
                                     ensure_ascii=False) + "\n")
    print(f"exported {path} ({path.stat().st_size} bytes); no media copied")
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("add-run")
    p.add_argument("run", type=Path)
    p.add_argument("--category", required=True)
    p.add_argument("--tag", action="append", default=[])
    p.add_argument("--legacy", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--allow-new-vocabulary", action="store_true")
    p.add_argument("--source-status", default="unverified",
                   choices=("live", "login_wall", "dead", "changed", "unverified"))

    p = sub.add_parser("search")
    p.add_argument("--category")
    p.add_argument("--product-type")
    p.add_argument("--format")
    p.add_argument("--brand")
    p.add_argument("--market")
    p.add_argument("--tag")
    p.add_argument("--source-status", choices=("live", "login_wall", "dead", "changed", "unverified"))
    p.add_argument("--parameter")
    p.add_argument("--option")
    p.add_argument("--analysis-version", type=int)
    p.add_argument("--fresh-days", type=int)
    p.add_argument("--include-legacy", action="store_true")
    p.add_argument("--include-retired", action="store_true")
    p.add_argument("--all-analyses", action="store_true", help="show every analysis revision, not one per creative")
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("show")
    p.add_argument("record")

    p = sub.add_parser("check")

    p = sub.add_parser("export")
    p.add_argument("path", type=Path)

    p = sub.add_parser("import")
    p.add_argument("path", type=Path)
    p.add_argument("--replace", action="store_true")

    p = sub.add_parser("merge")
    p.add_argument("winner")
    p.add_argument("loser")

    p = sub.add_parser("vocab-add")
    p.add_argument("kind", choices=("category", "tag"))
    p.add_argument("value")
    p.add_argument("--alias", action="append", default=[])

    p = sub.add_parser("vocab-list")

    p = sub.add_parser("pattern-add")
    p.add_argument("--category", required=True)
    p.add_argument("--product-type", default="")
    p.add_argument("--parameter", required=True)
    p.add_argument("--option", required=True)
    p.add_argument("--cohort", default="")
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--of", type=int, required=True)
    p.add_argument("--class", dest="evidence_class", required=True,
                   choices=("table_stakes", "differentiator", "white_space", "insufficient"))
    p.add_argument("--run-id", action="append", default=[])
    p.add_argument("--expires-at", default=None)

    p = sub.add_parser("pattern-list")
    p.add_argument("--category")
    p.add_argument("--parameter")
    p.add_argument("--include-expired", action="store_true")

    p = sub.add_parser("pattern-retire")
    p.add_argument("pattern_id")
    p.add_argument("--reason", required=True)

    p = sub.add_parser("mark-verified")
    p.add_argument("record")
    p.add_argument("--status", required=True, choices=("live", "login_wall", "dead", "changed", "unverified"))
    p.add_argument("--method", required=True, choices=("manual", "browser", "script"))
    p.add_argument("--checked-at", default=date.today().isoformat())
    p.add_argument("--note", default="")

    p = sub.add_parser("retire")
    p.add_argument("record")
    p.add_argument("--reason", required=True)

    p = sub.add_parser("use")
    p.add_argument("run_id")
    p.add_argument("analysis_id")
    p.add_argument("--for", dest="used_for", required=True)
    p.add_argument("--run-folder", type=Path)

    args = parser.parse_args(argv)
    if args.command == "add-run":
        return add_run(args.run, args.registry, args.category, args.tag, args.legacy,
                       args.dry_run, args.source_status, args.allow_new_vocabulary)
    if args.command == "search":
        db = connect(args.registry)
        try:
            rows = search(db, args)
            print_rows(rows, args.json)
            return 0
        finally:
            db.close()
    db = connect(args.registry)
    try:
        if args.command == "show":
            return show(db, args.record)
        if args.command == "check":
            return check(db)
        if args.command == "export":
            return export_db(db, args.path)
        if args.command == "import":
            return import_db(db, args.path, args.replace)
        if args.command == "merge":
            merge_records(db, args.winner, args.loser)
            return 0
        if args.command == "vocab-add":
            vocab_add(db, args.kind, args.value, args.alias)
            return 0
        if args.command == "vocab-list":
            return vocab_list(db)
        if args.command == "pattern-add":
            pattern_add(db, args.category, args.product_type, args.parameter, args.option,
                        args.cohort, args.n, args.of, args.evidence_class, args.run_id, args.expires_at)
            return 0
        if args.command == "pattern-list":
            return pattern_list(db, args.category, args.parameter, args.include_expired)
        if args.command == "pattern-retire":
            pattern_retire(db, args.pattern_id, args.reason)
            return 0
        if args.command == "mark-verified":
            mark_verified(db, args.record, args.status, args.method, args.checked_at, args.note)
            return 0
        if args.command == "retire":
            retire(db, args.record, args.reason)
            return 0
        if args.command == "use":
            use_record(db, args.run_id, args.analysis_id, args.used_for, args.run_folder)
            return 0
    finally:
        db.close()
    return 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, KeyError, RegistryError, sqlite3.Error) as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        sys.exit(1)
