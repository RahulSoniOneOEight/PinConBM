"""Build a sourced, formula-free competitor activity calendar.

    python tools/calendar_build.py runs/<name>
    python tools/calendar_build.py runs/<name> --overwrite

Requires a human-reviewed roster.json (schemas/roster.schema.json) and
competitors.json. A missing, ambiguous or unsourced date is never assigned
to an exact week. This tool never copies data from the sample workbook.
"""

import calendar
import json
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins

from validate import schema_errors


NAVY = "152B3C"
BLUE = "1D6286"
PALE_BLUE = "EAF3F8"
PALE_GOLD = "FFF4DB"
PALE_GREEN = "EAF4EF"
PALE_GREY = "F1F4F6"
INK = "243746"
MUTED = "526979"
RULE = "DAE4EA"
WHITE = "FFFFFF"
DATE_FORMAT = "dd mmm yyyy"
PAID = "\u25cf"      # ●
ORGANIC = "\u25cb"   # ○
OWN_SITE = "\u25c7"  # ◇


def text(value):
    """Prevent spreadsheet formula injection from untrusted public copy."""
    value = str(value or "")
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def parse_date(value):
    return date.fromisoformat(value) if value else None


def monday(day):
    return day - timedelta(days=day.weekday())


def weeks(first, last):
    day = monday(first)
    while day <= last:
        yield day
        day += timedelta(days=7)


def checked_roster(run):
    """Validate all input before opening an output file."""
    run = Path(run)
    roster = json.loads((run / "roster.json").read_text(encoding="utf-8"))
    errors = schema_errors(roster, "roster")
    if errors:
        raise ValueError("roster.json: " + "; ".join(errors))
    first, last = parse_date(roster["period_start"]), parse_date(roster["period_end"])
    if first > last:
        raise ValueError("roster period_start must not exceed period_end")
    comp = json.loads((run / "competitors.json").read_text(encoding="utf-8"))
    if comp.get("approved_by_user") is False:
        raise ValueError("competitors.json is waiting for user approval")
    brief = json.loads((run / "brief.json").read_text(encoding="utf-8"))
    mode = brief.get("mode", "benchmark")
    if mode not in ("benchmark", "partial", "launch"):
        raise ValueError(f"unknown report mode: {mode!r}")
    if brief.get("scope_date") and brief.get("time_window_days"):
        expected_end = parse_date(brief["scope_date"])
        expected_start = expected_end - timedelta(days=brief["time_window_days"] - 1)
        if (first, last) != (expected_start, expected_end):
            raise ValueError("roster period differs from brief scope_date/time_window_days")
    rivals = [c["name"] for c in comp["competitors"]]
    brand = comp["brand"]["name"]
    if len(rivals) != len(set(rivals)) or brand in rivals:
        raise ValueError("competitor and brand names must be unique")
    brands = rivals if mode == "launch" else [brand, *rivals]
    known = None
    if (run / "creatives.json").exists():
        known = {c["id"] for c in json.loads((run / "creatives.json").read_text(encoding="utf-8"))["creatives"]}
    seen = set()
    for i, event in enumerate(roster["activities"], 1):
        name = event["brand"]
        if name not in brands:
            raise ValueError(f"activity {i}: brand {name!r} is not in this track's approved scope")
        url = event["source_url"]
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc or any(x in url for x in "\r\n\t"):
            raise ValueError(f"activity {i}: invalid public source URL")
        if parsed.username or parsed.password or any(
            key.lower() in {"access_token", "token", "api_key", "key", "password", "secret"}
            for key, _ in parse_qsl(parsed.query)
        ):
            raise ValueError(f"activity {i}: source URL contains possible credentials")
        if known is not None and set(event.get("creative_ids", [])) - known:
            raise ValueError(f"activity {i}: unknown creative ID")
        signature = (name, url, event["activity"], event["start_date"])
        if signature in seen:
            raise ValueError(f"activity {i}: duplicate roster activity")
        seen.add(signature)
        precision = event["date_precision"]
        start, end = parse_date(event["start_date"]), parse_date(event["end_date"])
        if precision == "unknown":
            if start or end or event["ongoing"]:
                raise ValueError(f"activity {i}: unknown date cannot claim a range or ongoing status")
        else:
            if start is None:
                raise ValueError(f"activity {i}: {precision} precision needs start_date")
            if start > last:
                raise ValueError(f"activity {i}: start_date is after the roster window")
            if end and end < start:
                raise ValueError(f"activity {i}: end_date precedes start_date")
            if event["ongoing"] and end:
                raise ValueError(f"activity {i}: ongoing event cannot have end_date")
            if precision == "month":
                if start.day != 1 or (end and end.day != calendar.monthrange(end.year, end.month)[1]):
                    raise ValueError(f"activity {i}: month precision needs first/last day of month boundaries")
                if event["ongoing"]:
                    raise ValueError(f"activity {i}: month-only date cannot prove ongoing activity")
    return roster, mode, brands, brand, first, last


def cell(sheet, row, col, value, *, bold=False, fill=None, color=INK, size=10, wrap=False):
    c = sheet.cell(row, col, value)
    c.font = Font(name="Aptos", size=size, color=color, bold=bold)
    c.fill = PatternFill("solid", fgColor=fill or WHITE)
    c.alignment = Alignment(vertical="center", wrap_text=wrap, indent=1 if col > 1 else 0)
    c.border = Border(bottom=Side(style="hair", color=RULE))
    return c


def band(sheet, row, end_col, title, *, fill=NAVY, size=15):
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=end_col)
    c = cell(sheet, row, 1, title, bold=True, fill=fill, color=WHITE, size=size, wrap=True)
    sheet.row_dimensions[row].height = 38 if size > 11 else 32
    return c


def configure(sheet, last_col, last_row, header_rows):
    sheet.sheet_view.showGridLines = False
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.page_margins = PageMargins(left=.25, right=.25, top=.45, bottom=.45, header=.15, footer=.15)
    sheet.print_options.horizontalCentered = True
    sheet.print_title_rows = header_rows
    sheet.print_area = f"A1:{get_column_letter(last_col)}{last_row}"
    sheet.oddFooter.center.text = "PinCon | Activity calendar | Page &P of &N"


def guide(wb, roster, mode, brands, brand, first, last):
    ws = wb.active
    ws.title = "Guide"
    ws.column_dimensions["A"].width = 25
    ws.column_dimensions["B"].width = 44
    ws.column_dimensions["C"].width = 20
    ws.column_dimensions["D"].width = 19
    ws.column_dimensions["E"].width = 19
    band(ws, 1, 5, "Competitor activity | reading guide")
    ws.merge_cells("A2:E2")
    brand_label = "brand" if len(brands) == 1 else "brands"
    cell(ws, 2, 1, f"{first:%d %b %Y} - {last:%d %b %Y} | {mode.capitalize()} | {len(brands)} {brand_label}",
         fill=PALE_BLUE, color=BLUE, bold=True)
    ws.row_dimensions[2].height = 30
    dated = [x for x in roster["activities"] if x["date_precision"] == "day"]
    broad = [x for x in roster["activities"] if x["date_precision"] != "day"]
    lines = [
        ("Scope", ", ".join(brands)),
        ("Recorded activities", str(len(roster["activities"]))),
        ("Broad / unknown dates", str(len(broad)) + " - activity log only; not assigned to a week"),
        ("Read the calendar", "A week contains recorded starts and exact finite ranges, not all market activity."),
        ("Always-on", "Continuous activity is shown separately; it is not a new launch every week."),
        ("Symbols", f"{PAID} Paid    {ORGANIC} Organic    {OWN_SITE} Own site"),
        ("Source and basis", "Every log row has a public source link and date basis; check those before acting."),
        ("Coverage limit", "No recorded activity does not prove a competitor ran no ads or posts."),
        ("Performance", "Public views, likes and days running are not spend, reach or sales."),
    ]
    if mode == "partial":
        lines.append(("Brand history", f"{brand} rows in the log are marked as brand material."))
    if mode == "launch":
        starts = Counter(monday(parse_date(e["start_date"])) for e in dated
                         if first <= parse_date(e["start_date"]) <= last)
        all_weeks = list(weeks(first, last))
        if starts and all_weeks:
            low, high = min(starts.get(w, 0) for w in all_weeks), max(starts.get(w, 0) for w in all_weeks)
            def dates_with_count(count):
                matches = [w for w in all_weeks if starts.get(w, 0) == count]
                shown = ", ".join(f"{w:%d %b}" for w in matches[:3])
                return shown + (f" (+{len(matches) - 3} more on Calendar)" if len(matches) > 3 else "")
            lines.append(("Launch window", f"Fewest recorded starts ({low}): {dates_with_count(low)}. "
                          f"Most ({high}): {dates_with_count(high)}."))
        else:
            lines.append(("Launch window", "Not enough dated activity to identify quieter observed weeks."))
        lines.append(("Launch caution", "Observed starts only; check festival calendars and paid budgets separately."))
    band(ws, 4, 5, "How to read this workbook", size=11)
    for row, (label, desc) in enumerate(lines, 5):
        cell(ws, row, 1, label, bold=True, fill=PALE_GREY)
        ws.merge_cells(start_row=row, start_column=2, end_row=row, end_column=5)
        cell(ws, row, 2, desc, wrap=True)
        ws.row_dimensions[row].height = max(31, 15 * (1 + len(desc) // 90) + 12)
    last_row = len(lines) + 4
    configure(ws, 5, last_row, "1:4")
    ws.freeze_panes = "B5"
    return ws


def weekly_calendar(wb, roster, brands, first, last):
    ws = wb.create_sheet("Calendar")
    end_col = len(brands) + 1
    band(ws, 1, end_col, "Competitor activity | weekly view")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=end_col)
    cell(ws, 2, 1, f"Monday start | {first:%d %b %Y} - {last:%d %b %Y} | Sources and date basis on Activity log",
         fill=PALE_BLUE, color=BLUE, bold=True)
    ws.row_dimensions[2].height = 28
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=end_col)
    cell(ws, 3, 1, "A blank week means no recorded, precisely dated activity - not proof of inactivity.",
         fill=PALE_GOLD, color=INK)
    ws.row_dimensions[3].height = 29
    always = [e for e in roster["activities"] if e["ongoing"] and parse_date(e["start_date"]) <= last]
    ws.merge_cells(start_row=4, start_column=1, end_row=4, end_column=end_col)
    count_by_brand = Counter(e["brand"] for e in always)
    summary = ", ".join(f"{name} {count_by_brand[name]}" for name in brands if count_by_brand[name])
    activity_label = "activity" if len(always) == 1 else "activities"
    cell(ws, 4, 1, f"ALWAYS ON (reported): {len(always)} {activity_label}"
         + (f" ({summary})" if summary else "") + " | See Activity log for sources.",
         fill=PALE_GREEN, color=INK, wrap=True)
    ws.row_dimensions[4].height = 45
    cell(ws, 6, 1, "Week of (Mon)", fill=NAVY, color=WHITE, bold=True)
    for col, brand in enumerate(brands, 2):
        cell(ws, 6, col, text(brand), fill=NAVY, color=WHITE, bold=True)
        ws.column_dimensions[get_column_letter(col)].width = 42
    ws.column_dimensions["A"].width = 20
    events = roster["activities"]
    for row, week in enumerate(weeks(first, last), 7):
        end = week + timedelta(days=6)
        c = cell(ws, row, 1, datetime.combine(week, datetime.min.time()),
                 bold=True, fill=PALE_GREY if row % 2 else WHITE)
        c.number_format = DATE_FORMAT
        height = 34
        for col, brand in enumerate(brands, 2):
            selected = []
            for event in events:
                if event["brand"] != brand or event["date_precision"] != "day":
                    continue
                start = parse_date(event["start_date"])
                if event["ongoing"]:
                    if week <= start <= end:  # start, never repeat every week
                        selected.append((event, False))
                elif start <= end and (parse_date(event["end_date"]) or start) >= week:
                    selected.append((event, start < week))
            if selected:
                visible = selected[:6]
                lines = []
                for event, continued in visible:
                    mark = {"Paid": PAID, "Organic": ORGANIC, "Own site": OWN_SITE}[event["paid_or_organic"]]
                    lines.append(f"{mark} {text(event['activity'])}" + (" (continues)" if continued else ""))
                if len(selected) > len(visible):
                    lines.append(f"+{len(selected) - len(visible)} more; see Activity log")
                palette = {e["paid_or_organic"] for e, _ in selected}
                fill = (PALE_GOLD if palette == {"Paid"} else
                        PALE_GREEN if palette == {"Organic"} else PALE_BLUE)
                cell(ws, row, col, "\n".join(lines), fill=fill, wrap=True)
                height = max(height, min(350, 18 * sum(1 + len(line) // 30 for line in lines) + 12))
            else:
                cell(ws, row, col, "", fill=PALE_GREY if row % 2 else WHITE)
        ws.row_dimensions[row].height = height
    last_row = max(ws.max_row, 7)
    ws.freeze_panes = "B7"
    configure(ws, end_col, last_row, "1:6")
    return ws


def activity_log(wb, roster, mode, brand):
    ws = wb.create_sheet("Activity log")
    headers = [
        "Start / observed", "End", "Precision", "Brand", "Activity",
        "Type", "Channel", "Paid / organic", "Public signal",
        "Creative IDs", "Date basis", "Source", "Source URL", "Note",
    ]
    band(ws, 1, len(headers), "Activity log | sourced observations")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headers))
    cell(ws, 2, 1, "Day, month and unknown precision stay distinct. 'Last seen' is an observation, not proof of inactivity.",
         fill=PALE_BLUE, bold=True, color=BLUE)
    ws.row_dimensions[2].height = 28
    for col, header in enumerate(headers, 1):
        cell(ws, 4, col, header, fill=NAVY, color=WHITE, bold=True)
    widths = [20, 19, 16, 20, 55, 22, 22, 18, 28, 24, 28, 16, 48, 38]
    for col, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(col)].width = width
    for row, event in enumerate(roster["activities"], 5):
        start = parse_date(event["start_date"])
        end = parse_date(event["end_date"])
        values = [
            datetime.combine(start, datetime.min.time()) if start else "Date not recorded",
            "Ongoing" if event["ongoing"] else (datetime.combine(end, datetime.min.time()) if end else ""),
            event["date_precision"].capitalize(),
            event["brand"] + (" (brand)" if mode == "partial" and event["brand"] == brand else ""),
            event["activity"], event["type"], event["channel"], event["paid_or_organic"],
            event.get("signal", ""), ", ".join(event.get("creative_ids", [])),
            event["date_basis"], "Open source", event["source_url"], event.get("note", ""),
        ]
        base_fill = PALE_GREY if row % 2 == 0 else WHITE
        if event["date_precision"] != "day":
            base_fill = PALE_GOLD
        for col, val in enumerate(values, 1):
            value = text(val) if isinstance(val, str) and col != 12 else val
            c = cell(ws, row, col, value, wrap=col in (5, 9, 11, 13, 14),
                     fill=PALE_GREEN if col == 4 and "(brand)" in str(val) else base_fill)
            if col in (1, 2) and isinstance(value, datetime):
                c.number_format = DATE_FORMAT
        link = ws.cell(row, 12)
        link.hyperlink = event["source_url"]
        link.font = Font(name="Aptos", size=10, color=BLUE, underline="single")
        ws.row_dimensions[row].height = min(360, max(42, 16 * (1 + max(
            len(str(event.get("activity", ""))) // 52,
            len(str(event.get("signal", ""))) // 26,
            len(str(event.get("note", ""))) // 36,
        )) + 16))
    last_row = max(5, ws.max_row)
    ws.auto_filter.ref = f"A4:N{last_row}"
    ws.freeze_panes = "E5"
    configure(ws, len(headers), last_row, "1:4")
    ws.page_setup.fitToWidth = 2  # 14 source-rich columns are too small on one printed page.
    ws.print_title_cols = "A:D"
    return ws


def build(run, overwrite=False):
    run = Path(run)
    roster, mode, brands, brand, first, last = checked_roster(run)
    output = run / "activity_calendar.xlsx"
    if output.exists() and not overwrite:
        raise FileExistsError(f"{output} already exists; pass --overwrite to replace a generated calendar")
    wb = Workbook()
    wb.properties.title = "Competitor activity calendar"
    wb.properties.subject = "Sourced observations, not measured ad performance"
    guide(wb, roster, mode, brands, brand, first, last)
    weekly_calendar(wb, roster, brands, first, last)
    activity_log(wb, roster, mode, brand)
    wb.active = 1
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
        sys.exit(f"Calendar not written: {exc}")
