"""Build the tracked-run report workbook.

    python tools/workbook_build.py runs/<brand>-<date>
    python tools/workbook_build.py runs/<brand>-<date> --overwrite

The workbook has exactly three tabs:

    Summary | Past Activity Calendar | 90-Day Plan

It is data-driven from the run folder. The Summary uses the authored report
content; the activity tabs use the sourced roster; the plan uses the authored
13-week sprint and recommendations. Legacy runs without ``brief.mode`` keep
using ``tools/calendar_build.py`` and its Guide / Calendar / Activity log tabs.
"""

from __future__ import annotations

import math
import sys
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

from calendar_build import checked_roster, parse_date
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from tracked_run import is_tracked, load

NAVY = "173B4A"
TEAL = "0E6B73"
WARM = "C66A45"
GREEN = "2F7D5B"
CREAM = "FBF8F2"
SOFT = "EAF4F4"
PALE = "F7FAFB"
LINE = "D9E2E8"
MUTED = "5D6B76"
INK = "18242E"

TITLE_FILL = PatternFill("solid", fgColor=NAVY)
HEADER_FILL = PatternFill("solid", fgColor=TEAL)
SOFT_FILL = PatternFill("solid", fgColor=SOFT)
PALE_FILL = PatternFill("solid", fgColor=PALE)
WARM_FILL = PatternFill("solid", fgColor="FDF3ED")
GREEN_FILL = PatternFill("solid", fgColor="EAF3EA")
AMBER_FILL = PatternFill("solid", fgColor="FFF4D6")
GOLD_FILL = PatternFill("solid", fgColor="FDF3E2")
MINT_FILL = PatternFill("solid", fgColor="E8F3EC")
BLUE_FILL = PatternFill("solid", fgColor="E6F2F2")

TITLE_FONT = Font(name="Aptos Display", size=20, bold=True, color="FFFFFF")
SUBTITLE_FONT = Font(name="Aptos", size=10, italic=True, color="E7F3F4")
HEADER_FONT = Font(name="Aptos", size=9, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Aptos", size=10, color=INK)
SMALL_FONT = Font(name="Aptos", size=9, color="34444F")
MUTED_FONT = Font(name="Aptos", size=9, color=MUTED)

thin = Side(style="thin", color=LINE)
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)

MODULE_FILL = {
    "M1": PatternFill("solid", fgColor="E6F2F2"),
    "M2": PatternFill("solid", fgColor="FDF0E8"),
    "M3": PatternFill("solid", fgColor="EFEAF7"),
    "M4": PatternFill("solid", fgColor="EAF3EA"),
    "M5": PatternFill("solid", fgColor="FFF6D9"),
    "M6": PatternFill("solid", fgColor="F2EAF7"),
}

PHASE_COLORS = {
    "PROVE": ("0E6B73", "E6F2F2"),
    "SCALE": ("C66A45", "FDF0E8"),
    "COMPOUND": ("2F7D5B", "EAF3EA"),
}

BRAND_FILLS = (GOLD_FILL, MINT_FILL, BLUE_FILL, WARM_FILL, PALE_FILL)


def clean(value) -> str:
    return " ".join(str(value or "").replace("\r", " ").split())


def safe_text(value) -> str:
    """Prevent public copy from becoming a spreadsheet formula."""
    value = clean(value)
    if value and (value.lstrip().startswith(("=", "+", "-", "@"))
                  or value.startswith(("\t", "\r", "\n"))):
        return "'" + value
    return value


def short(value, limit=180) -> str:
    value = clean(value)
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def fit_height(label: str, width: float, *, base: int = 24, line: int = 12) -> int:
    """Approximate a readable row height for wrapped text."""
    cpl = max(8.0, width * 1.02)
    lines = 0
    for part in str(label or "").split("\n"):
        lines += max(1, math.ceil(len(part) / cpl))
    return max(base, int(lines * line + 8))


def paint_range(ws, row: int, c1: int, c2: int, fill, *, border=True):
    for c in range(c1, c2 + 1):
        cell = ws.cell(row=row, column=c)
        cell.fill = fill
        if border:
            cell.border = BORDER


def merged(ws, row: int, c1: int, c2: int, value, *, font=BODY_FONT, fill=None,
           align=None, height=None):
    if c2 > c1:
        paint_range(ws, row, c1, c2, fill or PatternFill(fill_type=None))
        ws.merge_cells(start_row=row, start_column=c1, end_row=row, end_column=c2)
    cell = ws.cell(row=row, column=c1, value=safe_text(value) if isinstance(value, str) else value)
    cell.font = font
    if fill:
        cell.fill = fill
    cell.border = BORDER
    cell.alignment = align or Alignment(wrap_text=True, vertical="top")
    if height:
        ws.row_dimensions[row].height = height


def merged_block(ws, r1: int, r2: int, c1: int, c2: int, value, *, font=BODY_FONT,
                 fill=None, align=None):
    """Merge a rectangular block; used for the cadence-rule side panel."""
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            cell = ws.cell(row=r, column=c)
            if fill:
                cell.fill = fill
            cell.border = BORDER
    ws.merge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)
    cell = ws.cell(row=r1, column=c1, value=safe_text(value) if isinstance(value, str) else value)
    cell.font = font
    if fill:
        cell.fill = fill
    cell.border = BORDER
    cell.alignment = align or Alignment(wrap_text=True, vertical="center")


def section(ws, row: int, title: str, last_col: int, *, size=14):
    merged(ws, row, 1, last_col, title, font=Font(name="Aptos Display", size=size, bold=True, color=NAVY),
           align=Alignment(vertical="center"), height=24)


def header_row(ws, row: int, values, *, height=28):
    for c, value in enumerate(values, 1):
        cell = ws.cell(row=row, column=c, value=value)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = BORDER
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = height


def body_row(ws, row: int, values, *, height=None, alt=False, font=BODY_FONT):
    for c, value in enumerate(values, 1):
        if isinstance(value, str):
            value = safe_text(value)
        cell = ws.cell(row=row, column=c, value=value)
        cell.font = font
        cell.border = BORDER
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if alt:
            cell.fill = PALE_FILL
    if height:
        ws.row_dimensions[row].height = height


def date_text(value) -> str:
    return value.strftime("%d %b %Y") if isinstance(value, date) else "No dated record"


def event_date(event) -> date | None:
    return parse_date(event.get("start_date"))


def in_range(day: date | None, first: date, last: date) -> bool:
    return day is not None and first <= day <= last


def format_tag(events) -> str:
    blob = " ".join(f"{e.get('type', '')} {e.get('activity', '')}".lower() for e in events)
    if any(word in blob for word in ("creator", "collab", "ugc", "influencer")):
        return "Creator"
    if any(word in blob for word in ("explainer", "demo", "review", "tutorial")):
        return "Explainer"
    if any(word in blob for word in ("teaser", "unveil", "pre-book")):
        return "Teaser"
    if any(word in blob for word in ("static", "image", "carousel", "photo")):
        return "Static"
    return "Other"


def purpose_tag(events) -> str:
    blob = " ".join(f"{e.get('type', '')} {e.get('activity', '')}".lower() for e in events)
    if any(e.get("ongoing") for e in events) or "always-on" in blob or "always on" in blob:
        return "Always-on"
    if "follow" in blob or "collab" in blob:
        return "Launch follow-up"
    if "launch" in blob or "unveil" in blob or "pre-book" in blob:
        return "Launch"
    return "Always-on" if any(e.get("ongoing") for e in events) else "Launch"


def spend_tag(events) -> str:
    values = {clean(e.get("paid_or_organic")) for e in events if clean(e.get("paid_or_organic"))}
    if not values:
        return "Not recorded"
    if len(values) == 1:
        return next(iter(values))
    return "Mixed"


def product_tag(events, brand: str, brief, comps) -> str:
    if brand == comps["brand"]["name"]:
        return clean(brief.get("product")) or "Brand"
    match = next((c for c in comps["competitors"] if c["name"] == brand), {})
    return clean(match.get("product_name")) or clean(brief.get("product")) or "Category"


def tags(events, brand: str, brief, comps) -> str:
    return " · ".join([spend_tag(events), format_tag(events), purpose_tag(events),
                       product_tag(events, brand, brief, comps)])


def cell_summary(events, brand: str, brief, comps, *, empty="—") -> str:
    if not events:
        return empty
    ordered = sorted(events, key=lambda e: (event_date(e) or date.min, clean(e.get("activity"))))
    points = []
    first = ordered[0]
    first_line = clean(first.get("activity"))
    if clean(first.get("signal")):
        first_line += f" ({clean(first.get('signal'))})"
    points.append(f"{len(ordered)} · {short(first_line, 170)}")
    for event in ordered[1:3]:
        line = clean(event.get("activity"))
        if clean(event.get("signal")):
            line += f" ({clean(event.get('signal'))})"
        points.append(f"· {short(line, 150)}")
    if len(points) < 2:
        points.append(f"· {clean(first.get('channel'))} · {clean(first.get('paid_or_organic'))}")
    if len(points) < 3:
        paid = sum(1 for e in ordered if clean(e.get("paid_or_organic")) == "Paid")
        organic = sum(1 for e in ordered if clean(e.get("paid_or_organic")) == "Organic")
        points.append(f"· {paid} paid / {organic} organic")
    if len(ordered) > 3:
        points.append(f"· +{len(ordered) - 3} more in the log")
    points.append(tags(ordered, brand, brief, comps))
    return "\n".join(points[:4])


def insight_points(content, events, brands, window_days: int, window_end: date):
    """Authored findings first, then simple roster facts if the run is thin."""
    points = []
    for item in (content.get("findings", {}) or {}).get("items", [])[:4]:
        headline = clean(item.get("headline"))
        body = clean(item.get("key_line") or item.get("detail"))
        if headline and body:
            points.append((headline, body))
    if len(points) >= 4:
        return points[:4]
    dated = [e for e in events if event_date(e)]
    window_start = window_end - timedelta(days=window_days - 1)
    in_window = [e for e in dated if event_date(e) >= window_start]
    paid = sum(1 for e in events if clean(e.get("paid_or_organic")) == "Paid")
    organic = sum(1 for e in events if clean(e.get("paid_or_organic")) == "Organic")
    latest = max(((event_date(e), clean(e.get("brand"))) for e in dated), default=None)
    activity_word = "activity" if len(events) == 1 else "activities"
    extras = [
        (f"{len(events)} logged {activity_word} across {len(brands)} brands",
         (f"{len(dated)} dated; {len(in_window)} in the last {window_days} days. "
          "Missing records are not proof of inactivity.")),
        ("Paid and organic are both present",
         f"{paid} paid and {organic} organic records in the roster. Use the calendar to see where they cluster."),
    ]
    if latest:
        extras.append((f"Latest logged activity: {latest[1]}",
                       f"The newest dated record is {date_text(latest[0])}. Check the ad library before treating a gap as a pause."))
    for point in extras:
        if point not in points:
            points.append(point)
        if len(points) >= 4:
            break
    return points[:4]


def brand_notes(content):
    return {clean(b.get("name")): b for b in (content.get("competitor_notes", {}) or {}).get("brands", [])}


def benchmark_points(stats, creatives, brand):
    """Market-level points from stats.json, distinct from the one-page findings."""
    if not stats:
        return []
    points = []
    market = [c for c in creatives if c.get("competitor") != brand
              and c.get("kind") in ("ad", "organic", "draft")]
    if market:
        paid = sum(1 for c in market if clean(c.get("paid_or_organic")) == "Paid")
        points.append((f"{paid} of {len(market)} competitor creatives are paid",
                       "Use the paid/organic split to decide how much of the plan is always-on versus launch-led."))

    def top(pid):
        market_stats = stats.get("parameters", {}).get(pid, {}).get("market", {})
        of = market_stats.get("of", 0)
        options = market_stats.get("options", {})
        if not of or not options:
            return None
        option, ids = max(options.items(), key=lambda item: len(item[1]))
        return option, len(ids), of

    offer = top("B14")
    if offer:
        option, n, of = offer
        if "no offer" in option.lower() or option.lower() in ("none", "no offer"):
            points.append((f"{n} of {of} competitor creatives carry no offer",
                           "A price or offer line on action ads can stand out if the margin allows it."))
        else:
            points.append((f"Top offer: {option} ({n} of {of})",
                           "Match the category's offer convention only where it fits the brand's margin."))
    proof = top("B16")
    if proof:
        option, n, of = proof
        if "none" in option.lower() or "no " in option.lower():
            points.append((f"{n} of {of} show no social proof",
                           "Ratings, reviews and creator proof are open ground."))
        else:
            points.append((f"Top proof: {option} ({n} of {of})",
                           "Match or beat the proof the category already uses."))
    cta = top("B23")
    if cta:
        option, n, of = cta
        if "none" in option.lower() or "no " in option.lower():
            points.append((f"{n} of {of} have no CTA",
                           "Show and say the buy step in every asset."))
        else:
            points.append((f"Top CTA: {option} ({n} of {of})",
                           "Make the action explicit in the first and last frame."))
    fmt = top("S01")
    if fmt:
        option, n, of = fmt
        points.append((f"{n} of {of} use {option}",
                       "Match the format only where it serves the idea; do not copy the creative."))
    return points[:4]


def snapshot_rows(events, brands, brand, brief, comps, content, window_days, window_end):
    notes = brand_notes(content)
    window_start = window_end - timedelta(days=window_days - 1)
    by_brand = defaultdict(list)
    for event in events:
        by_brand[clean(event.get("brand"))].append(event)
    rows = []
    for name in brands:
        records = by_brand.get(name, [])
        dated = [e for e in records if event_date(e)]
        note = notes.get(name, {})
        if name == brand:
            doing = (clean(note.get("strategy")) or clean(brief.get("brand_positioning"))
                     or clean(brief.get("campaign_goal")) or "Brand baseline")
            metric = clean(brief.get("success_metric"))
            watch = (f"Set the baseline for {metric}" if metric and not metric.lower().startswith("not provided")
                     else "Set a first-party baseline")
        elif not records:
            doing = "No logged activity in this sample."
            watch = "Check the ad library before treating this as a pause."
        else:
            doing = clean(note.get("strategy")) or "No authored note; read the activity log."
            repeats = [clean(x) for x in (note.get("repeats") or []) if clean(x)]
            does_not = [clean(x) for x in (note.get("does_not") or []) if clean(x)]
            watch = "; ".join(repeats[:2]) or (does_not[0] if does_not else "Check the ad library for the next move.")
        rows.append({
            "name": name,
            "doing": short(doing, 150),
            "watch": short(watch, 130),
            "records": len(records),
            "paid": sum(1 for e in records if clean(e.get("paid_or_organic")) == "Paid"),
            "organic": sum(1 for e in records if clean(e.get("paid_or_organic")) == "Organic"),
            "window": sum(1 for e in dated if event_date(e) >= window_start),
            "latest": max((event_date(e) for e in dated), default=None),
        })
    return rows


def summary_sheet(wb, run, brief, comps, roster, content, stats, creatives, events, brands, brand, first, last):
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = NAVY
    window_days = int(brief.get("time_window_days") or ((last - first).days + 1))
    prepared = parse_date(brief.get("scope_date")) or last
    dated = [e for e in events if event_date(e)]
    window_start = last - timedelta(days=window_days - 1)
    in_window = [e for e in dated if event_date(e) >= window_start]

    product = clean(brief.get("product"))
    title = f"{brand} — {product} — Competitor Activity Review" if product else f"{brand} — Competitor Activity Review"
    merged(ws, 1, 1, 8, title, font=TITLE_FONT, fill=TITLE_FILL,
           align=Alignment(vertical="center"), height=38)
    merged(ws, 2, 1, 8,
           f"Executive summary · prepared {prepared:%d %b %Y} · {len(events)} log entries "
           f"({len(dated)} dated) · {window_days}-day focus: {window_start:%d %b}–{last:%d %b %Y}",
           font=SUBTITLE_FONT, fill=TITLE_FILL, align=Alignment(vertical="center", wrap_text=True), height=30)

    section(ws, 4, "The one-page read", 8, size=15)
    for i, (head, body) in enumerate(insight_points(content, events, brands, window_days, last)):
        r = 5 + i * 2
        merged(ws, r, 1, 8, head, font=Font(name="Aptos", size=11, bold=True, color=TEAL),
               fill=SOFT_FILL if i % 2 == 0 else PALE_FILL, align=Alignment(vertical="center"), height=24)
        merged(ws, r + 1, 1, 8, body, font=SMALL_FONT,
               fill=SOFT_FILL if i % 2 == 0 else PALE_FILL,
               align=Alignment(wrap_text=True, vertical="top"),
               height=fit_height(body, 132, base=30))

    snap_start = 5 + 8 + 2
    section(ws, snap_start, "Brand snapshot", 8)
    merged(ws, snap_start + 1, 1, 8,
           "Research view only. Counts include historical last-seen rows; the focus column uses dated records in the current window.",
           font=MUTED_FONT, align=Alignment(wrap_text=True), height=22)
    headers = ["Brand", "What they are doing", "What to watch", "Records", "Paid", "Organic",
               f"{window_days}-day", "Latest logged"]
    header_row(ws, snap_start + 3, headers)
    rows = snapshot_rows(events, brands, brand, brief, comps, content, window_days, last)
    for i, row in enumerate(rows):
        r = snap_start + 4 + i
        values = [row["name"], row["doing"], row["watch"], row["records"], row["paid"], row["organic"],
                  row["window"], row["latest"] if row["latest"] else "No dated record"]
        body_row(ws, r, values, height=max(42, fit_height(row["doing"], 38, base=42),
                                           fit_height(row["watch"], 38, base=42)), alt=(i % 2 == 1))
        ws.cell(row=r, column=1).font = Font(name="Aptos", size=10, bold=True, color=NAVY)
        if isinstance(row["latest"], date):
            ws.cell(row=r, column=8).number_format = "dd mmm yyyy"

    bench_start = snap_start + 5 + len(rows)
    section(ws, bench_start, "Category benchmark — what the market data shows", 8)
    record_word = "record" if len(events) == 1 else "records"
    merged(ws, bench_start + 1, 1, 8,
           f"{len(events)} logged {record_word} across {len(brands)} brands; {len(in_window)} in the current "
           f"{window_days}-day window. Public signals only; no reach, spend or sales data.",
           font=MUTED_FONT, align=Alignment(wrap_text=True), height=22)
    points = benchmark_points(stats, creatives, brand) or insight_points(content, events, brands, window_days, last)
    for i, (finding, implication) in enumerate(points[:4]):
        r = bench_start + 2 + i
        merged(ws, r, 1, 2, finding, font=Font(name="Aptos", size=10, bold=True, color=TEAL),
               fill=SOFT_FILL if i % 2 == 0 else PALE_FILL,
               align=Alignment(wrap_text=True, vertical="center"), height=fit_height(finding, 50, base=34))
        merged(ws, r, 3, 8, implication, font=SMALL_FONT,
               fill=SOFT_FILL if i % 2 == 0 else PALE_FILL,
               align=Alignment(wrap_text=True, vertical="top"), height=fit_height(implication, 84, base=34))

    tie_row = bench_start + 2 + len(points[:4])
    merged(ws, tie_row, 1, 8,
           "So what: the 90-Day Plan turns these gaps into reusable modules — creator proof, product demo, "
           "humour or another differentiator, ratings and an action bumper.",
           font=Font(name="Aptos", size=9, italic=True, color=NAVY), fill=WARM_FILL,
           align=Alignment(wrap_text=True, vertical="center"), height=30)

    map_start = tie_row + 3
    section(ws, map_start, "Tabs and how to read them", 8)
    merged(ws, map_start + 1, 1, 2, "Tab", font=HEADER_FONT, fill=HEADER_FILL,
           align=Alignment(vertical="center"), height=24)
    merged(ws, map_start + 1, 3, 4, "What it answers", font=HEADER_FONT, fill=HEADER_FILL,
           align=Alignment(vertical="center"), height=24)
    merged(ws, map_start + 1, 5, 8, "How to read it", font=HEADER_FONT, fill=HEADER_FILL,
           align=Alignment(vertical="center"), height=24)
    guide = [
        ("Summary", "What is the category doing, and which competitor needs attention?",
         "Start here. Read the one-page insights, then the brand snapshot. ‘Not recorded’ is not inactivity."),
        ("Past Activity Calendar", "When did each brand move, and what creative did they run?",
         "Weeks and months down, brands across; each cell has 2–3 observations plus tags. Creative focus lists the posts."),
        ("90-Day Plan", "What should the reviewing brand do next, and how will it be measured?",
         "Three phase cards, a weekly cadence, a 13-week sprint, creative modules, a scorecard and trigger rules."),
    ]
    for i, (tab, answers, read) in enumerate(guide):
        r = map_start + 2 + i
        row_height = max(44, fit_height(answers, 47, base=44), fit_height(read, 42, base=44))
        merged(ws, r, 1, 2, tab, font=Font(name="Aptos", size=10, bold=True, color=NAVY),
               fill=PALE_FILL if i % 2 else WARM_FILL, align=Alignment(wrap_text=True, vertical="top"),
               height=row_height)
        merged(ws, r, 3, 4, answers, font=BODY_FONT, fill=PALE_FILL if i % 2 else WARM_FILL,
               align=Alignment(wrap_text=True, vertical="top"), height=row_height)
        merged(ws, r, 5, 8, read, font=SMALL_FONT, fill=PALE_FILL if i % 2 else WARM_FILL,
               align=Alignment(wrap_text=True, vertical="top"), height=row_height)

    note_row = map_start + 6
    entry_word = "entry" if len(events) == 1 else "entries"
    merged(ws, note_row, 1, 8,
           f"Data caveat: the activity log is a pilot snapshot, not a continuous crawl. The source contains "
           f"{len(events)} {entry_word}, {len(dated)} with dates, and {len(in_window)} dated entries in the current "
           f"{window_days}-day window. A blank week means no logged record; it does not prove that a brand stopped advertising.",
           font=MUTED_FONT, fill=PALE_FILL, align=Alignment(wrap_text=True, vertical="top"), height=48)

    widths = {"A": 14, "B": 38, "C": 38, "D": 9, "E": 8, "F": 9, "G": 9, "H": 16}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A4"
    ws.print_area = f"A1:H{note_row}"
    return ws


def activity_sheet(wb, brief, comps, roster, events, brands, brand, first, last):
    ws = wb.create_sheet("Past Activity Calendar")
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = TEAL
    n = len(brands)
    total_col = 2 + n
    signal_col = total_col + 1
    creative_col = total_col + 2
    source_col = total_col + 3
    last_col = source_col
    dated_in_window = [e for e in events if in_range(event_date(e), first, last)]

    merged(ws, 1, 1, last_col, f"Past Activity Calendar — {brand}", font=TITLE_FONT, fill=TITLE_FILL,
           align=Alignment(vertical="center"), height=36)
    merged(ws, 2, 1, last_col,
           f"Weekly and monthly view of logged activity. Each cell has 2–3 observations plus tags. "
           f"Focus window: {first:%d %b}–{last:%d %b %Y}. A — means no logged record, not inactivity.",
           font=SUBTITLE_FONT, fill=TITLE_FILL, align=Alignment(vertical="center", wrap_text=True), height=34)

    section(ws, 4, "Focus — weekly activity", last_col)
    merged(ws, 5, 1, last_col,
           "Counts of dated records. * = partial week at the edge of the focus window. "
           "A zero does not prove the brand stopped; it means no logged record.",
           font=MUTED_FONT, align=Alignment(wrap_text=True), height=24)
    header_row(ws, 6, ["Week", *brands, "Total"])
    ws.row_dimensions[6].height = 30

    week_start = first - timedelta(days=first.weekday())
    week_rows = []
    row = 7
    while week_start <= last:
        week_end = week_start + timedelta(days=6)
        count_start = max(week_start, first)
        count_end = min(week_end, last)
        partial = count_start != week_start or count_end != week_end
        counts = []
        for c, name in enumerate(brands, 2):
            recs = [e for e in events if clean(e.get("brand")) == name and event_date(e)
                    and count_start <= event_date(e) <= count_end]
            counts.append(len(recs))
            summary = safe_text(cell_summary(recs, name, brief, comps))
            cell = ws.cell(row=row, column=c, value=summary)
            cell.font = SMALL_FONT if recs else Font(name="Aptos", size=12, color=MUTED)
            cell.border = BORDER
            cell.alignment = Alignment(wrap_text=True, vertical="top",
                                       horizontal="left" if recs else "center")
            if recs:
                cell.fill = (GOLD_FILL if spend_tag(recs) == "Paid" else
                             MINT_FILL if spend_tag(recs) == "Organic" else BLUE_FILL)
        if count_start == count_end:
            label = f"{count_start:%d %b}" + ("*" if partial else "")
        else:
            label = f"{count_start:%d %b}–{count_end:%d %b}" + ("*" if partial else "")
        cell = ws.cell(row=row, column=1, value=label)
        cell.font = BODY_FONT
        cell.border = BORDER
        cell.alignment = Alignment(vertical="top")
        total = ws.cell(row=row, column=total_col, value=sum(counts))
        total.font = BODY_FONT
        total.border = BORDER
        total.alignment = Alignment(horizontal="center", vertical="center")
        height = 36
        for c in range(2, 2 + n):
            value = ws.cell(row=row, column=c).value
            if value and value != "—":
                height = max(height, fit_height(value, 30, base=64))
        ws.row_dimensions[row].height = min(180, height)
        week_rows.append(row)
        row += 1
        week_start += timedelta(days=7)

    total_row = row
    ws.cell(row=total_row, column=1, value="Total").font = Font(name="Aptos", size=10, bold=True, color=NAVY)
    ws.cell(row=total_row, column=1).fill = SOFT_FILL
    ws.cell(row=total_row, column=1).border = BORDER
    for c, name in enumerate(brands, 2):
        count = sum(1 for e in events if clean(e.get("brand")) == name and in_range(event_date(e), first, last))
        cell = ws.cell(row=total_row, column=c, value=count)
        cell.font = Font(name="Aptos", size=10, bold=True, color=NAVY)
        cell.fill = SOFT_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")
    cell = ws.cell(row=total_row, column=total_col, value=len(dated_in_window))
    cell.font = Font(name="Aptos", size=10, bold=True, color=NAVY)
    cell.fill = SOFT_FILL
    cell.border = BORDER
    cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[total_row].height = 24

    # Tag legend
    legend_row = total_row + 3
    section(ws, legend_row, "Tag set — one tag from each group keeps cells comparable", last_col, size=12)
    legend = [
        ("Spend", "Paid · Organic · Own site · Mixed"),
        ("Format", "Creator · Explainer · Static · Teaser · Other"),
        ("Purpose", "Launch · Launch follow-up · Always-on"),
        ("Product", "The product named in the brief or the competitor's matched product"),
    ]
    for i, (label, value) in enumerate(legend):
        r = legend_row + 1 + i
        ws.cell(row=r, column=1, value=label).font = Font(name="Aptos", size=9, bold=True, color=TEAL)
        merged(ws, r, 2, last_col, value, font=SMALL_FONT,
               fill=PALE_FILL if i % 2 == 0 else SOFT_FILL,
               align=Alignment(wrap_text=True, vertical="center"), height=22)

    # Monthly view
    month_start = legend_row + 7
    section(ws, month_start, "Monthly view — month by month, brand by brand", last_col)
    merged(ws, month_start + 1, 1, last_col,
           "Dated records by month. * = month clipped to the focus window. "
           "Same observations and tags as the weekly view; — means no logged record.",
           font=MUTED_FONT, align=Alignment(wrap_text=True), height=24)
    header_row(ws, month_start + 2, ["Month", *brands, "Total"])
    ws.row_dimensions[month_start + 2].height = 30

    month_cursor = date(first.year, first.month, 1)
    month_rows = []
    r = month_start + 3
    while month_cursor <= last:
        month_end = date(month_cursor.year, month_cursor.month,
                         __import__("calendar").monthrange(month_cursor.year, month_cursor.month)[1])
        count_start = max(month_cursor, first)
        count_end = min(month_end, last)
        partial = count_start != month_cursor or count_end != month_end
        counts = []
        for c, name in enumerate(brands, 2):
            recs = [e for e in events if clean(e.get("brand")) == name and event_date(e)
                    and count_start <= event_date(e) <= count_end]
            counts.append(len(recs))
            summary = safe_text(cell_summary(recs, name, brief, comps))
            cell = ws.cell(row=r, column=c, value=summary)
            cell.font = SMALL_FONT if recs else Font(name="Aptos", size=12, color=MUTED)
            cell.border = BORDER
            cell.alignment = Alignment(wrap_text=True, vertical="top",
                                       horizontal="left" if recs else "center")
            if recs:
                cell.fill = (GOLD_FILL if spend_tag(recs) == "Paid" else
                             MINT_FILL if spend_tag(recs) == "Organic" else BLUE_FILL)
        cell = ws.cell(row=r, column=1, value=f"{month_cursor:%B %Y}" + ("*" if partial else ""))
        cell.font = BODY_FONT
        cell.border = BORDER
        cell.alignment = Alignment(vertical="top")
        cell = ws.cell(row=r, column=total_col, value=sum(counts))
        cell.font = BODY_FONT
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")
        height = 36
        for c in range(2, 2 + n):
            value = ws.cell(row=r, column=c).value
            if value and value != "—":
                height = max(height, fit_height(value, 30, base=70))
        ws.row_dimensions[r].height = min(180, height)
        month_rows.append(r)
        month_cursor = (date(month_cursor.year + 1, 1, 1) if month_cursor.month == 12
                        else date(month_cursor.year, month_cursor.month + 1, 1))
        r += 1

    month_total = r
    ws.cell(row=month_total, column=1, value="Total").font = Font(name="Aptos", size=10, bold=True, color=NAVY)
    ws.cell(row=month_total, column=1).fill = SOFT_FILL
    ws.cell(row=month_total, column=1).border = BORDER
    for c, name in enumerate(brands, 2):
        cell = ws.cell(row=month_total, column=c,
                       value=sum(1 for e in events if clean(e.get("brand")) == name and event_date(e)
                                 and first <= event_date(e) <= last))
        cell.font = Font(name="Aptos", size=10, bold=True, color=NAVY)
        cell.fill = SOFT_FILL
        cell.border = BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")
    cell = ws.cell(row=month_total, column=total_col, value=len(dated_in_window))
    cell.font = Font(name="Aptos", size=10, bold=True, color=NAVY)
    cell.fill = SOFT_FILL
    cell.border = BORDER
    cell.alignment = Alignment(horizontal="center", vertical="center")

    # Creative focus
    creative_start = month_total + 3
    section(ws, creative_start, "Creative focus — every logged record", last_col)
    merged(ws, creative_start + 1, 1, last_col,
           "Source: the activity log. Sorted newest first. The Creative column links to the public source; "
           "historical anchors are labelled.",
           font=MUTED_FONT, align=Alignment(wrap_text=True), height=22)
    cf_headers = ["Date", "Brand", "Activity / creative", "Type", "Channel", "Paid / organic",
                  "Signal", "Creative", "Source"]
    for c, value in enumerate(cf_headers, 1):
        cell = ws.cell(row=creative_start + 2, column=c, value=value)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.border = BORDER
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[creative_start + 2].height = 30

    ordered = sorted(events, key=lambda e: (event_date(e) or date.min, clean(e.get("brand"))), reverse=True)
    for i, event in enumerate(ordered):
        row = creative_start + 3 + i
        day = event_date(event)
        values = [
            datetime.combine(day, time.min) if day else "Not dated",
            clean(event.get("brand")),
            clean(event.get("activity")),
            clean(event.get("type")),
            clean(event.get("channel")),
            clean(event.get("paid_or_organic")),
            clean(event.get("signal")) or "—",
            ", ".join(event.get("creative_ids") or []) or "—",
            "Open",
        ]
        body_row(ws, row, values,
                 height=max(36, fit_height(values[2], 30, base=36),
                            fit_height(values[6], 45, base=36)),
                 alt=(i % 2 == 1))
        if day:
            ws.cell(row=row, column=1).number_format = "dd mmm yyyy"
        ws.cell(row=row, column=2).font = Font(name="Aptos", size=9, bold=True, color=NAVY)
        link_cell = ws.cell(row=row, column=source_col)
        link_cell.hyperlink = event.get("source_url")
        link_cell.font = Font(name="Aptos", size=9, color="1D6286", underline="single")
        link_cell.alignment = Alignment(horizontal="center", vertical="center")
        if event.get("date_precision") != "day":
            for c in range(1, last_col + 1):
                ws.cell(row=row, column=c).fill = GOLD_FILL

    note_row = creative_start + 4 + len(ordered)
    merged(ws, note_row, 1, last_col,
           "Historical anchor: a last-seen or always-on start date outside the main activity window. "
           "It is shown for context and is not counted as new activity in the weekly or monthly grids.",
           font=MUTED_FONT, fill=PALE_FILL, align=Alignment(wrap_text=True, vertical="top"), height=34)

    widths = {1: 15}
    for c in range(2, 2 + n):
        widths[c] = 30
    widths[total_col] = 12
    widths[signal_col] = 45
    widths[creative_col] = 16
    widths[source_col] = 10
    for c, width in widths.items():
        ws.column_dimensions[get_column_letter(c)].width = width
    ws.freeze_panes = "A7"
    ws.print_area = f"A1:{get_column_letter(last_col)}{note_row}"
    return ws


def normalise_weeks(content, recommendations, brief):
    weeks = (content.get("ideas", {}) or {}).get("weeks", []) or []
    out = []
    for i, item in enumerate(weeks[:13]):
        out.append({
            "label": clean(item.get("label")) or f"W{i + 1}",
            "text": clean(item.get("text")) or "Review and refine the next move.",
            "phase": clean(item.get("phase")),
            "module": clean(item.get("module")),
            "format": clean(item.get("format")),
            "kpi": clean(item.get("kpi")),
            "gate": clean(item.get("gate")),
            "owner": clean(item.get("owner")),
            "status": clean(item.get("status")) or "Proposed",
        })
    per_phase = (4, 5, 4)
    if not out:
        out.append({
            "label": "W1", "text": "Baseline + audit: pull first-party metrics; audit current claims and creative.",
            "phase": "PROVE", "module": "—", "format": "Internal", "kpi": "Baseline CTR / CPA",
            "gate": "Baseline signed off", "owner": "Growth + research", "status": "Proposed",
        })
    while len(out) < 13:
        i = len(out)
        phase = "PROVE" if i < per_phase[0] else "SCALE" if i < sum(per_phase[:2]) else "COMPOUND"
        out.append({"label": f"W{i + 1}", "text": "Review and refine the next move.", "phase": phase,
                    "module": "", "format": "", "kpi": "", "gate": "", "owner": "", "status": "Proposed"})
    for i, item in enumerate(out):
        if not item["phase"]:
            item["phase"] = ("PROVE" if i < 4 else "SCALE" if i < 9 else "COMPOUND")
        item["phase"] = item["phase"].upper()
        if not item["module"] and recommendations and i > 0:
            slot = i - 1
            idx = min(slot * len(recommendations) // 12, len(recommendations) - 1)
            module = recommendations[idx]
            item["module"] = f"M{idx + 1}"
            item["format"] = item["format"] or clean(module.get("format"))
            item["kpi"] = item["kpi"] or "3-sec hold / CTR"
            item["gate"] = item["gate"] or "Keep, fix or kill"
            item["owner"] = item["owner"] or "Brand + growth"
            if slot % 3 == 0:
                item["text"] = f"Brief and build: {clean(module.get('title'))}"
            elif slot % 3 == 1:
                item["text"] = f"Shoot or design: {clean(module.get('title'))}"
            else:
                item["text"] = f"Launch and read: {clean(module.get('title'))}"
        item["format"] = item["format"] or "9:16 / 4:5"
        item["kpi"] = item["kpi"] or "3-sec hold / CTR"
        item["gate"] = item["gate"] or "Keep, fix or kill"
        item["owner"] = item["owner"] or "Brand + growth"
    return out


def module_rows(content, recommendations, weeks):
    modules = []
    for i, rec in enumerate(recommendations[:6], 1):
        mid = f"M{i}"
        used = [w["label"] for w in weeks if w["module"].startswith(mid)]
        modules.append({
            "id": mid,
            "name": clean(rec.get("title")) or f"Module {i}",
            "hook": clean(rec.get("hook")) or "Open on the product or the problem.",
            "proof": clean(rec.get("proof")) or "Proof needed: confirm with the brand.",
            "cta": clean(rec.get("cta")) or "Show and say the next step.",
            "best": f"{clean(rec.get('stage')) or 'Full funnel'} · {clean(rec.get('format')) or 'Creative'}",
            "weeks": ", ".join(used[:3]) + ("…" if len(used) > 3 else "") if used else "—",
            "evidence": ", ".join(rec.get("based_on") or []) or "Run evidence",
            "status": "Proposed",
        })
    return modules


def plan_sheet(wb, brief, comps, content, recommendations, brand):
    ws = wb.create_sheet("90-Day Plan")
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = WARM
    last_col = 9
    widths = {"A": 9, "B": 15, "C": 30, "D": 24, "E": 20, "F": 18, "G": 22, "H": 16, "I": 10}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    weeks = normalise_weeks(content, recommendations, brief)
    modules = module_rows(content, recommendations, weeks)

    merged(ws, 1, 1, last_col, f"90-Day Plan — {brand}", font=TITLE_FONT, fill=TITLE_FILL,
           align=Alignment(vertical="center"), height=36)
    merged(ws, 2, 1, last_col,
           "Suggested category plan for the reviewing brand. Built from the activity log, the authored report "
           "and the recommendations. Confirm claims, creator rights and first-party metrics before publishing.",
           font=SUBTITLE_FONT, fill=TITLE_FILL, align=Alignment(vertical="center", wrap_text=True), height=36)
    merged(ws, 3, 1, last_col,
           "Logic: reach is creator-led, the category is quiet, and launches fade. The plan bridges launch → proof → "
           "steady state, one new module live per week.",
           font=Font(name="Aptos", size=9, italic=True, color=MUTED),
           align=Alignment(wrap_text=True, vertical="center"), height=24)

    section(ws, 5, "Plan on a page — three phases, five modules, one scorecard", last_col)
    phases = []
    for name, label in (("PROVE", "Weeks 1–4"), ("SCALE", "Weeks 5–9"), ("COMPOUND", "Weeks 10–13")):
        assigned = [w for w in weeks if w["phase"] == name]
        moves = []
        for w in assigned:
            mid = w["module"][:2]
            rec = next((m for m in modules if m["id"] == mid), None)
            if rec and rec["name"] not in moves:
                moves.append(rec["name"])
        gate = assigned[-1]["gate"] if assigned else "Review signed off"
        phases.append({
            "name": name,
            "label": label,
            "objective": {
                "PROVE": "Set the baseline and ship the first proven pattern.",
                "SCALE": "Add proof and social proof; scale the winning cell.",
                "COMPOUND": "Own the differentiator and lock the operating rhythm.",
            }[name],
            "moves": " · ".join(moves[:3]) or "Baseline + audit · weekly scan",
            "gate": gate,
        })

    card_widths = [sum(widths[get_column_letter(c)] for c in range(1 + i * 3, 4 + i * 3))
                   for i in range(3)]
    height_objective = max(fit_height(p["objective"], w, base=38)
                           for p, w in zip(phases, card_widths))
    height_moves = max(fit_height("Moves: " + p["moves"], w, base=44)
                       for p, w in zip(phases, card_widths))
    height_gate = max(fit_height("Exit gate: " + p["gate"], w, base=36)
                      for p, w in zip(phases, card_widths))
    for i, phase in enumerate(phases):
        c1, c2 = 1 + i * 3, 3 + i * 3
        dark, light = PHASE_COLORS[phase["name"]]
        dark_fill = PatternFill("solid", fgColor=dark)
        light_fill = PatternFill("solid", fgColor=light)
        merged(ws, 6, c1, c2, f"PHASE {i + 1} · {phase['name']}", font=Font(name="Aptos", size=10, bold=True, color="FFFFFF"),
               fill=dark_fill, align=Alignment(vertical="center"), height=24)
        merged(ws, 7, c1, c2, phase["label"], font=Font(name="Aptos", size=11, bold=True, color=NAVY),
               fill=light_fill, align=Alignment(vertical="center"), height=22)
        merged(ws, 8, c1, c2, phase["objective"], font=SMALL_FONT, fill=light_fill,
               align=Alignment(wrap_text=True, vertical="top"), height=height_objective)
        merged(ws, 9, c1, c2, "Moves: " + phase["moves"], font=SMALL_FONT, fill=light_fill,
               align=Alignment(wrap_text=True, vertical="top"), height=height_moves)
        merged(ws, 10, c1, c2, "Exit gate: " + phase["gate"], font=Font(name="Aptos", size=9, italic=True, color=NAVY),
               fill=light_fill, align=Alignment(wrap_text=True, vertical="top"), height=height_gate)

    # Cadence
    section(ws, 12, "Operating cadence — the weekly component", last_col)
    header_row(ws, 13, ["Day", "Focus", "What happens", "Output", "Owner", "Time", "Cadence rule"])
    merged(ws, 13, 7, 9, "Cadence rule", font=HEADER_FONT, fill=HEADER_FILL,
           align=Alignment(vertical="center"), height=28)
    cadence = [
        ("Mon", "Scan", "Ad library, competitor posts and comments; update the activity log.", "3 signals + 1 action", "Research", "30 min"),
        ("Tue", "Brief", "One-page brief: hook, proof, CTA, module and owner.", "Approved brief", "Brand + research", "45 min"),
        ("Wed", "Make", "Shoot or design one module; first frame first.", "Draft asset", "Creator + design", "2–4 h"),
        ("Thu", "QA", "Claims, captions, CTA, first frame and rights.", "Signed-off asset", "Brand + legal", "30 min"),
        ("Fri", "Launch + read", "Ship, then read 3-sec hold, CTR and CPA.", "Live + readout", "Growth", "30 min"),
    ]
    for i, values in enumerate(cadence):
        r = 14 + i
        body_row(ws, r, values, height=max(32, fit_height(values[2], 30, base=32)),
                 alt=(i % 2 == 1))
        ws.cell(row=r, column=1).font = Font(name="Aptos", size=9, bold=True, color=TEAL)
        ws.cell(row=r, column=2).font = Font(name="Aptos", size=9, bold=True, color=NAVY)
    merged_block(ws, 14, 18, 7, 9,
                 "One new module live per week.\nNo more than two new assets in flight.\nFriday's read decides keep, fix or kill.\n"
                 "Every asset needs a named action, shown and spoken.",
                 font=SMALL_FONT, fill=SOFT_FILL, align=Alignment(wrap_text=True, vertical="center"))

    # Sprint
    section(ws, 20, "13-week sprint — one deliverable per week", last_col)
    header_row(ws, 21, ["Week", "Phase", "Deliverable", "Module", "Format + channel", "KPI", "Gate", "Owner", "Status"])
    for i, week in enumerate(weeks):
        r = 22 + i
        values = [week["label"], week["phase"].title(), week["text"], week["module"], week["format"],
                  week["kpi"], week["gate"], week["owner"], week["status"]]
        body_row(ws, r, values, height=fit_height(week["text"], 30, base=40), alt=(i % 2 == 1))
        ws.cell(row=r, column=1).font = Font(name="Aptos", size=9, bold=True, color=NAVY)
        ws.cell(row=r, column=2).font = Font(name="Aptos", size=9, bold=True,
                                             color={"PROVE": TEAL, "SCALE": WARM, "COMPOUND": GREEN}.get(week["phase"], NAVY))
        mid = week["module"][:2]
        if mid in MODULE_FILL:
            ws.cell(row=r, column=4).fill = MODULE_FILL[mid]
            ws.cell(row=r, column=4).font = Font(name="Aptos", size=9, bold=True, color=NAVY)
        ws.cell(row=r, column=4).alignment = Alignment(horizontal="center", vertical="top")
        ws.cell(row=r, column=9).alignment = Alignment(horizontal="center", vertical="top")

    # Module library
    section(ws, 36, "Creative component library — reusable modules", last_col)
    merged(ws, 37, 1, last_col,
           "Product names and prices are examples from this run; substitute the reviewing brand's hero SKU where needed. "
           "Evidence codes refer to the report's creative ids.",
           font=MUTED_FONT, align=Alignment(wrap_text=True), height=24)
    header_row(ws, 38, ["Module", "Name", "Hook at 0 s", "Proof", "CTA", "Best use", "Weeks", "Evidence", "Status"])
    for i, module in enumerate(modules):
        r = 39 + i
        values = [module["id"], module["name"], module["hook"], module["proof"], module["cta"],
                  module["best"], module["weeks"], module["evidence"], module["status"]]
        body_row(ws, r, values,
                 height=max(52, fit_height(module["hook"], 30, base=52),
                            fit_height(module["proof"], 24, base=52),
                            fit_height(module["cta"], 20, base=52)),
                 alt=(i % 2 == 1))
        ws.cell(row=r, column=1).font = Font(name="Aptos", size=9, bold=True, color=NAVY)
        ws.cell(row=r, column=1).fill = MODULE_FILL.get(module["id"], PALE_FILL)
        ws.cell(row=r, column=2).font = Font(name="Aptos", size=9, bold=True, color=TEAL)
        ws.cell(row=r, column=9).alignment = Alignment(horizontal="center", vertical="top")

    # Scorecard
    score_start = 39 + len(modules) + 2
    section(ws, score_start, "Measurement scorecard — baseline, target, guardrail", last_col)
    header_row(ws, score_start + 1, ["Metric", "", "How to read it", "Baseline (W1)", "90-day target",
                                     "Guardrail", "Source", "Owner · cadence", ""])
    merged(ws, score_start + 1, 1, 2, "Metric", font=HEADER_FONT, fill=HEADER_FILL,
           align=Alignment(vertical="center"), height=28)
    merged(ws, score_start + 1, 8, 9, "Owner · cadence", font=HEADER_FONT, fill=HEADER_FILL,
           align=Alignment(vertical="center"), height=28)
    primary = clean(brief.get("success_metric"))
    if not primary or primary.lower().startswith("not provided"):
        primary = "Incremental orders"
    metrics = [
        (primary, f"{primary} from the plan vs a holdout or geo test.", "Agree in W1",
         "Positive and repeatable", "No causality claim without a test", "First-party + geo test", "Growth · final"),
        ("Product-page CTR", "PDP clicks ÷ impressions.", "Set in W1", "+15% vs baseline",
         "No clickbait hook", "Ads + analytics", "Growth · weekly"),
        ("3-sec hold", "Share who watch past 3 s.", "Set in W1", "+10% vs baseline",
         "Do not buy cheap holds", "Platform", "Creative · weekly"),
        ("CPA / CPO", "Blended cost per order.", "Set in W1", "≤ baseline",
         "Do not scale a losing cell", "Ads + store", "Growth · weekly"),
        ("Brand search", "Branded search volume.", "Set in W1", "Stable or up",
         "No competitor conquesting", "Search trends", "Brand · monthly"),
        ("Share of activity", "Logged competitor records vs total.", f"{len(weeks)} logged weeks", "Weekly log complete",
         "Missing ≠ inactivity", "Activity log", "Research · weekly"),
    ]
    for i, values in enumerate(metrics):
        r = score_start + 2 + i
        row_height = max(36, fit_height(values[0], 24, base=36),
                         fit_height(values[1], 30, base=36),
                         fit_height(values[4], 18, base=36),
                         fit_height(values[6], 17, base=36))
        body_row(ws, r, [values[0], "", *values[1:], ""], height=row_height, alt=(i % 2 == 1))
        merged(ws, r, 1, 2, values[0], font=Font(name="Aptos", size=9, bold=True, color=NAVY),
               fill=PALE_FILL if i % 2 else PatternFill(fill_type=None),
               align=Alignment(wrap_text=True, vertical="top"), height=row_height)
        merged(ws, r, 8, 9, values[-1], font=BODY_FONT,
               fill=PALE_FILL if i % 2 else PatternFill(fill_type=None),
               align=Alignment(wrap_text=True, vertical="top"), height=row_height)

    # Triggers
    trigger_start = score_start + 2 + len(metrics) + 2
    section(ws, trigger_start, "Trigger watch — what changes the plan", last_col)
    header_row(ws, trigger_start + 1, ["Brand", "", "Signal to watch", "Why it matters",
                                       "Response if it fires", "", "Owner", "Cadence", ""])
    merged(ws, trigger_start + 1, 1, 2, "Brand", font=HEADER_FONT, fill=HEADER_FILL,
           align=Alignment(vertical="center"), height=28)
    merged(ws, trigger_start + 1, 5, 6, "Response if it fires", font=HEADER_FONT, fill=HEADER_FILL,
           align=Alignment(vertical="center"), height=28)
    merged(ws, trigger_start + 1, 8, 9, "Cadence", font=HEADER_FONT, fill=HEADER_FILL,
           align=Alignment(vertical="center"), height=28)
    notes = brand_notes(content)
    for i, comp in enumerate(comps.get("competitors", [])[:5]):
        r = trigger_start + 2 + i
        note = notes.get(comp["name"], {})
        repeats = [clean(x) for x in (note.get("repeats") or []) if clean(x)]
        signal = repeats[0] if repeats else "New launch, paid burst or creator collaboration"
        why = clean(note.get("strategy")) or "Their current pattern is visible in the sample."
        response = "Check placement and offer; protect branded search and product-page conversion."
        row_height = max(40, fit_height(signal, 30, base=40),
                         fit_height(short(why, 100), 24, base=40),
                         fit_height(response, 38, base=40))
        body_row(ws, r, [comp["name"], "", signal, short(why, 100), response, "", "Growth", "Weekly", ""],
                 height=row_height, alt=(i % 2 == 1))
        merged(ws, r, 1, 2, comp["name"], font=Font(name="Aptos", size=9, bold=True, color=NAVY),
               fill=PALE_FILL if i % 2 else PatternFill(fill_type=None),
               align=Alignment(wrap_text=True, vertical="top"), height=row_height)
        merged(ws, r, 5, 6, response, font=BODY_FONT,
               fill=PALE_FILL if i % 2 else PatternFill(fill_type=None),
               align=Alignment(wrap_text=True, vertical="top"), height=row_height)
        merged(ws, r, 8, 9, "Weekly", font=BODY_FONT,
               fill=PALE_FILL if i % 2 else PatternFill(fill_type=None),
               align=Alignment(wrap_text=True, vertical="top"), height=row_height)

    guard_row = trigger_start + 2 + min(5, len(comps.get("competitors", []))) + 2
    section(ws, guard_row, "Guardrails — do not ship without these", last_col)
    constraints = [clean(x) for x in (brief.get("constraints") or []) if clean(x)]
    guard = ("Do not copy competitor IP; do not use a gap as proof of inactivity; do not ship an unverified claim; "
             "do not scale a losing cell; do not publish a rating without a source.")
    if constraints:
        guard += " Brief constraints: " + "; ".join(constraints[:3]) + "."
    merged(ws, guard_row + 1, 1, last_col, guard, font=Font(name="Aptos", size=9, bold=True, color="6B4A00"),
           fill=AMBER_FILL, align=Alignment(wrap_text=True, vertical="center"), height=44)

    ws.freeze_panes = "A3"
    ws.print_area = f"A1:I{guard_row + 1}"
    return ws


def build(run, overwrite=False):
    run = Path(run)
    if not is_tracked(run):
        raise ValueError("workbook_build is for tracked runs; use calendar_build for legacy runs")
    output = run / "activity_calendar.xlsx"
    if output.exists() and not overwrite:
        raise FileExistsError(f"{output} already exists; pass --overwrite to replace a generated workbook")

    roster, _mode, brands, brand, first, last = checked_roster(run)
    brief = load(run, "brief.json")
    comps = load(run, "competitors.json")
    content = load(run, "report_content.json")
    recommendations = load(run, "recommendations.json").get("recommendations", [])
    stats = load(run, "stats.json") if (run / "stats.json").is_file() else {}
    creatives = (load(run, "creatives.json").get("creatives", [])
                 if (run / "creatives.json").is_file() else [])
    events = roster["activities"]
    snapshot_brands = [brand, *[c["name"] for c in comps["competitors"]]]

    wb = Workbook()
    wb.properties.title = f"{brand} — competitor activity review"
    wb.properties.subject = "Sourced observations, not measured ad performance"
    summary_sheet(wb, run, brief, comps, roster, content, stats, creatives, events,
                  snapshot_brands, brand, first, last)
    activity_sheet(wb, brief, comps, roster, events, brands, brand, first, last)
    plan_sheet(wb, brief, comps, content, recommendations, brand)
    wb.active = 0

    tmp = run / "activity_calendar.xlsx.tmp"
    try:
        wb.save(tmp)
        tmp.replace(output)
    finally:
        tmp.unlink(missing_ok=True)
    return output


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--overwrite"):
        sys.exit(__doc__)
    try:
        print(build(sys.argv[1], overwrite="--overwrite" in sys.argv))
    except (FileNotFoundError, FileExistsError, ValueError, KeyError) as exc:
        sys.exit(f"Workbook not written: {exc}")
