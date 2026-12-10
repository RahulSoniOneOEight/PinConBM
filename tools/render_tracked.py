"""Render a three-track report into two self-contained HTML files.

    python tools/render_tracked.py runs/<brand>-<date>

Requires an explicit ``brief.mode`` and ``report_content.json`` validating
against ``schemas/tracked_report.schema.json``. Writes the seven-section
``report_summary.html`` and the same plus Appendix A in
``report_detailed.html``. Legacy ten-section output is untouched.
"""

import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from markupsafe import Markup, escape  # noqa: E402
from report_kit import kit  # noqa: E402
from options import split_options  # noqa: E402
from tracked_run import SCORED_KINDS, is_tracked, load, pilot_mode  # noqa: E402
from validate import schema_errors  # noqa: E402

PARAMS = {p["id"]: p for p in json.loads((ROOT / "knowledge/parameters.json").read_text(encoding="utf-8"))}
GLOSSARY = json.loads((ROOT / "knowledge" / "glossary.json").read_text(encoding="utf-8"))
PHOTO = {"Image", "Carousel"}
BRAND_COLOR = "#B7791F"
COMP_COLORS = ["#1F4D3A", "#3E5C76", "#6B4A5E", "#3F6E6A", "#5A5A4F"]
STATUS = {
    "ahead": ("Brand leads", "var(--forest)"),
    "parity": ("On par", "var(--slate)"),
    "different": ("Different", "var(--plum)"),
    "behind": ("Brand is behind", "var(--brick)"),
    "not_covered": ("Not covered", "var(--ink-3)"),
}
LINKS = [("website", "globe", "Website"), ("instagram", "instagram-logo", "Instagram"),
         ("facebook", "facebook-logo", "Facebook"), ("youtube", "youtube-logo", "YouTube"),
         ("ad_library", "megaphone", "Meta Ad Library"), ("google_ads_transparency", "magnifying-glass", "Google Ads")]
LAUNCH_BANNED = re.compile(r"\b(ahead|behind|parity|your ad|brand score)\b", re.I)
TERMS = sorted(GLOSSARY["terms"], key=lambda t: -len(t["term"]))


def gloss(text):
    """Wrap the first use of each glossary term in an accessible tooltip."""
    out = escape(str(text))
    for entry in TERMS:
        term = entry["term"]
        pattern = re.compile(rf"(?<![\w>]){re.escape(term)}(?![\w<])", re.I)
        if pattern.search(out):
            shown = pattern.search(out).group(0)
            out = Markup(pattern.sub(
                f'<abbr title="{escape(entry["meaning"])}">{shown}</abbr>', out, count=1))
    return out


class TrackedReport:
    def __init__(self, run):
        self.run = run
        self.problems = []
        self.brief = load(run, "brief.json")
        self.comps = load(run, "competitors.json")
        self.creatives = {c["id"]: c for c in load(run, "creatives.json")["creatives"]}
        self.content = load(run, "report_content.json")
        self.stats = load(run, "stats.json")
        self.decisions = load(run, "decisions.json")
        self.mode = self.brief["mode"]
        self.brand_name = self.comps["brand"]["name"]
        self.thumbs = self.content.get("thumbnails", {})
        self.analysis = {p.stem: json.loads(p.read_text(encoding="utf-8"))
                         for p in (run / "analysis").glob("*.json")}
        self.brands = self._brands()

    def need(self, cond, msg):
        if not cond:
            self.problems.append(msg)
        return cond

    def _brands(self):
        logos = self.content.get("logos", {})
        entries = [(f"C{i}", c, COMP_COLORS[(i - 1) % len(COMP_COLORS)])
                   for i, c in enumerate(self.comps["competitors"], 1)]
        if self.mode != "launch":
            entries.insert(0, ("C0", self.comps["brand"], BRAND_COLOR))
        out = {}
        for key, data, color in entries:
            path = logos.get(key)
            logo = None
            if path:
                if (self.run / path).exists():
                    logo = kit.image_uri(self.run / path, max_w=96, quality=88)
                else:
                    self.need(False, f"logo for {data['name']} not found: {path}")
            words = re.findall(r"[A-Za-z0-9]+", data["name"])
            initials = (words[0][:2] if len(words) == 1 else words[0][0] + words[1][0]).upper() if words else "?"
            out[data["name"]] = {"key": key, "name": data["name"], "data": data,
                                 "color": color, "logo": logo, "initials": initials}
        return out

    def scoreable_ids(self):
        return [cid for cid, c in self.creatives.items() if c.get("kind") in SCORED_KINDS]

    def brand_of(self, cid):
        return self.brands[self.creatives[cid]["competitor"]]

    def thumb(self, cid, w=120):
        path = self.thumbs.get(cid)
        if not path:
            self.need(False, f"no thumbnail chosen for {cid}")
            return None
        if not (self.run / path).exists():
            self.need(False, f"thumbnail for {cid} not found: {path}")
            return None
        return kit.image_uri(self.run / path, max_w=w)

    def chips(self, ids, detailed):
        out = []
        for cid in ids:
            if not self.need(cid in self.creatives, f"unknown creative {cid}"):
                continue
            c = self.creatives[cid]
            out.append({"id": cid, "brand": c["competitor"],
                        "kind": f"{c.get('kind', 'ad')} {c['format'].lower()}",
                        "is_brand": c["competitor"] == self.brand_name,
                        "thumb": self.thumb(cid), "href": f"#c-{cid}" if detailed else f"#tile-{cid}",
                        "external": False,
                        "title": f"{cid}: {c['competitor']}, {c['placement']}"})
        return out

    def option(self, cid, pid):
        f = self.analysis.get(cid, {}).get("findings", {}).get(pid, {})
        return f.get("option") if f.get("visible") else None

    def check_stats(self, obj, where):
        rows = []
        if isinstance(obj, dict):
            rows = obj.get("stats", [])
        for s in rows:
            actual = self.stats.get("parameters", {}).get(obj.get("parameter"), {}).get(s["group"], {})
            n = len(actual.get("options", {}).get(s["option"], []))
            if (s["n"], s["of"]) != (n, actual.get("of")):
                self.problems.append(
                    f"{where}: {s['option']} {s['n']} of {s['of']} does not match stats.json "
                    f"({n} of {actual.get('of')})")

    # ---------- sections ----------
    def cover(self):
        d = date.fromisoformat(max(c["date_seen"] for c in self.creatives.values()))
        self.date_text = f"{d.day} {d:%b %Y}"
        collage = []
        market_ids = [cid for cid in self.scoreable_ids() if self.creatives[cid]["competitor"] != self.brand_name]
        for cid in market_ids[:3]:
            src = self.thumb(cid, 220)
            if src:
                collage.append({"src": src, "alt": f"{cid} {self.creatives[cid]['competitor']}"})
        if self.mode != "launch":
            brand_pack = [cid for cid in self.scoreable_ids() if self.creatives[cid]["competitor"] == self.brand_name]
            if brand_pack:
                src = self.thumb(brand_pack[0], 220)
                if src:
                    collage.insert(0, {"src": src, "alt": f"{brand_pack[0]} {self.brand_name}"})
        else:
            for path in self.comps["brand"].get("pack_assets", [])[:1]:
                if (self.run / path).exists():
                    collage.insert(0, {"src": kit.image_uri(self.run / path, max_w=220),
                                       "alt": f"{self.brand_name} pack"})
                else:
                    self.need(False, f"brand pack asset not found: {path}")
                break
        badge = self.content["hero"]["badge"]
        if pilot_mode(self.run):
            badge += " · Pilot"
        return {"title": self.content["hero"]["title"], "badge": badge,
                "subtitle": self.content["hero"].get("subtitle"),
                "dek": self.content["glance"]["lede"],
                "collage_note": self.content["hero"].get("collage_note"),
                "collage": collage,
                "meta": [{"icon": "map-pin", "text": self.brief["market"]},
                         {"icon": "calendar-blank", "text": f"{self.date_text} · last {self.brief['time_window_days']} days"},
                         {"icon": "devices", "text": ", ".join(self.brief["platforms"])}]}

    def glance(self, detailed):
        return {"lede": self.content["glance"]["lede"], "confidence": self.content["glance"]["confidence"],
                "items": [{**it, "chips": self.chips(it.get("creatives", []), detailed)}
                          for it in self.content["glance"]["items"]]}

    def actions(self, detailed):
        c = self.content["actions"]
        boxes = []
        for b in c["boxes"]:
            boxes.append({**b, "items": [
                {**i, "chips": self.chips(i.get("evidence", []), detailed)} for i in b["items"]]})
        tests = [{**t, "chips": self.chips(t.get("evidence", []), detailed)}
                 for t in c.get("tests", [])]
        locked = pilot_mode(self.run)
        return {"lede": c["lede"], "boxes": boxes, "tests": tests, "locked": locked,
                "unlock": "Collect at least 9 competitor creatives from 3 brands."
                if self.mode == "launch" else "Collect at least 5 competitor creatives from 2 brands."}

    def brief_section(self):
        c = self.content["brief"]
        cr = list(self.creatives.values())
        scored = [x for x in cr if x.get("kind") in SCORED_KINDS]
        market = [x for x in scored if x["competitor"] != self.brand_name]
        brand = [x for x in scored if x["competitor"] == self.brand_name]
        paid = sum(x["paid_or_organic"] == "Paid" for x in scored)
        videos = sum(x["format"] == "Video" for x in scored)
        exact = sum(x.get("product_match") == "Exact product" for x in market)
        total = len(scored)
        pct = lambda n: round(100 * n / total) if total else 0
        stats = [
            {"icon": "users-three", "value": len(self.comps["competitors"]),
             "label": "competitors" + ("" if self.mode == "launch" else f", plus {self.brand_name}"),
             "logos": list(self.brands.values())},
            {"icon": "images-square", "value": total,
             "label": f"scored creatives ({len(market)} competitor, {len(brand)} brand)"},
            {"icon": "megaphone", "value": paid, "of": total,
             "label": f"paid · {total - paid} organic",
             "split": [{"pct": pct(paid), "color": "var(--ochre)"},
                       {"pct": 100 - pct(paid), "color": "var(--forest)"}]},
            {"icon": "video-camera", "value": videos, "of": total,
             "label": f"videos · {total - videos} photos or carousels",
             "split": [{"pct": pct(videos), "color": "var(--slate)"},
                       {"pct": 100 - pct(videos), "color": "var(--rule)"}]},
            {"icon": "target", "value": exact, "of": len(market) or 1,
             "label": "competitor creatives show the exact product"},
        ]
        plan = None
        if self.content.get("plan_card"):
            plan = self.content["plan_card"]
        pack_check = self.content.get("pack_check")
        if pack_check:
            rows = []
            for row in pack_check["rows"]:
                image = None
                if row.get("image"):
                    if (self.run / row["image"]).exists():
                        image = kit.image_uri(self.run / row["image"], max_w=180)
                    else:
                        self.need(False, f"pack image not found: {row['image']}")
                rows.append({**row, "image_uri": image})
            pack_check = {**pack_check, "rows": rows}
        return {"paragraphs": [gloss(p) for p in c["paragraphs"]],
                "comparability": gloss(c.get("comparability", "")),
                "method_note": gloss(c["method_note"]),
                "stats": stats, "plan": plan,
                "brand_material": self.content.get("brand_material"),
                "pack_check": pack_check}

    def annotations(self):
        groups = {}
        for a in self.content.get("annotations", []):
            cid = a["creative"]
            if not self.need(cid in self.creatives, f"annotation for unknown creative {cid}"):
                continue
            groups.setdefault(cid, []).append(a)
        out = []
        for cid, pins in groups.items():
            c = self.creatives[cid]
            out.append({"id": cid, "brand": self.brand_of(cid), "thumb": self.thumb(cid, 620),
                        "pins": [{**p, "left": round(p["x"] * 100, 2), "top": round(p["y"] * 100, 2)}
                                 for p in sorted(pins, key=lambda x: x["n"])]})
        return out

    def swatches(self):
        return self.content.get("swatches", [])

    def findings(self, detailed):
        f = self.content["findings"]
        self.need(3 <= len(f["items"]) <= 7, f"findings: {len(f['items'])} items, expected 3 to 7")
        items = []
        for it in f["items"]:
            self.need(it["highlight"] in it["key_line"],
                      f'finding "{it["headline"]}": highlight is not in its key line')
            items.append({**it, "chips": self.chips(it["creatives"], detailed)})
        return {"lede": f["lede"], "items": items}

    def scorecard(self, detailed):
        if self.mode == "launch":
            return None
        c = self.content["scorecard"]
        rows, dist = [], Counter()
        for r in c["rows"]:
            self.check_stats(r, f"scorecard {r['parameter']}")
            dist[r["status"]] += 1
            rows.append({**r, "name": PARAMS.get(r["parameter"], {}).get("name", ""),
                         "status_label": STATUS[r["status"]][0],
                         "chips": self.chips(r.get("creatives", []), detailed)})
        return {"lede": c["lede"], "rows": rows,
                "distribution": [{"label": STATUS[k][0], "color": STATUS[k][1], "n": v}
                                 for k, v in dist.items()]}

    def standards(self, detailed):
        if self.mode != "launch":
            return None
        c = self.content["market_standards"]
        rows = []
        for r in c["rows"]:
            self.check_stats(r, f"standards {r['parameter']}")
            market = [s for s in r["stats"] if s["group"] == "market"]
            counts = "; ".join(f'{s["n"]} of {s["of"]}' for s in market)
            rows.append({**r, "name": PARAMS.get(r["parameter"], {}).get("name", ""),
                         "stats_text": counts, "chips": self.chips(r.get("creatives", []), detailed)})
        return {"lede": c["lede"], "rows": rows}

    def house(self):
        mh = self.decisions.get("message_house", {})
        def one(group):
            h = mh.get(group) or {}
            return {"promise": (h.get("promise") or {}).get("option"),
                    "pillars": [p["option"] for p in h.get("pillars", [])],
                    "proofs": [p["option"] for p in h.get("proofs", [])],
                    "creatives": h.get("creatives", 0)}
        return {"market": one("market"), "brand": one("brand") if self.mode != "launch" else None}

    def map_svg(self, m):
        """Positioning map with solid brand dots and a hollow, dashed planned dot for launch."""
        from markupsafe import escape as e
        width, height, pad = 760, 420, 50
        w, h = width - 2 * pad, height - 2 * pad
        pts = []
        for p in m["points"]:
            planned = bool(p.get("planned"))
            if p["brand"] in self.brands:
                b = self.brands[p["brand"]]
            elif planned and p["brand"] == self.brand_name:
                words = re.findall(r"[A-Za-z0-9]+", self.brand_name)
                initials = (words[0][:2] if len(words) == 1 else words[0][0] + words[1][0]).upper() if words else "?"
                b = {"key": "C0", "name": self.brand_name, "color": BRAND_COLOR,
                     "logo": None, "initials": initials}
            else:
                self.need(False, f"positioning map: unknown brand {p['brand']}")
                continue
            cx, cy = pad + p["x"] * w, pad + (1 - p["y"]) * h
            if planned:
                pts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="9" fill="none" '
                           f'stroke="{b["color"]}" stroke-width="2.5" stroke-dasharray="5 3"/>'
                           f'<text x="{cx + 14:.1f}" y="{cy + 4:.1f}" font-size="12" fill="{b["color"]}">'
                           f'Planned: {e(b["name"])}</text>')
            else:
                pts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="8" fill="{b["color"]}"/>'
                           f'<text x="{cx + 12:.1f}" y="{cy + 4:.1f}" font-size="12" fill="#243746">'
                           f'{e(b["name"])}</text>')
        x, y = m["x"], m["y"]
        return Markup(
            f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Positioning map">'
            f'<rect x="{pad}" y="{pad}" width="{w}" height="{h}" fill="var(--card)" stroke="var(--rule)"/>'
            f'<text x="{pad}" y="{height - 14}" font-size="12" fill="var(--ink-3)">← {e(x["low"])}</text>'
            f'<text x="{pad + w}" y="{height - 14}" font-size="12" text-anchor="end" fill="var(--ink-3)">{e(x["high"])} →</text>'
            f'<text x="14" y="{pad}" font-size="12" fill="var(--ink-3)">{e(y["high"])}</text>'
            f'<text x="14" y="{pad + h}" font-size="12" fill="var(--ink-3)">{e(y["low"])}</text>'
            f'<text x="{pad + w / 2}" y="{height - 30}" font-size="12" text-anchor="middle" fill="var(--ink-2)">{e(x["label"])}</text>'
            f'<text x="18" y="{pad + h / 2}" font-size="12" fill="var(--ink-2)" transform="rotate(-90 18 {pad + h / 2})">{e(y["label"])}</text>'
            + "".join(pts) + '</svg>')

    def competitors(self, detailed):
        c = self.content["competitors"]
        rows = []
        for b in self.brands.values():
            why = self.comps["brand"].get("why", "") if b["key"] == "C0" else \
                next((x.get("why", "") for x in self.comps["competitors"] if x["name"] == b["name"]), "")
            mine = [x for x in self.creatives.values() if x["competitor"] == b["name"]]
            rows.append({"brand": b, "is_brand": b["key"] == "C0", "why": why,
                         "product": b["data"].get("product_name") or "",
                         "product_page": b["data"].get("product_page"),
                         "links": [{"url": b["data"][k], "icon": i, "label": l}
                                   for k, i, l in LINKS if b["data"].get(k)],
                         "scored": sum(x.get("kind") in SCORED_KINDS for x in mine),
                         "unscored": sum(x.get("kind") not in SCORED_KINDS for x in mine)})
        gaps = list(c.get("gaps", []))
        log = self.run / "log.md"
        if log.exists():
            gaps += [re.sub(r"^(SKIPPED|GAP):\s*", "", line).strip()
                     for line in log.read_text(encoding="utf-8").splitlines()
                     if line.startswith(("SKIPPED:", "GAP:"))]
        return {"lede": c["lede"], "rows": rows, "selection_rule": c["selection_rule"],
                "creative_rule": c["creative_rule"], "gaps": list(dict.fromkeys(gaps))}

    def notes(self, detailed):
        c = self.content["competitor_notes"]
        brands = []
        for b in c["brands"]:
            if not self.need(b["name"] in self.brands, f"competitor note for unknown brand {b['name']}"):
                continue
            sid = b["standout"]["creative"]
            if not self.need(sid in self.creatives, f"standout creative {sid} unknown"):
                sid = None
            brands.append({**b, "strategy": gloss(b["strategy"]),
                           "brand": self.brands[b["name"]],
                           "standout": {**b["standout"], "id": sid,
                                        "thumb": self.thumb(sid, 160) if sid else None}})
        return {"summary": c["summary"], "brands": brands}

    def ideas(self, detailed):
        c = self.content["ideas"]
        self.need(4 <= len(c["items"]) <= 6, f"ideas: {len(c['items'])}, expected 4 to 6")
        items = []
        for k, i in enumerate(c["items"], 1):
            items.append({"no": f"{k:02d}", **i, "type_class": "lead",
                          "role": "", "idea": i.get("summary", ""), "fields": [
                              {"icon": "play-circle", "label": "Hook", "text": i["hook"]},
                              {"icon": "seal-check", "label": "Proof", "text": i.get("proof") or "Proof still needed"},
                              {"icon": "target", "label": "Serves", "text": i.get("serves") or ""},
                              {"icon": "target", "label": "Test", "text": i.get("test") or ""},
                          ], "chips": self.chips(i.get("creatives", []), detailed)})
        weeks = [{**w, "phase": str(w.get("phase") or "").upper()} for w in c.get("weeks", [])]
        return {"lede": c["lede"], "items": items, "weeks": weeks,
                "weeks_label": "13-week plan" if len(weeks) >= 13 else ("Launch plan" if weeks else "")}

    def signal(self, c):
        bits = []
        if c.get("days_running"):
            bits.append(f'running {c["days_running"]} days')
        if c.get("versions"):
            bits.append(f'{c["versions"]} versions')
        if c.get("views"):
            bits.append(f'{compact(c["views"])} views')
        elif c.get("likes"):
            bits.append(f'{compact(c["likes"])} likes')
        return ", ".join(bits)

    def gallery(self):
        why = self.content.get("why_selected", {})
        tiles = []
        for cid in sorted(self.scoreable_ids(), key=lambda i: (i.startswith("C0-"), i)):
            c = self.creatives[cid]
            if not self.need(why.get(cid), f"why_selected missing for {cid}"):
                pass
            tiles.append({"id": cid, "brand": self.brand_of(cid),
                          "is_brand": c["competitor"] == self.brand_name,
                          "thumb": self.thumb(cid, 420),
                          "paid": c["paid_or_organic"] == "Paid", "format": c["format"],
                          "placement": c["placement"], "match": c.get("product_match", ""),
                          "match_class": "range", "signal": self.signal(c),
                          "why": why.get(cid, ""), "link": c["link"],
                          "draft": c.get("kind") == "draft"})
        return {"lede": self.content["gallery_lede"], "tiles": tiles}

    def creative_notes(self):
        c = self.content
        hooks, stories, why = c.get("hooks", {}), c.get("story", {}), c.get("why_selected", {})
        items = []
        for cid in sorted(self.scoreable_ids(), key=lambda i: (i.startswith("C0-"), i)):
            cr = self.creatives[cid]
            a = self.analysis.get(cid)
            if not self.need(a, f"{cid}: no analysis file"):
                continue
            facts = [("Brand", cr["competitor"]),
                     ("Platform", f'{cr["platform"]} · {cr["placement"]}'),
                     ("Product match", cr.get("product_match")),
                     ("Kind", cr.get("kind")),
                     ("Why selected", why.get(cid) or cr.get("selection_reason")),
                     ("Original", cr["link"])]
            tables = []
            for part, label in (("B", "Business"), ("S", "Style")):
                rows = []
                for pid in sorted(p for p in a["findings"] if p.startswith(part)):
                    f = a["findings"][pid]
                    rows.append({"id": pid, "name": PARAMS[pid]["name"], "finding": f["finding"],
                                 "options": split_options(f.get("option") or "", PARAMS[pid]["options"])
                                 if f.get("option") else []})
                if rows:
                    tables.append({"title": f"{label}: {len(rows)} parameters", "rows": rows})
            frame_paths = [f["file"] for f in cr.get("frames", [])][:4] or \
                [m for m in cr.get("media", []) if m.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))][:4]
            frames = []
            for path in frame_paths:
                if (self.run / path).exists():
                    frames.append(kit.image_uri(self.run / path, max_w=300))
            story = [{"beat": s["beat"], "span": f'{s["from"]:g}–{s["to"]:g} s', "what": s["what"]}
                     for s in stories.get(cid, [])]
            items.append({"id": cid, "brand": self.brand_of(cid), "draft": cr.get("kind") == "draft",
                          "facts": [f"{l}: {t}" for l, t in facts if t],
                          "hook": hooks.get(cid), "frames": frames, "story": story, "tables": tables})
        draft_note = None
        if any(self.creatives[cid].get("kind") == "draft" for cid in self.scoreable_ids()):
            draft_note = "Items marked 'Draft, not yet live' are scored as drafts, not as published ads."
        return {"items": items, "draft_note": draft_note}

    def appendix(self):
        c = self.content["appendix"]
        text = " ".join(c["method"]) + " " + json.dumps(self.content.get("findings", {}))
        found = [t for t in GLOSSARY["terms"]
                 if re.search(rf"\b{re.escape(t['term'])}\b", text, re.I)]
        if len(found) < 5:
            core = ("third-party proof", "CTA", "funnel", "table stake", "white space", "pilot")
            found = [t for t in GLOSSARY["terms"] if t["term"] in core] or GLOSSARY["terms"][:6]
        legend = {
            "benchmark": [("Ahead", "The brand does it more often or more clearly than the market."),
                          ("Parity", "The brand and the market are close."),
                          ("Different", "The brand makes a different choice, not a better or worse one."),
                          ("Behind", "The brand does it less often than the market."),
                          ("Not covered", "No brand material supports this parameter; it is not a failure.")],
            "partial": [("Ahead / Parity / Different", "Compared only where brand material exists."),
                        ("Behind", "The brand does it less often than the market, where it has material."),
                        ("Not covered", "There is no brand material of this kind yet.")],
            "launch": [("Market standard", "At least 60% of competitor creatives do it."),
                       ("Common", "20–59% do it."),
                       ("Rare", "Fewer than 20% do it."),
                       ("Plan fit", "Planned, not decided or conflicts with the brief; never a brand score.")],
        }[self.mode]
        return {"method": c["method"], "coverage": c["coverage"], "glossary": found[:12], "legend": legend}

    def calendar_note(self):
        path = self.run / "activity_calendar.xlsx"
        roster = self.run / "roster.json"
        if path.exists():
            return f"Activity calendar: {path.name} (built from the reviewed roster)."
        if roster.exists():
            return "Activity calendar: roster.json is present; build activity_calendar.xlsx before delivery."
        return "Activity calendar not produced: full roster was not recorded. No claim is made about unseen activity."


def compact(n):
    n = int(n)
    for div, suf in ((1_000_000, "M"), (1_000, "K")):
        if n >= div:
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + suf
    return str(n)


def build(run):
    run = Path(run)
    if not is_tracked(run):
        raise ValueError("not an explicitly tracked run")
    rep = TrackedReport(run)
    mode = rep.mode
    titles = {
        "benchmark": ["At a glance", "What to do next", "What we compared", "Key findings",
                      f"{rep.brand_name} vs the market", "Competitor profiles", "Content ideas"],
        "partial": ["At a glance", "What to do next", "What we compared", "Key findings",
                    f"{rep.brand_name} vs the market", "Competitor profiles", "Content ideas"],
        "launch": ["At a glance", "What to do next", "What we compared", "Key findings",
                   "The market and your plan", "Competitor profiles", "Content ideas"],
    }[mode]
    keys = ["glance", "decisions", "brief", "findings", "vs", "notes", "ideas"]
    S = {k: {"id": k, "num": f"{i:02d}", "title": t} for i, (k, t) in enumerate(zip(keys, titles), 1)}
    S["creatives"] = {"id": "creatives", "num": "A", "title": "Creative-by-creative notes"}
    S["appendix"] = {"id": "appendix", "num": "B", "title": "Method and glossary"}
    appendix = rep.appendix()
    pack = rep.brief_section()
    cover = rep.cover()
    ctx = {
        "page_title": f'{rep.brand_name} {rep.brief["product"]}: {mode} report',
        "side_title": f"{rep.brand_name} · {rep.brief['product']}",
        "side_sub": f"{mode.title()} · {rep.date_text}",
        "toc": [S[k] for k in ("glance", "decisions", "brief", "findings", "vs", "notes", "ideas", "appendix")],
        "S": S, "cover": cover, "glance": rep.glance(detailed=False),
        "actions": rep.actions(False), "brief": pack, "plan": pack["plan"],
        "brand_material": pack["brand_material"], "pack_check": pack["pack_check"],
        "comparability": pack["comparability"],
        "annotations": rep.annotations(), "swatches": rep.swatches(),
        "findings": rep.findings(False), "scorecard": rep.scorecard(False),
        "standards": rep.standards(False), "house": rep.house(),
        "positioning_map": rep.map_svg(rep.content["positioning_map"]) if rep.content.get("positioning_map") else None,
        "positioning_reason": (rep.content.get("positioning_map") or {}).get("reason"),
        "competitors": rep.competitors(False),
        "competitor_notes": rep.notes(False), "ideas": rep.ideas(False),
        "gallery": rep.gallery(), "calendar_note": rep.calendar_note(),
        "appendix": appendix, "glossary": appendix["glossary"], "detailed": False,
        "creatives": [], "creatives_lede": rep.content.get("creatives_lede", ""), "draft_note": None,
    }
    for name, detailed in (("report_summary.html", False), ("report_detailed.html", True)):
        c = dict(ctx)
        c["detailed"] = detailed
        c["toc"] = [S[k] for k in ("glance", "decisions", "brief", "findings", "vs", "notes", "ideas",
                                   *(("creatives",) if detailed else ()), "appendix")]
        c["glance"] = rep.glance(detailed)
        c["actions"] = rep.actions(detailed)
        c["findings"] = rep.findings(detailed)
        c["scorecard"] = rep.scorecard(detailed)
        c["standards"] = rep.standards(detailed)
        c["competitors"] = rep.competitors(detailed)
        c["competitor_notes"] = rep.notes(detailed)
        c["ideas"] = rep.ideas(detailed)
        if detailed:
            notes = rep.creative_notes()
            c["creatives"], c["draft_note"] = notes["items"], notes["draft_note"]
        html = kit.render("pincon_tracked.html.j2", c)
        (run / name).write_text(html, encoding="utf-8")
        print(f"wrote {name} ({(run / name).stat().st_size // 1024} KB)")

    # cross-checks
    for it in rep.content["findings"]["items"]:
        for cid in it["creatives"]:
            if cid not in rep.creatives:
                rep.problems.append(f"finding {it['headline']!r}: unknown creative {cid}")
    icons = {p.stem for p in (ROOT / "report_kit" / "icons" / "phosphor-regular").glob("*.svg")}
    for it in rep.content["glance"]["items"]:
        if it.get("icon") and it["icon"] not in icons:
            rep.problems.append(f"glance icon not in kit: {it['icon']}")
    for it in rep.content["findings"]["items"]:
        if it["icon"] not in icons:
            rep.problems.append(f"finding icon not in kit: {it['icon']}")
    if mode == "launch":
        text = json.dumps(rep.content, ensure_ascii=False)
        hits = sorted(set(m.group(0).lower() for m in LAUNCH_BANNED.finditer(text)))
        if hits:
            rep.problems.append(f"launch content uses brand-score words: {', '.join(hits)}")
    problems = list(dict.fromkeys(rep.problems))
    for p in problems:
        print("PROBLEM", p)
    print(f"{len(problems)} problems")
    return problems


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    run = Path(sys.argv[1]).resolve()
    try:
        track = TrackedReport(run)
    except (FileNotFoundError, KeyError) as exc:
        sys.exit(f"Report not written: {exc}")
    errors = schema_errors(track.content, "tracked_report")
    if errors:
        for e in errors:
            print("PROBLEM report_content.json:", e)
        sys.exit(f"{len(errors)} schema problems; no report written")
    if track.content.get("mode") != track.mode:
        sys.exit(f"report_content.json mode {track.content.get('mode')!r} does not match brief.json {track.mode!r}")
    problems = build(run)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
