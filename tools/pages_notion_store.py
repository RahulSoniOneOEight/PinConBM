"""Composite delivery: files to GitHub Pages, a link page in Notion.

This is the preferred public-report path. HTML/XLSX files are published to the
dedicated report repository; Notion gets a small cover page linking to them.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

from notion_store import create_link_page
from pages_store import PagesStore, store_from_environment as pages_from_environment


class PagesNotionStore:
    def __init__(self, pages: PagesStore, notion_token: str,
                 notion_parent_page_id: str) -> None:
        if not notion_token:
            raise ValueError("NOTION_TOKEN is not set")
        if not notion_parent_page_id:
            raise ValueError("NOTION_PARENT_PAGE_ID is not set")
        self.pages = pages
        self.notion_token = notion_token
        self.notion_parent_page_id = notion_parent_page_id

    def put(self, local: Path, key: str, content_type: str) -> str:
        return self.pages.put(local, key, content_type)

    def finalize(self, run: Path, brief: Mapping[str, Any] | None = None) -> dict[str, str]:
        links = self.pages.finalize(run, brief)
        brand = (brief or {}).get("brand") or run.name
        title = f"{brand} — Content Strategy Audit — {run.name}"
        notion_url = create_link_page(
            self.notion_token, self.notion_parent_page_id, title, links)
        return {
            "summary": notion_url,
            "detailed": links["detailed"],
            "calendar": links["calendar"],
        }


def store_from_environment(environment: Mapping[str, str] | None = None) -> PagesNotionStore:
    source = environment if environment is not None else os.environ
    return PagesNotionStore(
        pages_from_environment(source),
        source.get("NOTION_TOKEN", ""),
        source.get("NOTION_PARENT_PAGE_ID", ""),
    )
