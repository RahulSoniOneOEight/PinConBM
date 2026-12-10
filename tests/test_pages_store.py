"""The Pages publisher writes only to the dedicated report repository."""

import base64
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from pages_store import PagesError, PagesStore  # noqa: E402


class Response:
    def __init__(self, status=201, payload=None):
        self.status_code = status
        self.payload = payload or {}
        self.text = json.dumps(self.payload)

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self):
        self.puts = []
        self.gets = []

    def put(self, url, **kwargs):
        self.puts.append((url, kwargs))
        return Response(201, {"content": {"sha": "new"}})

    def get(self, url, **kwargs):
        self.gets.append((url, kwargs))
        return Response(200, {"sha": "old"})


def run_folder(tmp_path):
    folder = tmp_path / "foxtale-2026-12-10"
    folder.mkdir()
    (folder / "report_summary.html").write_text("<html>summary</html>", encoding="utf-8")
    (folder / "report_detailed.html").write_text("<html>detailed</html>", encoding="utf-8")
    (folder / "activity_calendar.xlsx").write_bytes(b"xlsx")
    return folder


def test_pages_store_writes_only_report_paths_and_returns_urls(tmp_path):
    session = FakeSession()
    store = PagesStore("token", "pinakacom/pinaka-content-reports", session=session)
    folder = run_folder(tmp_path)
    for name in ("report_summary.html", "report_detailed.html", "activity_calendar.xlsx"):
        store.put(folder / name, f"foxtale-2026-12-10/{name}", "text/plain")
    links = store.finalize(folder, {"brand": "Foxtale"})
    assert links["summary"].endswith("/reports/foxtale-2026-12-10/report_summary.html")
    assert links["detailed"].endswith("/reports/foxtale-2026-12-10/report_detailed.html")
    assert links["calendar"].endswith("/reports/foxtale-2026-12-10/activity_calendar.xlsx")
    assert len(session.puts) == 4
    assert all("/repos/pinakacom/pinaka-content-reports/contents/reports/" in url
               for url, _ in session.puts)
    first_body = session.puts[0][1]["json"]
    assert base64.b64decode(first_body["content"]).startswith(b"<html>")


def test_pages_store_requires_a_token_and_owner_repo():
    with pytest.raises(PagesError):
        PagesStore("", "pinakacom/pinaka-content-reports")
    with pytest.raises(PagesError):
        PagesStore("token", "not-a-repo")


def test_pages_backend_is_selected_from_environment():
    import report_store
    store = report_store.store_from_environment({
        "PINCON_REPORT_STORAGE": "pages",
        "PAGES_TOKEN": "token",
        "PAGES_REPO": "pinakacom/pinaka-content-reports",
    })
    assert isinstance(store, PagesStore)
