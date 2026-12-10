import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from auto_review import apply_approval, review_competitors  # noqa: E402


def write_run(folder, *, count=3, price="Rs 499-599", product="Rival clay mask",
              sources=None, source_plan=None):
    folder.mkdir(parents=True, exist_ok=True)
    brief = {
        "brand": "Our Brand",
        "product": "face mask range",
        "product_type": "face mask",
        "price": "Rs 275-649",
        "mode": "partial",
    }
    (folder / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    competitors = []
    for i in range(count):
        competitors.append({
            "name": f"Rival {i + 1}",
            "why": f"Indian D2C brand selling a {product} at {price} to the same buyer.",
            "product_name": product,
            "sources": sources if sources is not None else [
                "https://example.com/product", "https://instagram.com/rival"],
            "source_plan": source_plan if source_plan is not None else [
                {"platform": "Website", "url": "https://example.com/product", "status": "planned"},
                {"platform": "Instagram", "url": "https://instagram.com/rival", "status": "planned"},
            ],
        })
    data = {
        "approved_by_user": False,
        "brand": {
            "name": "Our Brand",
            "source_plan": [
                {"platform": "Website", "url": "https://our.example.com", "status": "planned"},
            ],
        },
        "competitors": competitors,
    }
    (folder / "competitors.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def test_clean_list_is_approved(tmp_path):
    run = write_run(tmp_path / "clean")
    result = review_competitors(run)
    assert result["approved"] is True
    assert result["issues"] == []
    assert result["count"] == 3


def test_fewer_than_three_needs_human(tmp_path):
    run = write_run(tmp_path / "few", count=2)
    result = review_competitors(run)
    assert result["approved"] is False
    assert any("3 to 5" in issue for issue in result["issues"])


def test_product_mismatch_needs_human(tmp_path):
    run = write_run(tmp_path / "product", product="hair oil")
    result = review_competitors(run)
    assert result["approved"] is False
    assert any("product match" in issue for issue in result["issues"])


def test_missing_price_needs_human(tmp_path):
    run = write_run(tmp_path / "price", price="")
    result = review_competitors(run)
    assert result["approved"] is False
    assert any("no price" in issue for issue in result["issues"])


def test_price_band_mismatch_needs_human(tmp_path):
    run = write_run(tmp_path / "band", price="Rs 999-1200")
    result = review_competitors(run)
    assert result["approved"] is False
    assert any("does not overlap" in issue for issue in result["issues"])


def test_source_and_plan_are_required(tmp_path):
    run = write_run(tmp_path / "sources", sources=["https://example.com/one"],
                    source_plan=[{"platform": "Website", "url": "https://example.com/one",
                                  "status": "planned"}])
    result = review_competitors(run)
    assert result["approved"] is False
    assert any("two public source" in issue for issue in result["issues"])
    assert any("source_plan" in issue for issue in result["issues"])


def test_apply_sets_approval_and_hash(tmp_path):
    run = write_run(tmp_path / "apply")
    digest = apply_approval(run)
    saved = json.loads((run / "competitors.json").read_text())
    assert saved["approved_by_user"] is True
    assert len(digest) == 64
    assert (run / "auto_review.json").is_file()
    assert json.loads((run / "auto_review.json").read_text())["hash"] == digest


def test_apply_refuses_a_weak_list(tmp_path):
    run = write_run(tmp_path / "weak", count=1)
    with pytest.raises(ValueError, match="auto-review did not pass"):
        apply_approval(run)
