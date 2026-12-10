"""Deterministic auto-review for an unattended competitor list.

    python tools/auto_review.py runs/<name>
    python tools/auto_review.py runs/<name> --apply

The worker calls this after discovery when ``PINCON_AUTO_REVIEW=1``. It never
invents a competitor or a source. It approves only a list that passes every
hard check; otherwise the run stays at "Awaiting competitor approval" for a
human.

Hard checks:
- 3 to 5 competitors, unique names, none is the client brand.
- each competitor names a matching product, a stated price/offer and a why.
- at least two public source URLs and a source plan with at least two public
  planned/collected sources.
- if ``brief.price`` is present, competitor prices must overlap that band.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

from approval import artifact_fingerprint

PRICE_RE = re.compile(r"(?:₹|Rs\.?|INR)\s*([\d,]+)(?:\s*[-–]\s*([\d,]+))?", re.I)
STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "your", "our",
    "into", "over", "under", "range", "line", "brand", "product", "products",
    "face", "skin", "skincare", "care", "indian", "india", "buyer", "buyers",
    "same", "new", "launch", "collection", "market", "category",
}
SECRET_QUERY_KEYS = {"access_token", "token", "api_key", "key", "password", "secret"}


def load(run: Path, name: str):
    return json.loads((run / name).read_text(encoding="utf-8"))


def tokens(value) -> set[str]:
    words = re.findall(r"[a-z0-9]+", str(value or "").lower())
    out = set()
    for word in words:
        if word in STOPWORDS or len(word) < 3:
            continue
        out.add(word[:-1] if len(word) > 3 and word.endswith("s") else word)
    return out


def prices(value) -> list[int]:
    out = []
    for low, high in PRICE_RE.findall(str(value or "")):
        low = low.replace(",", "")
        if not low.isdigit():
            continue
        out.append(int(low))
        high = high.replace(",", "")
        if high.isdigit():
            out.append(int(high))
    return out


def public_url(value) -> bool:
    try:
        parsed = urlparse(str(value or ""))
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False
    if parsed.username or parsed.password:
        return False
    if any(key.lower() in SECRET_QUERY_KEYS for key, _ in parse_qsl(parsed.query)):
        return False
    return True


def review_competitors(run) -> dict:
    run = Path(run)
    issues: list[str] = []
    warnings: list[str] = []
    data = load(run, "competitors.json")
    brief = load(run, "brief.json")
    brand = str(brief.get("brand") or "").strip()
    brand_record = data.get("brand") or {}
    competitors = data.get("competitors") or []
    checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if str(brand_record.get("name") or "").strip().casefold() != brand.casefold():
        issues.append("brand record does not match brief.brand")
    if not brand_record.get("source_plan"):
        warnings.append("brand record has no source_plan")

    if not 3 <= len(competitors) <= 5:
        issues.append(f"found {len(competitors)} competitors; auto-review needs 3 to 5")

    brief_tokens = tokens(brief.get("product")) | tokens(brief.get("product_type"))
    brief_prices = prices(brief.get("price"))
    if not brief_prices:
        warnings.append("brief.price is missing; price bands were not compared")

    seen: set[str] = set()
    for index, competitor in enumerate(competitors, 1):
        name = str(competitor.get("name") or "").strip()
        label = name or f"competitor {index}"
        if not name:
            issues.append(f"{label}: name is empty")
        elif name.casefold() == brand.casefold():
            issues.append(f"{label}: client brand cannot be a competitor")
        elif name.casefold() in seen:
            issues.append(f"{label}: duplicate competitor")
        seen.add(name.casefold())

        why = str(competitor.get("why") or "").strip()
        product_name = str(competitor.get("product_name") or "").strip()
        if len(why) < 20:
            issues.append(f"{label}: why is missing or too short")
        if not product_name:
            issues.append(f"{label}: product_name is empty")

        product_tokens = tokens(product_name) | tokens(why)
        if brief_tokens and not (brief_tokens & product_tokens):
            issues.append(f"{label}: product match is not stated")

        competitor_prices = prices(why) or prices(product_name)
        if not competitor_prices:
            issues.append(f"{label}: no price or offer is stated")
        elif brief_prices:
            if (max(competitor_prices) < min(brief_prices)
                    or min(competitor_prices) > max(brief_prices)):
                issues.append(
                    f"{label}: price band {competitor_prices} does not overlap brief "
                    f"price band {brief_prices}")

        sources = competitor.get("sources") or []
        valid_sources = [url for url in sources if public_url(url)]
        if len(valid_sources) < 2:
            issues.append(f"{label}: needs at least two public source URLs")
        for url in sources:
            if not public_url(url):
                issues.append(f"{label}: invalid or private source URL {url!r}")

        plan = competitor.get("source_plan") or []
        planned = [item for item in plan
                   if item.get("status") in ("planned", "collected")
                   and public_url(item.get("url"))]
        if len(planned) < 2:
            issues.append(f"{label}: source_plan needs at least two public planned/collected sources")

    approved = not issues
    return {
        "approved": approved,
        "already_approved": data.get("approved_by_user") is True,
        "checked_at": checked_at,
        "brand": brand,
        "count": len(competitors),
        "issues": issues,
        "warnings": warnings,
    }


def apply_approval(run) -> str:
    run = Path(run)
    result = review_competitors(run)
    if not result["approved"]:
        raise ValueError("auto-review did not pass: " + "; ".join(result["issues"]))
    data = load(run, "competitors.json")
    if data.get("approved_by_user") is not True:
        data["approved_by_user"] = True
        (run / "competitors.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    digest = artifact_fingerprint(data)
    result["hash"] = digest
    (run / "auto_review.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return digest


def main(argv):
    if len(argv) not in (2, 3) or (len(argv) == 3 and argv[2] != "--apply"):
        sys.exit(__doc__)
    run = Path(argv[1])
    result = review_competitors(run)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["issues"]:
        return 1
    if "--apply" in argv:
        digest = apply_approval(run)
        print(f"approved; hash {digest[:12]}…")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
