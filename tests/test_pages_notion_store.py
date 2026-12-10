"""Pages hosts the files; Notion hosts the link page."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import pages_notion_store  # noqa: E402


class FakePages:
    def __init__(self):
        self.puts = []

    def put(self, local, key, content_type):
        self.puts.append((local, key))
        return key

    def finalize(self, run, brief):
        return {
            "summary": "https://pages/summary",
            "detailed": "https://pages/detailed",
            "calendar": "https://pages/calendar",
        }


def test_pages_notion_returns_page_links(monkeypatch):
    seen = {}

    def fake_link(token, parent, title, links):
        seen.update({"token": token, "parent": parent, "title": title, "links": links})
        return "https://notion.example/report"

    monkeypatch.setattr(pages_notion_store, "create_link_page", fake_link)
    pages = FakePages()
    store = pages_notion_store.PagesNotionStore(pages, "token", "parent")
    links = store.finalize(Path("runs/foxtale-2026-12-10"), {"brand": "Foxtale"})
    assert links == {
        "summary": "https://notion.example/report",
        "detailed": "https://pages/detailed",
        "calendar": "https://pages/calendar",
    }
    assert seen["parent"] == "parent"
    assert "Foxtale" in seen["title"]


def test_pages_notion_requires_notion_credentials():
    pages = FakePages()
    for token, parent in (("", "parent"), ("token", "")):
        try:
            pages_notion_store.PagesNotionStore(pages, token, parent)
        except ValueError:
            pass
        else:
            raise AssertionError("missing Notion credentials should fail")
