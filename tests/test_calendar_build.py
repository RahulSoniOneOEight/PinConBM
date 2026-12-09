import json
import sys
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from calendar_build import build, checked_roster, text  # noqa: E402


def event(brand, name, start, end=None, *, precision="day", ongoing=False, source="event"):
    return {
        "brand": brand, "activity": name, "type": "Paid burst",
        "channel": "Meta Feed", "paid_or_organic": "Paid",
        "signal": "3 versions", "creative_ids": [],
        "date_precision": precision, "start_date": start, "end_date": end,
        "ongoing": ongoing, "date_basis": "Ad Library start date",
        "source_url": f"https://example.com/{source}",
    }


def write_inputs(folder, mode="launch", events=None):
    (folder / "brief.json").write_text(json.dumps({"mode": mode}), encoding="utf-8")
    (folder / "competitors.json").write_text(
        json.dumps({"brand": {"name": "Our brand"},
                    "competitors": [{"name": "Rival"}]}), encoding="utf-8")
    (folder / "roster.json").write_text(
        json.dumps({"period_start": "2026-11-16", "period_end": "2026-11-30",
                    "activities": events or []}), encoding="utf-8")


def test_calendar_places_exact_range_in_both_weeks_without_repeating_ongoing(tmp_path):
    write_inputs(tmp_path, events=[
        event("Rival", "Weekend paid burst", "2026-11-20", "2026-11-23"),
        event("Rival", "Always-on campaign", "2025-12-19", ongoing=True, source="ongoing"),
        event("Rival", "Month-only launch", "2026-11-01", "2026-11-30",
              precision="month", source="month"),
        event("Rival", "Film, date not captured", None, precision="unknown", source="unknown"),
    ])
    out = build(tmp_path)
    book = load_workbook(out, data_only=False)
    assert book.sheetnames == ["Guide", "Calendar", "Activity log"]
    cal = book["Calendar"]
    assert cal["B7"].value == "\u25cf Weekend paid burst"
    assert cal["B8"].value == "\u25cf Weekend paid burst (continues)"
    assert cal["B9"].value is None
    assert "ALWAYS ON (reported): 1 activity" in cal["A4"].value
    assert "Always-on campaign" not in cal["B7"].value
    assert cal["A7"].value == datetime(2026, 11, 16)
    assert cal.freeze_panes == "B7"
    log = book["Activity log"]
    assert log["A8"].value == "Date not recorded"
    assert log["C7"].value == "Month"
    assert log["E6"].value == "Always-on campaign"
    assert log["L5"].hyperlink.target == "https://example.com/event"
    assert log.freeze_panes == "E5"
    assert log.auto_filter.ref == "A4:N8"
    assert log.page_setup.fitToWidth == 2
    assert log.print_title_cols == "$A:$D"
    assert cal.page_setup.orientation == "landscape"
    assert all(c.data_type != "f" for sh in book for row in sh for c in row)
    assert cal["A1"].font.bold and cal["B6"].fill.fgColor.rgb.endswith("152B3C")


def test_launch_has_market_only_and_observed_week_caveat(tmp_path):
    write_inputs(tmp_path, events=[event("Rival", "Launch", "2026-11-20")])
    book = load_workbook(build(tmp_path))
    assert book["Calendar"]["B6"].value == "Rival"
    assert book["Calendar"]["C6"].value is None
    guide = " ".join(str(c.value or "") for row in book["Guide"] for c in row)
    assert "Fewest recorded starts" in guide
    assert "does not prove" in guide.lower()


def test_partial_marks_own_brand(tmp_path):
    write_inputs(tmp_path, "partial", [event("Our brand", "Brand post", "2026-11-20")])
    book = load_workbook(build(tmp_path))
    assert book["Calendar"]["B6"].value == "Our brand"
    assert book["Activity log"]["D5"].value == "Our brand (brand)"
    assert "Brand post" in book["Calendar"]["B7"].value


@pytest.mark.parametrize("bad,match", [
    (event("Other", "Wrong brand", "2026-11-20"), "approved scope"),
    (event("Rival", "Unknown day", None), "needs start_date"),
    (event("Rival", "Backwards", "2026-11-22", "2026-11-20"), "precedes"),
    (event("Rival", "Month ambiguity", "2026-11-16", precision="month"), "month precision"),
    (event("Rival", "Unknown with range", None, "2026-11-20", precision="unknown"), "cannot claim"),
    (event("Rival", "No proof", "2026-11-20", source="source"), "unused"),
])
def test_roster_validation(tmp_path, bad, match):
    if match == "unused":
        bad["source_url"] = "file:///local/no-proof"
        match = "does not match"
    write_inputs(tmp_path, events=[bad])
    with pytest.raises(ValueError, match=match):
        checked_roster(tmp_path)
    assert not (tmp_path / "activity_calendar.xlsx").exists()


def test_unknown_creative_id_and_no_implicit_overwrite(tmp_path):
    e = event("Rival", "Ad", "2026-11-20")
    e["creative_ids"] = ["C1-99"]
    write_inputs(tmp_path, events=[e])
    (tmp_path / "creatives.json").write_text(json.dumps({"creatives": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="unknown creative ID"):
        build(tmp_path)
    e["creative_ids"] = []
    write_inputs(tmp_path, events=[e])
    first = build(tmp_path)
    with pytest.raises(FileExistsError):
        build(tmp_path)
    assert first.exists()
    assert build(tmp_path, overwrite=True) == first


def test_untrusted_copy_cannot_become_a_formula(tmp_path):
    e = event("Rival", "=HYPERLINK(\"https://bad.test\", \"click\")", "2026-11-20")
    write_inputs(tmp_path, events=[e])
    wb = load_workbook(build(tmp_path))
    assert wb["Calendar"]["B7"].data_type == "s"
    assert wb["Activity log"]["E5"].data_type == "s"
    assert text("=1+1").startswith("'")


def test_duplicate_and_window_mismatch_rejected(tmp_path):
    e = event("Rival", "Ad", "2026-11-20")
    write_inputs(tmp_path, events=[e, e])
    with pytest.raises(ValueError, match="duplicate"):
        build(tmp_path)
    write_inputs(tmp_path, events=[e])
    b = {"mode": "launch", "scope_date": "2026-11-30", "time_window_days": 90}
    (tmp_path / "brief.json").write_text(json.dumps(b), encoding="utf-8")
    with pytest.raises(ValueError, match="differs from brief"):
        build(tmp_path)


def test_roster_can_be_validated_as_run_file(tmp_path, capsys):
    from validate import check_file
    write_inputs(tmp_path, events=[event("Rival", "Ad", "2026-11-20")])
    assert check_file(tmp_path, "roster.json") == 0
    assert "OK" in capsys.readouterr().out


def test_unapproved_competitors_cannot_publish_calendar(tmp_path):
    write_inputs(tmp_path, events=[event("Rival", "Ad", "2026-11-20")])
    comp = json.loads((tmp_path / "competitors.json").read_text(encoding="utf-8"))
    comp["approved_by_user"] = False
    (tmp_path / "competitors.json").write_text(json.dumps(comp), encoding="utf-8")
    with pytest.raises(ValueError, match="waiting for user approval"):
        build(tmp_path)


def test_credentials_in_source_url_are_rejected(tmp_path):
    e = event("Rival", "Ad", "2026-11-20")
    e["source_url"] = "https://example.com/post?id=1&access_token=not-a-source"
    write_inputs(tmp_path, events=[e])
    with pytest.raises(ValueError, match="possible credentials"):
        build(tmp_path)
