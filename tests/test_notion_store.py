"""Notion delivery must upload the reviewed files and create one page."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from notion_store import NotionError, NotionStore, create_link_page  # noqa: E402


class Response:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status_code = status
        self.text = json.dumps(payload)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if url.endswith("/file_uploads"):
            return Response({"id": f"upload-{len(self.calls)}", "status": "pending"})
        if "/file_uploads/" in url and url.endswith("/send"):
            return Response({"status": "uploaded"})
        if url.endswith("/pages"):
            return Response({"id": "page-1", "url": "https://www.notion.so/page-1"})
        return Response({})


def run_folder(tmp_path):
    folder = tmp_path / "foxtale-2026-12-10"
    folder.mkdir()
    (folder / "report_summary.html").write_text("<html>summary</html>", encoding="utf-8")
    (folder / "report_detailed.html").write_text("<html>detailed</html>", encoding="utf-8")
    (folder / "activity_calendar.xlsx").write_bytes(b"xlsx")
    (folder / "report_content.json").write_text(json.dumps({
        "version": 3, "mode": "benchmark",
        "hero": {"title": "Foxtale content audit", "subtitle": "Face masks"},
        "glance": {"lede": "A short summary.", "confidence": "Medium",
                   "items": [{"label": "Market", "text": "India"}]},
        "findings": {"lede": "Findings", "items": [
            {"headline": "Masks lead", "stat": {"value": "3", "label": "of 5"},
             "key_line": "Three competitors use masks.", "highlight": "Masks",
             "detail": "Detail.", "creatives": ["C1-1"], "icon": "globe"}]},
    }), encoding="utf-8")
    return folder


def test_notion_store_uploads_three_files_and_creates_a_page(tmp_path):
    session = FakeSession()
    store = NotionStore("token", "parent-page", session=session)
    folder = run_folder(tmp_path)
    for name, ctype in (("report_summary.html", "text/html"),
                        ("report_detailed.html", "text/html"),
                        ("activity_calendar.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")):
        store.put(folder / name, name, ctype)
    url = store.finalize(folder, {"brand": "Foxtale"})
    assert url == "https://www.notion.so/page-1"
    assert len(store.uploads) == 3
    page_call = session.calls[-1]
    assert page_call[0].endswith("/pages")
    body = page_call[1]["json"]
    assert body["parent"] == {"page_id": "parent-page"}
    assert "Foxtale" in body["properties"]["title"]["title"][0]["text"]["content"]
    assert len([b for b in body["children"] if b["type"] == "file"]) == 3


def test_notion_link_page_contains_pages_links():
    session = FakeSession()
    url = create_link_page(
        "token", "parent", "Foxtale report",
        {"summary": "https://pages/summary", "detailed": "https://pages/detailed",
         "calendar": "https://pages/calendar"}, session=session)
    assert url == "https://www.notion.so/page-1"
    body = session.calls[-1][1]["json"]
    links = [item["text"].get("link", {}).get("url")
             for block in body["children"]
             for item in block.get("paragraph", {}).get("rich_text", [])]
    assert "https://pages/summary" in links
    assert "https://pages/detailed" in links
    assert "https://pages/calendar" in links


def test_notion_store_requires_token_and_parent():
    with pytest.raises(NotionError):
        NotionStore("", "parent")
    with pytest.raises(NotionError):
        NotionStore("token", "")


def test_notion_backend_is_selected_from_environment():
    import report_store
    store = report_store.store_from_environment({
        "PINCON_REPORT_STORAGE": "notion",
        "NOTION_TOKEN": "token",
        "NOTION_PARENT_PAGE_ID": "parent",
    })
    assert isinstance(store, NotionStore)
