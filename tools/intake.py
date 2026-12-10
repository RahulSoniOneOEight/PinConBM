"""Turn a Baserow request row into a validated benchmark brief (no model calls).

  python tools/intake.py row.json                 preview the brief and questions
  python tools/intake.py row.json --brief out.json

The public form is deliberately small. This module applies the agreed 45-day
lookback, records every assumption it makes, and lists the questions a person
must answer before paid work. It never approves scope or budget, and it never
starts a run.

A row is a mapping of Baserow field names to values; ``user_field_names=true``
returns exactly those names from the REST API.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MARKET = "India"
DEFAULT_DAYS = 45
DEFAULT_CREATIVES = 3
DEFAULT_BRAND_CREATIVES = 3
DEFAULT_MAX_DAYS = 365
LINK_PLATFORMS = (
    ("Instagram profile URL", "Instagram"),
    ("Facebook page URL", "Facebook"),
    ("YouTube channel URL", "YouTube"),
    ("Google Ads advertiser URL", "Google"),
)
GENERIC_HOSTS = {
    "instagram.com",
    "facebook.com",
    "youtube.com",
    "youtu.be",
    "google.com",
    "ads.google.com",
    "business.google.com",
}
PLATFORM_ORDER = ("Instagram", "Facebook", "YouTube", "Google")


class IntakeError(ValueError):
    """The row cannot become a brief without a person changing it."""


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def value(row: Mapping[str, Any], *names: str) -> Any:
    """Read a field by any of its names, ignoring case and punctuation."""
    if not row:
        return None
    exact = {str(k): v for k, v in row.items()}
    folded = {_norm(str(k)): v for k, v in row.items()}
    for name in names:
        if name in exact:
            return exact[name]
        if _norm(name) in folded:
            return folded[_norm(name)]
    return None


def text(value_: Any) -> str:
    if value_ is None:
        return ""
    if isinstance(value_, str):
        return value_.strip()
    if isinstance(value_, (int, float)):
        return str(value_)
    if isinstance(value_, Mapping):
        return str(value_.get("value") or value_.get("name") or "").strip()
    if isinstance(value_, Iterable):
        return "\n".join(text(v) for v in value_ if text(v))
    return str(value_).strip()


def option_values(value_: Any) -> list[str]:
    """Normalize a Baserow select value, which may be strings or option objects."""
    if value_ is None:
        return []
    if not isinstance(value_, (list, tuple, set)):
        value_ = [value_]
    out: list[str] = []
    for item in value_:
        candidate = text(item)
        if candidate:
            out.append(candidate)
    return out


def url_problem(raw: str) -> str | None:
    if not raw:
        return "missing URL"
    try:
        parts = urlsplit(raw.strip())
    except ValueError:
        return "not a valid URL"
    if parts.scheme not in ("http", "https"):
        return "must start with http:// or https://"
    if not parts.hostname:
        return "has no host name"
    if parts.username or parts.password:
        return "must not contain a username or password"
    return None


def valid_url(raw: str) -> bool:
    return url_problem(raw) is None


def links_from(value_: Any) -> list[str]:
    """Split a long-text field into links; one per line, comma or whitespace separated."""
    raw = text(value_)
    if not raw:
        return []
    found = re.findall(r"https?://[^\s,;]+", raw)
    if found:
        return [url.rstrip(").}\"'") for url in found]
    return [part.strip() for part in re.split(r"[\n,;]+", raw) if part.strip()]


def brand_name_from_url(raw: str) -> str:
    try:
        parts = urlsplit(raw.strip())
    except ValueError:
        return ""
    host = (parts.hostname or "").lower()
    host = host.removeprefix("www.")
    if not host:
        return ""
    path = [p for p in parts.path.split("/") if p]
    if host in GENERIC_HOSTS:
        candidate = path[0] if path else ""
    else:
        candidate = host.split(".")[0]
    candidate = re.sub(r"[^a-zA-Z0-9]+", " ", candidate).strip()
    if not candidate:
        return ""
    return " ".join(word.capitalize() for word in candidate.split())


def slugify(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    return slug or "brand"


def _number(raw: Any, default: int, low: int, high: int) -> tuple[int, str]:
    if raw is None or text(raw) == "":
        return default, f"default {default}"
    try:
        number = int(float(text(raw)))
    except (TypeError, ValueError):
        return default, f"invalid value {text(raw)!r}; default {default}"
    clamped = min(high, max(low, number))
    if clamped != number:
        return clamped, f"clamped {number} to {clamped}"
    return clamped, ""


def _product_scope(raw: Any, product: str) -> tuple[str, str]:
    explicit = text(raw).lower()
    if explicit in ("model", "range"):
        return explicit, ""
    if re.search(r"\b(range|collection|series|line|group)\b|&|,", product, re.I):
        return "range", "product scope assumed range from the product description"
    return "model", "product scope assumed model from the product description"


def _platforms(row: Mapping[str, Any], links: Mapping[str, str]) -> tuple[list[str], list[str]]:
    raw = option_values(value(row, "Platforms", "Platforms to examine"))
    known = {platform.lower(): platform for platform in PLATFORM_ORDER}
    selected = [known[p.lower()] for p in raw if p.lower() in known]
    unknown = [p for p in raw if p.lower() not in known]
    found = [platform for platform, url in links.items() if url]
    platforms = [p for p in PLATFORM_ORDER if p in selected or p in found]
    return platforms, unknown


def build(row: Mapping[str, Any], *, market: str | None = None, product_scope: str | None = None,
          days: int | None = None, creatives_per_competitor: int | None = None,
          default_market: str = DEFAULT_MARKET, today: date | None = None) -> dict:
    """Build a brief, questions and assumptions from one request row.

    Overrides are used only for a test fixture or a person's explicit correction;
    the live queue passes none, so every empty field stays visible as an assumption.
    """
    today = today or date.today()
    questions: list[dict] = []
    blockers: list[str] = []
    assumptions: list[str] = []

    brand_link = text(value(row, "Brand link", "Brand website", "Website"))
    problem = url_problem(brand_link)
    if problem:
        blockers.append(f"Brand link: {problem}")

    product = text(value(row, "Product", "Product / product group", "Product or product range"))
    if not product:
        blockers.append("Product / product group is empty")

    platform_links = {platform: text(value(row, field)) for field, platform in LINK_PLATFORMS}
    for field, platform in LINK_PLATFORMS:
        raw = platform_links[platform]
        if raw:
            link_problem = url_problem(raw)
            if link_problem:
                blockers.append(f"{field}: {link_problem}")

    platforms, unknown_platforms = _platforms(row, platform_links)
    if unknown_platforms:
        questions.append({
            "field": "Platforms",
            "why": f"Unknown platform value(s): {', '.join(unknown_platforms)}",
        })
    if not platforms:
        blockers.append("Select at least one platform, or supply a platform profile link")

    contact_name = text(value(row, "Contact name"))
    contact_email = text(value(row, "Contact email"))
    contact_mobile = text(value(row, "Mobile number", "Mobile no", "Mobile"))
    if not contact_name:
        blockers.append("Contact name is empty")
    if not contact_email:
        blockers.append("Contact email is empty")
    elif not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", contact_email):
        blockers.append("Contact email is not a valid address")

    market_value = text(value(row, "Market")) or text(market) or default_market or DEFAULT_MARKET
    if not text(value(row, "Market")):
        if market:
            assumptions.append(f"Market set to {market_value} by an explicit test override")
        else:
            assumptions.append(f"Market assumed {market_value}; confirm before paid analysis")
            questions.append({
                "field": "Market",
                "why": "The form does not ask for a market; confirm the country or region",
            })

    scope_value, scope_note = _product_scope(
        text(value(row, "Product scope")) or product_scope, product)
    if scope_note:
        assumptions.append(scope_note.capitalize())
        questions.append({
            "field": "Product scope",
            "why": "Confirm whether this is one model/SKU or a product line with several models",
        })

    row_days = value(row, "Time window days", "Time window (days)")
    days_value, days_note = _number(row_days if text(row_days) else days, DEFAULT_DAYS, 1, DEFAULT_MAX_DAYS)
    if text(row_days) == "" and days is None:
        assumptions.append(f"Lookback set to the agreed {DEFAULT_DAYS}-day default")
    elif days_note and "clamped" in days_note:
        assumptions.append(f"Lookback {days_note}")

    row_creatives = value(row, "Creatives per competitor")
    creatives_value, creatives_note = _number(
        row_creatives if text(row_creatives) else creatives_per_competitor,
        DEFAULT_CREATIVES, 1, 10)
    if text(row_creatives) == "" and creatives_per_competitor is None:
        assumptions.append(f"Creatives per competitor set to the standard {DEFAULT_CREATIVES}")
    elif creatives_note and "clamped" in creatives_note:
        assumptions.append(f"Creatives per competitor {creatives_note}")

    brand = text(value(row, "Verified brand name"))
    if not brand:
        brand = brand_name_from_url(brand_link)
        if brand:
            assumptions.append(f"Brand name read as {brand} from the brand link; verify it")

    destination = text(value(row, "Destination type")).lower() or "unknown"
    if destination not in ("product_page", "collection_page", "unknown"):
        questions.append({"field": "Destination type", "why": f"Unknown value {destination!r}"})
        destination = "unknown"
    landing = text(value(row, "Landing URL", "Landing page URL"))
    if landing and url_problem(landing):
        blockers.append("Landing URL: must be a full http(s) URL")

    success_metric = text(value(row, "Success metric")) or "Not provided at intake"
    if success_metric == "Not provided at intake":
        questions.append({
            "field": "Success metric",
            "why": "What first-party metric will judge the content? The brief can proceed, but the report will say it was not given",
        })

    positioning = text(value(row, "Brand positioning"))
    strategy_status = "provided" if positioning else "not_provided"

    brand_links = []
    for link in [brand_link, *platform_links.values(),
                 *links_from(value(row, "Brand social links", "Brand social links or example creatives"))]:
        if link and valid_url(link) and link not in brand_links:
            brand_links.append(link)

    constraints = [part.strip() for part in text(value(row, "Constraints")).splitlines() if part.strip()]
    notes = text(value(row, "Other notes", "Anything else?"))
    audience = text(value(row, "Target audience"))
    goal = text(value(row, "Campaign goal"))

    brief = {
        "pipeline_version": 2,
        "brand": brand,
        "product": product,
        "product_type": text(value(row, "Product category")) or product,
        "product_scope": scope_value,
        "brand_links": brand_links,
        "competitors_given": [],
        "market": market_value,
        "platforms": platforms,
        "time_window_days": days_value,
        "creatives_per_competitor": creatives_value,
        "brand_creatives": DEFAULT_BRAND_CREATIVES,
        "notes": notes,
        "brand_positioning": positioning,
        "campaign_goal": goal,
        "target_audience": audience,
        "success_metric": success_metric,
        "destination_type": destination,
        "strategy_status": strategy_status,
        "constraints": constraints,
    }
    if landing:
        brief["landing_url"] = landing
    if positioning:
        brief["strategy_status"] = "provided"

    wanted_links = {platform: platform_links[platform] for platform in platforms if platform_links.get(platform)}
    for platform in platforms:
        if platform not in wanted_links and platform in ("Instagram", "Facebook", "YouTube", "Google"):
            questions.append({
                "field": f"{platform} link",
                "why": f"{platform} is selected; confirm its official profile or advertiser page. No link is not a blocker, but collection may be weaker",
            })

    if not brand:
        blockers.append("Brand name could not be read from the brand link; verify the brand")
    if destination == "unknown":
        questions.append({
            "field": "Destination page",
            "why": "Product or collection page not supplied; recommendations cannot claim a landing page",
        })

    return {
        "brief": brief,
        "questions": questions,
        "blockers": blockers,
        "assumptions": assumptions,
        "contact": {
            "name": contact_name,
            "email": contact_email,
            "mobile": contact_mobile,
        },
        "source": {
            "brand_link": brand_link,
            "platform_links": {k: v for k, v in platform_links.items() if v},
            "submitted_at": text(value(row, "Created on")),
        },
        "run_id": f"{slugify(brand or 'brand')}-{today.isoformat()}",
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def brief_errors(brief: Mapping[str, Any]) -> list[str]:
    """Schema errors without importing jsonschema at module import time."""
    try:
        from validate import schema_errors  # noqa: WPS433
    except ImportError:
        sys.path.insert(0, str(ROOT / "tools"))
        from validate import schema_errors  # noqa: WPS433
    return schema_errors(brief, "brief")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("row", type=Path, help="JSON object with Baserow field names")
    parser.add_argument("--brief", type=Path, help="write just the brief to this file")
    args = parser.parse_args(argv)
    row = json.loads(args.row.read_text(encoding="utf-8"))
    result = build(row)
    errors = brief_errors(result["brief"])
    if args.brief:
        args.brief.parent.mkdir(parents=True, exist_ok=True)
        args.brief.write_text(json.dumps(result["brief"], indent=1, ensure_ascii=False) + "\n",
                              encoding="utf-8")
    print(json.dumps({**result, "schema_errors": errors}, indent=1, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
