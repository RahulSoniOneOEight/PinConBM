"""The public form must become a valid brief without inventing approvals."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from intake import brief_errors, build, brand_name_from_url, links_from, url_problem  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "foxtale_request.json"


def foxtale():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_foxtale_form_row_becomes_a_valid_brief():
    result = build(foxtale(), today=__import__("datetime").date(2026, 12, 10))
    brief = result["brief"]
    assert brief_errors(brief) == []
    assert brief["brand"] == "Foxtale"
    assert brief["market"] == "India"
    assert brief["time_window_days"] == 45
    assert brief["creatives_per_competitor"] == 3
    assert brief["platforms"] == ["Instagram", "Facebook", "YouTube"]
    assert brief["destination_type"] == "unknown"
    assert "landing_url" not in brief
    assert result["run_id"] == "foxtale-2026-12-10"
    assert result["blockers"] == []


def test_foxtale_records_every_assumption_and_question():
    result = build(foxtale(), today=__import__("datetime").date(2026, 12, 10))
    assumptions = " ".join(result["assumptions"])
    assert "45-day" in assumptions
    assert "Market assumed India" in assumptions
    fields = {item["field"] for item in result["questions"]}
    assert {"Market", "Product scope", "Success metric", "Destination page"} <= fields


def test_brief_does_not_copy_contact_details_into_the_research_contract():
    result = build(foxtale(), today=__import__("datetime").date(2026, 12, 10))
    serialized = json.dumps(result["brief"]).lower()
    assert "contact@example.com" not in serialized
    assert "0000000000" not in serialized
    assert result["contact"]["email"] == "contact@example.com"


def test_explicit_test_overrides_replace_assumptions():
    result = build(foxtale(), market="United Kingdom", product_scope="range", days=90,
                   creatives_per_competitor=3, today=__import__("datetime").date(2026, 12, 10))
    brief = result["brief"]
    assert brief["market"] == "United Kingdom"
    assert brief["product_scope"] == "range"
    assert brief["time_window_days"] == 90
    assert brief["creatives_per_competitor"] == 3
    assert "explicit test override" in " ".join(result["assumptions"])


def test_platforms_are_inferred_from_links_when_the_form_select_is_empty():
    row = foxtale()
    row["Platforms"] = []
    result = build(row, today=__import__("datetime").date(2026, 12, 10))
    assert result["brief"]["platforms"] == ["Instagram", "Facebook", "YouTube"]
    assert result["blockers"] == []


def test_platform_select_values_keep_their_canonical_case():
    row = foxtale()
    row["Platforms"] = ["YouTube", "Instagram"]
    row["Facebook page URL"] = ""
    result = build(row, today=__import__("datetime").date(2026, 12, 10))
    assert result["brief"]["platforms"] == ["Instagram", "YouTube"]
    assert not any(item["field"] == "Platforms" for item in result["questions"])


def test_a_row_without_any_platform_is_blocked():
    row = foxtale()
    for name in ("Instagram profile URL", "Facebook page URL", "YouTube channel URL",
                 "Google Ads advertiser URL"):
        row[name] = ""
    result = build(row, today=__import__("datetime").date(2026, 12, 10))
    assert any("at least one platform" in item for item in result["blockers"])


def test_a_bad_brand_link_and_email_block_paid_scope():
    row = foxtale()
    row["Brand link"] = "javascript:alert(1)"
    row["Contact email"] = "not-an-email"
    result = build(row, today=__import__("datetime").date(2026, 12, 10))
    assert any("Brand link" in item for item in result["blockers"])
    assert any("email" in item.lower() for item in result["blockers"])


def test_url_credentials_are_rejected():
    assert "username or password" in (url_problem("https://user:pass@example.com/page") or "")
    assert url_problem("https://example.com/page") is None
    assert url_problem("ftp://example.com") == "must start with http:// or https://"
    assert url_problem("") == "missing URL"


def test_brand_name_from_generic_social_host_uses_the_profile_path():
    assert brand_name_from_url("https://www.instagram.com/foxtaleskin/") == "Foxtaleskin"
    assert brand_name_from_url("https://foxtale.in/") == "Foxtale"
    assert brand_name_from_url("https://www.facebook.com/foxtaleskin") == "Foxtaleskin"


def test_links_from_a_long_text_field_keeps_only_urls():
    assert links_from("Official: https://a.example/x,\nhttps://b.example/y") == [
        "https://a.example/x", "https://b.example/y"]
    assert links_from("") == []


def test_lookback_is_clamped_to_a_sane_range():
    row = foxtale()
    row["Time window days"] = 9999
    result = build(row, today=__import__("datetime").date(2026, 12, 10))
    assert result["brief"]["time_window_days"] == 365
    assert any("clamped" in item for item in result["assumptions"])
