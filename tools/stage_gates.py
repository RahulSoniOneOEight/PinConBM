"""Stage gates shared by the pipeline, validation and review.

Every gate returns (issues, warnings). Issues block a stage; warnings are
manual-review items. A run with brief.pipeline_version >= 2 (or an existing
run_state.json) is strict; a legacy run gets warnings where the new contract
was not present when it was collected.
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from gates import PARAMS  # noqa: E402
import run_state  # noqa: E402

CONSEQUENTIAL = {"B03", "B05", "B16", "B18", "S06", "S08"}
DIRECTIONS = {"must_not_rise", "must_not_fall", "must_not_change"}
REVIEW_SECTIONS = {"counts", "evidence", "recommendations", "decisions", "test_cards",
                   "portfolio", "html_reports", "links"}


def load(run, name, default=None):
    path = Path(run) / name
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def strict(run):
    brief = load(run, "brief.json", {}) or {}
    return brief.get("pipeline_version", 1) >= 2 or (Path(run) / run_state.MANIFEST).is_file()


def write_gate(run, stage, issues, warnings):
    path = Path(run) / "gates.json"
    data = load(run, "gates.json", {}) or {"version": 1, "stages": {}}
    data.setdefault("stages", {})[stage] = {
        "ok": not issues,
        "issues": list(issues),
        "warnings": list(warnings),
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temp.replace(path)
    return data


def gate(run, stage, fn):
    issues, warnings = fn(run)
    write_gate(run, stage, issues, warnings)
    return issues, warnings


# ---------- brief and discovery ----------

def brief_contract_issues(run):
    brief = load(run, "brief.json")
    if brief is None:
        return ["brief.json missing"], []
    issues, warnings, v2 = [], [], brief.get("pipeline_version", 1) >= 2
    destination = brief.get("destination_type")
    if destination not in ("product_page", "collection_page", "unknown"):
        (issues if v2 else warnings).append(
            "brief: destination_type must be product_page, collection_page or unknown")
    if destination in ("product_page", "collection_page") and not brief.get("landing_url"):
        (issues if v2 else warnings).append("brief: landing_url is required when the destination is known")
    if brief.get("landing_url") and not re.match(r"^https?://", brief["landing_url"]):
        issues.append("brief: landing_url must start with http:// or https://")
    if not str(brief.get("success_metric", "")).strip():
        (issues if v2 else warnings).append("brief: success_metric is required (or state why none was given)")
    status = brief.get("strategy_status")
    if status not in ("provided", "not_provided"):
        (issues if v2 else warnings).append("brief: strategy_status must be provided or not_provided")
    strategy = [brief.get(k) for k in ("positioning", "jobs", "entry_points", "insight")]
    if status == "provided" and not any(strategy):
        issues.append("brief: strategy_status is provided but no strategy fields are present")
    if status == "not_provided" and any(strategy):
        warnings.append("brief: strategy_status is not_provided but strategy fields are present")
    return issues, warnings


def source_plan_issues(run):
    competitors = load(run, "competitors.json", {}) or {}
    if not competitors:
        return ["competitors.json missing"], []
    issues, warnings = [], []
    strict_run = strict(run)
    log = (Path(run) / "log.md").read_text(encoding="utf-8") if (Path(run) / "log.md").is_file() else ""
    entries = [("brand", competitors.get("brand", {}))] + [
        (f"C{i}", c) for i, c in enumerate(competitors.get("competitors", []), 1)]
    for label, entry in entries:
        plan = entry.get("source_plan")
        if not plan:
            (issues if strict_run else warnings).append(
                f"{label}: no source_plan; record platforms, URLs and status before collection")
            continue
        for item in plan:
            status = item.get("status")
            if status not in ("planned", "collected", "skipped", "blocked"):
                issues.append(f"{label}: source_plan has invalid status {status!r}")
            if status == "planned":
                warnings.append(f"{label}: source_plan still planned for {item.get('platform')}")
            if status in ("skipped", "blocked"):
                platform = str(item.get("platform", ""))
                url = str(item.get("url", ""))
                if platform and platform.lower() not in log.lower() and (not url or url not in log):
                    (issues if strict_run else warnings).append(
                        f"{label}: {platform} marked {status} but no GAP or SKIPPED line explains it")
    return issues, warnings


# ---------- collection ----------

def collection_gate(run):
    from validate import schema_errors
    brief = load(run, "brief.json")
    competitors = load(run, "competitors.json")
    creatives = load(run, "creatives.json", {}).get("creatives", []) if load(run, "creatives.json") else []
    if not brief or not competitors or not creatives:
        return ["collection needs brief.json, competitors.json and creatives.json"], []
    issues, warnings = [], []
    issues += [f"creatives.json: {e}" for e in schema_errors({"creatives": creatives}, "creatives")]
    issues += [f"brief.json: {e}" for e in schema_errors(brief, "brief")]
    issues += [f"competitors.json: {e}" for e in schema_errors(competitors, "competitors")]
    log = (Path(run) / "log.md").read_text(encoding="utf-8") if (Path(run) / "log.md").is_file() else ""
    gaps = [line for line in log.splitlines() if "GAP:" in line or "SKIPPED:" in line]
    names = [c["name"] for c in competitors.get("competitors", [])]
    asked = [(name, brief.get("creatives_per_competitor", 0)) for name in names]
    asked.append((competitors.get("brand", {}).get("name"), brief.get("brand_creatives", 3)))
    for name, want in asked:
        have = sum(1 for c in creatives if c.get("competitor") == name)
        if have < want and not any(name in line for line in gaps):
            issues.append(f"{name}: {have} of {want} creatives and no GAP line")
    if not any(c["id"].startswith("C0-") for c in creatives):
        issues.append("no brand baseline creative (C0-...)")
    for c in creatives:
        cid = c.get("id", "?")
        media = Path(run) / "media" / cid
        if not media.is_dir():
            issues.append(f"{cid}: media folder missing")
        if not (media / "measures.json").is_file():
            issues.append(f"{cid}: measures.json missing; analysis would be based on eye judgement alone")
        media_paths = c.get("media", []) + [f.get("file") for f in c.get("frames", []) if f.get("file")]
        for path in media_paths:
            if not path:
                continue
            # Cleaned videos and audio are intentionally absent after review; frames
            # and measures remain the analysis evidence.
            if str(path).lower().endswith((".mp4", ".mov", ".webm", ".m4a", ".mp3", ".wav")):
                continue
            if not (Path(run) / path).is_file():
                issues.append(f"{cid}: referenced media missing {path}")
        if c.get("format") == "Video":
            need = min(6, int(c.get("duration_s") or 6) + 1)
            if len(c.get("frames", [])) < need:
                issues.append(f"{cid}: video has {len(c.get('frames', []))} frames (need {need}+)")
            if not (media / "transcript.json").is_file():
                warnings.append(f"{cid}: transcript.json missing; audio parameters will be not visible")
        if c.get("product_match") == "Exact product" and (media / "measures.json").is_file():
            measures = json.loads((media / "measures.json").read_text(encoding="utf-8"))
            frames = measures.get("frames", [])
            seen = any(f.get("pack", {}).get("found") and not f["pack"].get("partial") for f in frames)
            text = (" ".join(t.get("text", "") for f in frames for t in f.get("text", [])) + " " +
                    str(c.get("copy", ""))).lower().replace(" ", "")
            pname = next((x.get("product_name", "") for x in competitors.get("competitors", [])
                          if x.get("name") == c.get("competitor")), "")
            brand_words = set(re.findall(r"\w+", str(c.get("competitor", "")).lower()))
            pname = "".join(w for w in re.findall(r"\w+", str(pname).lower()) if w not in brand_words)
            product_type = str(brief.get("product_type", "")).lower().replace(" ", "")
            if not seen and not (product_type and product_type in text) and not (pname and pname in text):
                issues.append(f"{cid}: marked Exact product but no pack match or product-name text")
        if "global page" in str(c.get("selection_reason", "")) and not any(cid in line for line in gaps):
            issues.append(f"{cid}: global-page selection needs a GAP line")
    return issues, warnings


# ---------- analysis ----------

KEPT_EVIDENCE = re.compile(r"(measure:|frame|transcript|copy|image)", re.I)


def analysis_gate(run, require_canary=True):
    from validate import analysis_errors, checks_errors, schema_errors
    creatives = load(run, "creatives.json", {}).get("creatives", [])
    if not creatives:
        return ["analysis needs creatives.json"], []
    issues, warnings = [], []
    checked = set()
    for c in creatives:
        cid, fmt = c.get("id"), c.get("format")
        path = Path(run) / "analysis" / f"{cid}.json"
        if not path.is_file():
            issues.append(f"{cid}: analysis missing")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        issues += [f"{cid}: {e}" for e in schema_errors(data, "analysis") + analysis_errors(data)]
        issues += [f"{cid}: {e}" for e in checks_errors(run, cid, fmt, data)]
        checked.add(cid)
    canary = load(run, "canary.json")
    if canary is None:
        if require_canary:
            (issues if strict(run) else warnings).append(
                "canary.json missing; run pipeline.py canary after one image and one video are resolved")
    else:
        ids = canary.get("creatives", [])
        if not ids:
            issues.append("canary.json lists no creatives")
        for cid in ids:
            if cid not in checked:
                issues.append(f"canary creative {cid} is not a resolved analysis")
        formats = {c.get("format") for c in creatives if c.get("id") in ids}
        available = {c.get("format") for c in creatives}
        if "Image" in available and "Image" not in formats and "Carousel" not in formats:
            issues.append("canary needs an image or carousel creative")
        if "Video" in available and "Video" not in formats:
            issues.append("canary needs a video creative")
        if not canary.get("checked_at"):
            issues.append("canary.json needs checked_at")
    strict_run = strict(run)
    for path in sorted((Path(run) / "checks").glob("*.json")) if (Path(run) / "checks").is_dir() else []:
        check = json.loads(path.read_text(encoding="utf-8"))
        for d in check.get("disagreements", []):
            resolution = d.get("resolution") or ""
            if not resolution.startswith("kept:"):
                continue
            message = f"{path.stem} {d.get('parameter')}: kept resolution needs cited evidence"
            if strict_run and (len(resolution) < 30 or not KEPT_EVIDENCE.search(resolution)):
                issues.append(message)
            elif not strict_run and (len(resolution) < 30 or not KEPT_EVIDENCE.search(resolution)):
                warnings.append(message)
            if d.get("parameter") in CONSEQUENTIAL and not d.get("second_review"):
                (issues if strict_run else warnings).append(
                    f"{path.stem} {d.get('parameter')}: kept consequential disagreement needs second_review")
    return issues, warnings


# ---------- synthesis and decisions ----------

def changed_variable_issue(value):
    if not isinstance(value, list) or len(value) != 1:
        return "changed_variable must be a one-item list naming exactly one variable"
    if not isinstance(value[0], str) or not value[0].strip():
        return "changed_variable must name one non-empty variable"
    return None


def _direction_issue(card):
    direction = card.get("guardrail_direction")
    text = str(card.get("guardrail", "")).lower()
    if direction not in DIRECTIONS:
        return None
    if direction == "must_not_rise" and "must not rise" not in text:
        return "guardrail_direction is must_not_rise but the guardrail text does not say 'must not rise'"
    if direction == "must_not_fall" and "must not fall" not in text:
        return "guardrail_direction is must_not_fall but the guardrail text does not say 'must not fall'"
    if direction == "must_not_change" and not any(x in text for x in ("must not change", "must stay", "must not move")):
        return "guardrail_direction is must_not_change but the guardrail text does not say so"
    return None


def decision_gate(run, require_synthesis=False):
    from validate import decisions_errors, schema_errors
    decisions = load(run, "decisions.json")
    if decisions is None:
        return ["decisions.json missing; run tools/decide.py"], []
    issues, warnings = [], []
    issues += [f"decisions.json: {e}" for e in schema_errors(decisions, "decisions") + decisions_errors(decisions, run)]
    syn = load(run, "synthesis.json")
    if syn is None:
        if require_synthesis:
            issues.append("synthesis.json missing")
        return issues, warnings
    issues += [f"synthesis.json: {e}" for e in schema_errors(syn, "synthesis")]
    v2 = strict(run)
    for i, card in enumerate(syn.get("test_candidates", []), 1):
        if v2:
            for key in ("changed_variable", "guardrail_direction", "metric_type"):
                if not card.get(key):
                    issues.append(f"test card {i}: {key} is required")
            problem = changed_variable_issue(card.get("changed_variable"))
            if problem:
                issues.append(f"test card {i}: {problem}")
        if card.get("metric_type") not in (None, "first_party"):
            issues.append(f"test card {i}: metric_type must be first_party")
        if card.get("guardrail_direction") in DIRECTIONS:
            problem = _direction_issue(card)
            if problem:
                (issues if v2 else warnings).append(f"test card {i}: {problem}")
    rows = decisions.get("parameter_decisions", [])
    for pattern in syn.get("market_patterns", []):
        pid = pattern.get("parameter")
        option = pattern.get("option")
        row = None
        if option:
            row = next((r for r in rows if r.get("parameter") == pid and r.get("option") == option), None)
            if row is None:
                issues.append(f"market pattern {pid}: option {option!r} is not in decisions.json")
        else:
            candidates = [r for r in rows if r.get("parameter") == pid]
            row = max(candidates, key=lambda r: r.get("market", {}).get("n", 0)) if candidates else None
        if v2 and not pattern.get("evidence_class"):
            issues.append(f"market pattern {pid}: evidence_class is required")
        if row and pattern.get("evidence_class") and pattern["evidence_class"] != row.get("evidence_class"):
            (issues if v2 else warnings).append(
                f"market pattern {pid}: evidence_class {pattern['evidence_class']!r} "
                f"but decisions.json says {row.get('evidence_class')!r}")
    stops = syn.get("decision_summary", {}).get("stop", [])
    for text in stops:
        if "B18" in text and "asterisk" in text.lower() and not (syn.get("risk_observations") or {}).get("B18"):
            (issues if v2 else warnings).append(
                "stop B18 asterisk: risk_observations.B18 is required to describe the readability evidence")
    return issues, warnings


# ---------- report ----------

def report_test_issues(content, syn):
    copied, source = content.get("decisions", {}).get("tests", []), syn.get("test_candidates", [])
    if len(copied) != len(source):
        return [f"report decisions.tests: {len(copied)} cards for {len(source)} in synthesis.json"]
    issues = []
    for i, (a, b) in enumerate(zip(copied, source), 1):
        for key in sorted(set(a) | set(b)):
            if key == "evidence":
                if set(a.get(key, [])) != set(b.get(key, [])):
                    issues.append(f"report test {i}: evidence differs from synthesis.json")
            elif a.get(key) != b.get(key):
                issues.append(f"report test {i}: {key}={a.get(key)!r}, synthesis.json says {b.get(key)!r}")
    return issues


def report_decision_issues(content, syn):
    return [f"report decisions.{key} differs from synthesis.json"
            for key in ("double_down", "fix", "test", "stop")
            if content.get("decisions", {}).get(key) != syn.get("decision_summary", {}).get(key)]


def idea_issues(content, rec, run=None):
    cards = content.get("ideas", {}).get("items", [])
    issues, warnings = [], []
    strict_run = strict(run) if run is not None else False
    if len(cards) != len(rec):
        issues.append(f"report ideas: {len(cards)} cards for {len(rec)} recommendations")
    by_id = {r.get("idea_id"): r for r in rec if r.get("idea_id")}
    if by_id:
        for i, card in enumerate(cards, 1):
            idea_id = card.get("idea_id")
            if not idea_id:
                (issues if strict_run else warnings).append(f"report idea {i}: idea_id missing")
            elif idea_id not in by_id:
                issues.append(f"report idea {i}: unknown idea_id {idea_id!r}")
    for i, card in enumerate(cards, 1):
        if not str(card.get("title", "")).strip():
            issues.append(f"report idea {i}: blank title")
    if strict_run:
        for i, card in enumerate(cards, 1):
            if not card.get("idea_id"):
                issues.append(f"report idea {i}: idea_id is required for a v2 run")
    return issues, warnings


def finding_count_issues(content, stats, n_creatives, strict_run=False):
    issues = []
    for item in content.get("findings", {}).get("items", []):
        stat = item.get("stat") or {}
        of = str(stat.get("of") or "")
        if of.isdigit() and int(of) > n_creatives:
            issues.append(f"finding {item.get('headline', '')!r}: stat of={of} exceeds {n_creatives} creatives")
        pid, group, option = stat.get("parameter"), stat.get("group"), stat.get("option")
        if strict_run:
            missing = [k for k, v in (("parameter", pid), ("group", group), ("option", option)) if not v]
            if missing:
                issues.append(f"finding {item.get('headline', '')!r}: stat needs {missing} for a v2 run")
                continue
        if pid:
            group = group or "market"
            g = (stats.get(pid) or {}).get(group, {})
            if not g:
                issues.append(f"finding {item.get('headline', '')!r}: {pid} {group} not in stats.json")
            elif option:
                available = g.get("options", {})
                if option not in available:
                    issues.append(f"finding {item.get('headline', '')!r}: {pid} {group} has no {option!r} option")
                elif stat.get("stat_type") != "measure" and of.isdigit() and stat.get("value") is not None:
                    actual = len(available.get(option, []))
                    if str(actual) != str(stat.get("value")) or str(g.get("of")) != of:
                        issues.append(f"finding {item.get('headline', '')!r}: stat says {stat.get('value')} of "
                                      f"{of} for {pid} {option}, stats.json says {actual} of {g.get('of')}")
        for field in ("headline", "key_line", "detail"):
            for n, m in re.findall(r"\b(\d+)\s+of\s+(\d+)\b", str(item.get(field, "")), re.I):
                if int(m) > n_creatives:
                    issues.append(f"finding {item.get('headline', '')!r}: '{n} of {m}' exceeds "
                                  f"{n_creatives} creatives")
    return issues


def table_status_warnings(content):
    warnings = []
    for key in ("business_table", "style_table"):
        for row in content.get(key, {}).get("rows", []):
            stats = row.get("stats", [])
            for m in [s for s in stats if s.get("group") == "market"]:
                for b in [s for s in stats if s.get("group") == "brand" and s.get("option") == m.get("option")]:
                    if not m.get("of") or not b.get("of"):
                        continue
                    delta = b["n"] / b["of"] - m["n"] / m["of"]
                    status = row.get("status")
                    if ((status == "gap" and delta >= 0) or (status == "lead" and delta <= 0)
                            or (status == "parity" and abs(delta) > 0.2)):
                        warnings.append(f"{key} {row.get('parameter')}: {status} status may conflict with "
                                        f"{m.get('option')!r} shares; verify by hand")
    return warnings


def _render_compare(run):
    from render_html import Report
    from report_kit import kit
    run = Path(run)
    rep = Report(run)
    outputs = (("report.html", "pincon_benchmark_summary.html.j2", False),
               ("report_detailed.html", "pincon_benchmark_detailed.html.j2", True))
    issues = [f"report: {p}" for p in dict.fromkeys(rep.problems)]
    for name, layout, detailed in outputs:
        expected = kit.render(layout, rep.context(detailed))
        path = run / name
        if not path.is_file():
            issues.append(f"{name} missing")
        elif path.read_text(encoding="utf-8") != expected:
            issues.append(f"{name} is not the current render of report_content.json; rerun render_html.py")
    return issues


def report_gate(run):
    from validate import schema_errors
    content = load(run, "report_content.json")
    syn = load(run, "synthesis.json")
    rec_file = load(run, "recommendations.json", {})
    rec = rec_file.get("recommendations", [])
    if content is None:
        return ["report_content.json missing"], []
    issues, warnings = [], []
    issues += [f"report_content.json: {e}" for e in schema_errors(content, "report_content")]
    if syn:
        issues += report_test_issues(content, syn)
        issues += report_decision_issues(content, syn)
    else:
        issues.append("synthesis.json missing")
    idea_result = idea_issues(content, rec, run)
    issues += idea_result[0]
    warnings += idea_result[1]
    stats = load(run, "stats.json", {}).get("parameters", {})
    creatives = load(run, "creatives.json", {}).get("creatives", [])
    issues += finding_count_issues(content, stats, len(creatives), strict_run=strict(run))
    warnings += table_status_warnings(content)
    brief = load(run, "brief.json", {}) or {}
    for i, idea in enumerate(rec, 1):
        claims = idea.get("claims") or []
        for claim in claims:
            if claim.get("status") == "observed" and not claim.get("source"):
                issues.append(f"recommendation {i}: observed claim has no source: {claim.get('text')!r}")
        destination = idea.get("destination_type") or brief.get("destination_type")
        text = f"{idea.get('format_platform', '')} {idea.get('message_proof', '')}".lower()
        if destination in (None, "unknown") and "product page" in text:
            (issues if strict(run) else warnings).append(
                f"recommendation {i}: mentions a product page but destination_type is unknown")
        if idea.get("landing_url") and not re.match(r"^https?://", idea["landing_url"]):
            issues.append(f"recommendation {i}: landing_url must start with http:// or https://")
    ids = [i.get("idea_id") for i in rec if i.get("idea_id")]
    if len(ids) != len(set(ids)):
        issues.append("recommendations: duplicate idea_id")
    try:
        issues += _render_compare(run)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        issues.append(f"report render check failed ({type(exc).__name__}: {exc})")
    return issues, warnings


# ---------- review ----------

def _urls(run):
    creatives = load(run, "creatives.json", {}).get("creatives", [])
    comp = load(run, "competitors.json", {}) or {}
    urls = {c.get("link") for c in creatives if c.get("link")}
    for entry in [comp.get("brand", {})] + comp.get("competitors", []):
        urls |= {v for k, v in entry.items() if isinstance(v, str) and v.startswith("http")}
    return sorted(urls)


def review_gate(run):
    from validate import review_errors, schema_errors
    data = load(run, "review.json")
    if data is None:
        return ["review.json missing"], []
    issues, warnings = [], []
    issues += [f"review.json: {e}" for e in schema_errors(data, "review") + review_errors(data)]
    v2 = strict(run)
    sections = set(data.get("reviewed_sections", []))
    missing = REVIEW_SECTIONS - sections
    if missing:
        (issues if v2 else warnings).append(f"review.json: reviewed_sections missing {sorted(missing)}")
    if v2 and not data.get("artifact_hashes"):
        issues.append("review.json: artifact_hashes is required")
    if v2 and "warnings" not in data:
        issues.append("review.json: warnings list is required (use [] when none)")
    if data.get("artifact_hashes") and (Path(run) / run_state.MANIFEST).is_file():
        recorded = run_state.artifact_hashes(run, "report")
        for name, digest in recorded.items():
            if data["artifact_hashes"].get(name) != digest:
                issues.append(f"review.json: artifact hash for {name} does not match run_state.json")
    if v2:
        if "link_checks" not in data:
            issues.append("review.json: link_checks list is required (use [] only when there are no URLs)")
        checks = {c.get("url"): c for c in data.get("link_checks", [])}
        missing_links = [u for u in _urls(run) if u not in checks]
        if missing_links:
            issues.append(f"review.json: no link check recorded for {len(missing_links)} URL(s), "
                          f"first {missing_links[0]}")
        for url, item in checks.items():
            if item.get("status") not in ("ok", "login_wall", "blocked", "error", "manual"):
                issues.append(f"review.json: invalid link status for {url}")
    return issues, warnings


def verify_all(run):
    issues, warnings = [], []
    state_issues, state_warnings = run_state.verify(run)
    issues += state_issues
    warnings += state_warnings
    for stage, fn in (("brief", brief_contract_issues), ("sources", source_plan_issues),
                      ("collection", collection_gate), ("analysis", analysis_gate),
                      ("decisions", decision_gate), ("report", report_gate),
                      ("review", review_gate)):
        stage_issues, stage_warnings = gate(run, stage, fn)
        issues += stage_issues
        warnings += stage_warnings
    return issues, warnings
