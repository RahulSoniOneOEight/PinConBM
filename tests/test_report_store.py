"""Report links are written only after review and only when storage succeeds."""

import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import report_store  # noqa: E402
from approval import ApprovalError, artifact_fingerprint, fingerprint  # noqa: E402
from intake import build  # noqa: E402
from report_store import (LocalStore, ReportStoreError, S3Store, publish,  # noqa: E402
                          report_bundle_hash)


@pytest.fixture(autouse=True)
def skip_full_pipeline(monkeypatch):
    """The pipeline is exercised by its own tests; here we isolate publishing."""
    monkeypatch.setattr(report_store, "_pipeline_ready", lambda _run: [])


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

FIXTURE = ROOT / "tests" / "fixtures" / "foxtale_request.json"
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def row(folder=None, review=True, competitors=True, scope=True):
    value = json.loads(FIXTURE.read_text(encoding="utf-8"))
    value.update({
        "id": 1,
        "Scope approved": scope,
        "Budget approved": scope,
        "Approved for paid run": True,
        "Approved budget USD": 25,
        "Approval by": "Rahul",
        "Approval date": "2026-12-01T09:00:00Z",
        "Competitors approved": competitors,
        "Review passed": review,
    })
    if folder:
        competitor_file = Path(folder) / "competitors.json"
        competitor_hash = artifact_fingerprint(
            json.loads(competitor_file.read_text(encoding="utf-8")))
        value.update({
            "Competitor list hash": competitor_hash,
            "Approved competitors hash": competitor_hash,
            "Approved report hash": report_bundle_hash(Path(folder)),
        })
    return value


def brief():
    return build(json.loads(FIXTURE.read_text(encoding="utf-8")),
                 today=date(2026, 12, 10))["brief"]


def run_folder(tmp_path, passed=True):
    folder = tmp_path / "runs" / "foxtale-2026-12-10"
    folder.mkdir(parents=True)
    (folder / "report_summary.html").write_text("<html>summary</html>", encoding="utf-8")
    (folder / "report_detailed.html").write_text("<html>detailed</html>", encoding="utf-8")
    (folder / "activity_calendar.xlsx").write_bytes(b"xlsx")
    hashes = {name: digest(folder / name) for name in (
        "report_summary.html", "report_detailed.html", "activity_calendar.xlsx")}
    (folder / "review.json").write_text(json.dumps({
        "passed": passed, "checked_at": "2026-12-10T12:00:00Z",
        "auto_issues": [], "manual_checks": [], "artifact_hashes": hashes,
    }), encoding="utf-8")
    (folder / "review_auto.json").write_text(json.dumps({
        "version": 1, "checked_at": "2026-12-10T12:00:00Z", "issues": [],
        "warnings": [], "artifact_hashes": {},
    }), encoding="utf-8")
    (folder / "competitors.json").write_text(json.dumps({
        "approved_by_user": True,
        "brand": {"name": "Foxtale", "product_name": "skincare with masks",
                  "website": "https://foxtale.in/"},
        "competitors": [{"name": "Minimalist", "why": "Direct skincare competitor",
                         "sources": ["https://beminimalist.co/"]}],
    }), encoding="utf-8")
    return folder


class FakeStore:
    def __init__(self):
        self.puts = []

    def put(self, local, key, content_type):
        self.puts.append((Path(local).name, key, content_type))
        return f"https://reports.example/{key}"


class FakeClient:
    def __init__(self):
        self.updates = []

    def update_row(self, row_id, fields):
        self.updates.append((row_id, dict(fields)))
        return fields


def test_publish_uploads_then_writes_links(tmp_path):
    folder = run_folder(tmp_path)
    store, client = FakeStore(), FakeClient()
    scope = brief()
    result = publish(folder, row(folder), scope, client, store,
                     cap_usd=50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert len(store.puts) == 3
    assert result["links"]["summary"].startswith("https://reports.example/")
    row_id, fields = client.updates[0]
    assert row_id == "1"
    assert fields["Status"] == "Completed"
    assert fields["Current stage"] == "completed"
    assert fields["Summary report URL"] == result["links"]["summary"]


def test_publish_can_deliver_a_single_notion_page(tmp_path):
    class NotionLikeStore(FakeStore):
        def finalize(self, run, brief):
            return "https://www.notion.so/pincon-report"

    folder = run_folder(tmp_path)
    client = FakeClient()
    result = publish(folder, row(folder), brief(), client, NotionLikeStore(),
                     cap_usd=50, approved_fingerprint=fingerprint(brief()), now=NOW)
    assert set(result["links"].values()) == {"https://www.notion.so/pincon-report"}
    assert client.updates[0][1]["Summary report URL"] == "https://www.notion.so/pincon-report"


def test_publish_is_blocked_without_review_passed(tmp_path):
    folder = run_folder(tmp_path)
    store, client = FakeStore(), FakeClient()
    scope = brief()
    with pytest.raises(ApprovalError) as exc:
        publish(folder, row(review=False), scope, client, store,
                cap_usd=50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert "publish is blocked" in str(exc.value)
    assert store.puts == []
    assert client.updates == []


def test_publish_is_blocked_when_the_review_file_says_it_failed(tmp_path):
    folder = run_folder(tmp_path, passed=False)
    store, client = FakeStore(), FakeClient()
    scope = brief()
    with pytest.raises(ReportStoreError):
        publish(folder, row(folder), scope, client, store,
                cap_usd=50, approved_fingerprint=fingerprint(scope), now=NOW)
    assert store.puts == []


def test_publish_refuses_a_report_changed_after_review(tmp_path):
    folder = run_folder(tmp_path)
    approved = row(folder)
    (folder / "report_summary.html").write_text("<html>changed</html>", encoding="utf-8")
    with pytest.raises(ReportStoreError) as exc:
        publish(folder, approved, brief(), FakeClient(), FakeStore(),
                cap_usd=50, approved_fingerprint=fingerprint(brief()), now=NOW)
    assert "Approved report hash" in str(exc.value)


def test_publish_refuses_a_failed_pipeline_status(tmp_path, monkeypatch):
    folder = run_folder(tmp_path)
    monkeypatch.setattr(report_store, "_pipeline_ready", lambda _run: ["pipeline status failed"])
    with pytest.raises(ReportStoreError) as exc:
        publish(folder, row(folder), brief(), FakeClient(), FakeStore(),
                cap_usd=50, approved_fingerprint=fingerprint(brief()), now=NOW)
    assert "pipeline status failed" in str(exc.value)


def test_publish_refuses_a_missing_review_auto(tmp_path):
    folder = run_folder(tmp_path)
    (folder / "review_auto.json").unlink()
    with pytest.raises(ReportStoreError) as exc:
        publish(folder, row(folder), brief(), FakeClient(), FakeStore(),
                cap_usd=50, approved_fingerprint=fingerprint(brief()), now=NOW)
    assert "review_auto.json is missing" in str(exc.value)


def test_publish_reuses_a_durable_receipt_after_a_baserow_failure(tmp_path):
    folder = run_folder(tmp_path)

    class FailingClient:
        def update_row(self, row_id, fields):
            raise report_store.BaserowError("write failed", 500)

    store = FakeStore()
    with pytest.raises(ReportStoreError):
        publish(folder, row(folder), brief(), FailingClient(), store,
                cap_usd=50, approved_fingerprint=fingerprint(brief()), now=NOW)
    assert (folder / "publish.json").is_file()
    assert len(store.puts) == 3
    # A retry does not upload the same reports again.
    result = publish(folder, row(folder), brief(), FakeClient(), store,
                     cap_usd=50, approved_fingerprint=fingerprint(brief()), now=NOW)
    assert len(store.puts) == 3
    assert result["links"]["summary"].startswith("https://reports.example/")


def test_publish_requires_every_report_file(tmp_path):
    folder = run_folder(tmp_path)
    (folder / "activity_calendar.xlsx").unlink()
    with pytest.raises(ReportStoreError) as exc:
        publish(folder, row(), brief(), FakeClient(), FakeStore(),
                cap_usd=50, approved_fingerprint=fingerprint(brief()), now=NOW)
    assert "activity_calendar.xlsx" in str(exc.value)


def test_local_store_requires_an_authenticated_base_url(tmp_path):
    with pytest.raises(ReportStoreError):
        LocalStore(tmp_path / "reports", "")


def test_local_store_copies_files_and_builds_a_link(tmp_path):
    source = tmp_path / "summary.html"
    source.write_text("<html>ok</html>", encoding="utf-8")
    store = LocalStore(tmp_path / "reports", "https://private.example/reports")
    link = store.put(source, "run/summary.html", "text/html")
    assert link == "https://private.example/reports/run/summary.html"
    assert (tmp_path / "reports" / "run" / "summary.html").is_file()


class FakeS3:
    def __init__(self):
        self.uploads = []

    def upload_file(self, filename, bucket, key, ExtraArgs=None):
        self.uploads.append((filename, bucket, key, ExtraArgs))
        return True

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        return f"https://signed.example/{Params['Key']}?expires={ExpiresIn}"


def test_s3_store_uploads_and_presigns(tmp_path):
    source = tmp_path / "summary.html"
    source.write_text("<html>ok</html>", encoding="utf-8")
    fake = FakeS3()
    store = S3Store("bucket", prefix="pincon", client=fake)
    link = store.put(source, "run/summary.html", "text/html")
    assert fake.uploads[0][1:3] == ("bucket", "pincon/run/summary.html")
    assert link.startswith("https://signed.example/pincon/run/summary.html")


def test_s3_store_can_use_a_private_cdn_base_url(tmp_path):
    source = tmp_path / "summary.html"
    source.write_text("<html>ok</html>", encoding="utf-8")
    store = S3Store("bucket", prefix="pincon", base_url="https://cdn.example",
                    client=FakeS3())
    assert store.put(source, "run/summary.html", "text/html") == (
        "https://cdn.example/pincon/run/summary.html")
