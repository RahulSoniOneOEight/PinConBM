"""Notion report delivery: upload report files and create a readable report page.

The worker still refuses to publish until the normal review gates pass. This
module only handles the delivery: three file uploads plus one Notion page.
Notion accepts uploads up to 20 MB per file and requires the files to be
attached within one hour; this implementation attaches them immediately.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import quote

import requests

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2026-12-01"
MAX_RICH_TEXT = 1900


class NotionError(RuntimeError):
    """A Notion API call failed."""


def _rich_text(content: str) -> list[dict]:
    content = (content or "").strip()
    if not content:
        return []
    # Notion rich text objects are limited to 2000 characters.
    return [{"type": "text", "text": {"content": content[:MAX_RICH_TEXT]}}]


def _paragraph(content: str) -> dict:
    return {"object": "block", "type": "paragraph",
            "paragraph": {"rich_text": _rich_text(content)}}


def _heading(level: int, content: str) -> dict:
    kind = f"heading_{level}"
    return {"object": "block", "type": kind, kind: {"rich_text": _rich_text(content)}}


def _bullet(content: str) -> dict:
    return {"object": "block", "type": "bulleted_list_item",
            "bulleted_list_item": {"rich_text": _rich_text(content)}}


def _file_block(upload_id: str) -> dict:
    return {"object": "block", "type": "file",
            "file": {"type": "file_upload", "file_upload": {"id": upload_id}}}


def _page_text(run: Path) -> tuple[str, str, list[dict]]:
    """Return (title, intro, summary blocks) from the authored report."""
    content_path = run / "report_content.json"
    content = {}
    if content_path.is_file():
        try:
            content = json.loads(content_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            content = {}
    hero = content.get("hero", {}) if isinstance(content, dict) else {}
    glance = content.get("glance", {}) if isinstance(content, dict) else {}
    findings = content.get("findings", {}) if isinstance(content, dict) else {}
    title = str(hero.get("title") or run.name).strip()
    intro = str(glance.get("lede") or "").strip()
    blocks: list[dict] = []
    if hero.get("subtitle"):
        blocks.append(_paragraph(str(hero["subtitle"])))
    if intro:
        blocks.append(_paragraph(intro))
    items = glance.get("items") or []
    if items:
        blocks.append(_heading(2, "At a glance"))
        for item in items:
            if not isinstance(item, Mapping):
                continue
            label = str(item.get("label") or "").strip()
            body = str(item.get("text") or "").strip()
            if label or body:
                blocks.append(_bullet(f"{label}: {body}" if label and body else label or body))
    finding_items = findings.get("items") or []
    if finding_items:
        blocks.append(_heading(2, "Key findings"))
        for item in finding_items[:7]:
            if not isinstance(item, Mapping):
                continue
            headline = str(item.get("headline") or "").strip()
            key_line = str(item.get("key_line") or "").strip()
            detail = str(item.get("detail") or "").strip()
            if headline:
                blocks.append(_heading(3, headline))
            if key_line:
                blocks.append(_paragraph(key_line))
            if detail:
                blocks.append(_paragraph(detail))
    weeks = (content.get("ideas", {}) or {}).get("weeks") or []
    if weeks:
        blocks.append(_heading(2, "90-day plan" if len(weeks) >= 13 else "Launch plan"))
        for week in weeks[:13]:
            if not isinstance(week, Mapping):
                continue
            label = str(week.get("label") or "").strip()
            phase = str(week.get("phase") or "").strip()
            body = str(week.get("text") or "").strip()
            prefix = " · ".join(part for part in (label, phase) if part)
            if prefix or body:
                blocks.append(_bullet(f"{prefix}: {body}" if prefix and body else prefix or body))
    return title, intro, blocks


class NotionStore:
    """A report store whose ``finalize`` creates the Notion page.

    ``put`` is called once per report file and returns a local attachment ID.
    ``finalize`` turns those uploads into file blocks on one page.
    """

    def __init__(self, token: str, parent_page_id: str,
                 session: requests.Session | Any | None = None,
                 api_url: str = NOTION_API, version: str = NOTION_VERSION) -> None:
        if not token:
            raise NotionError("NOTION_TOKEN is not set")
        if not parent_page_id:
            raise NotionError("NOTION_PARENT_PAGE_ID is not set")
        self.token = token
        self.parent_page_id = parent_page_id
        self.api_url = api_url.rstrip("/")
        self.version = version
        self.session = session or requests.Session()
        self.uploads: list[str] = []

    def _headers(self, json_body: bool = True) -> dict:
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Notion-Version": self.version,
            "Accept": "application/json",
        }
        if json_body:
            headers["Content-Type"] = "application/json"
        return headers

    @staticmethod
    def _json_response(response: Any, action: str) -> dict:
        try:
            response.raise_for_status()
        except Exception as exc:  # requests.HTTPError, also fake responses
            body = getattr(response, "text", "")
            raise NotionError(f"{action} failed: {exc} {body[:500]}") from exc
        try:
            return response.json()
        except (ValueError, json.JSONDecodeError) as exc:
            raise NotionError(f"{action} returned non-JSON") from exc

    def _upload(self, local: Path, filename: str, content_type: str) -> str:
        created = self.session.post(
            f"{self.api_url}/file_uploads", headers=self._headers(),
            json={"filename": filename, "content_type": content_type,
                  "mode": "single_part"}, timeout=60)
        payload = self._json_response(created, "create file upload")
        upload_id = payload.get("id")
        if not upload_id:
            raise NotionError("Notion did not return a file upload id")
        with local.open("rb") as stream:
            sent = self.session.post(
                f"{self.api_url}/file_uploads/{quote(str(upload_id))}/send",
                headers=self._headers(json_body=False),
                files={"file": (filename, stream, content_type)}, timeout=120)
        self._json_response(sent, "send file upload")
        self.uploads.append(str(upload_id))
        return str(upload_id)

    def put(self, local: Path, key: str, content_type: str) -> str:
        """Upload a report file; the page is created later by ``finalize``."""
        return self._upload(Path(local), Path(local).name, content_type)

    def finalize(self, run: Path, brief: Mapping[str, Any] | None = None) -> str:
        """Create the Notion page and return its URL."""
        title, _intro, blocks = _page_text(Path(run))
        if brief:
            title = f"{brief.get('brand', 'Brand')} — {title}"
        blocks.append(_heading(2, "Report files"))
        blocks.extend(_file_block(upload_id) for upload_id in self.uploads)
        page = self.session.post(
            f"{self.api_url}/pages",
            headers=self._headers(),
            json={
                "parent": {"page_id": self.parent_page_id},
                "properties": {"title": {"title": _rich_text(title)}},
                "children": blocks[:100],
            },
            timeout=60)
        payload = self._json_response(page, "create page")
        url = payload.get("url")
        if not url:
            raise NotionError("Notion did not return a page URL")
        return str(url)


def create_link_page(token: str, parent_page_id: str, title: str,
                     links: Mapping[str, str],
                     session: Any | None = None) -> str:
    """Create a Notion cover page whose content links to rendered report URLs."""
    if not token or not parent_page_id:
        raise NotionError("NOTION_TOKEN and NOTION_PARENT_PAGE_ID are required")
    session = session or requests.Session()
    children: list[dict] = [
        _paragraph("Rendered reports are hosted on the private report site. "
                   "Open a link below:"),
    ]
    labels = (
        ("summary", "Open summary"),
        ("detailed", "Open combined report"),
        ("calendar", "Download activity calendar and 90-day plan"),
    )
    for key, label in labels:
        url = (links or {}).get(key)
        if not url:
            continue
        children.append({
            "object": "block", "type": "paragraph",
            "paragraph": {"rich_text": [{
                "type": "text",
                "text": {"content": label, "link": {"url": url}},
            }]},
        })
    headers = {
        "Authorization": f"Bearer {token}",
        "Notion-Version": NOTION_VERSION,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    response = session.post(
        f"{NOTION_API}/pages", headers=headers,
        json={
            "parent": {"page_id": parent_page_id},
            "properties": {"title": {"title": _rich_text(title)}},
            "children": children,
        },
        timeout=60)
    try:
        response.raise_for_status()
    except Exception as exc:
        raise NotionError(f"create link page failed: {exc} {getattr(response, 'text', '')[:400]}") from exc
    payload = response.json()
    url = payload.get("url")
    if not url:
        raise NotionError("Notion did not return a page URL")
    return str(url)


def store_from_environment(environment: Mapping[str, str] | None = None) -> NotionStore:
    source = environment if environment is not None else os.environ
    return NotionStore(
        source.get("NOTION_TOKEN", ""),
        source.get("NOTION_PARENT_PAGE_ID", ""),
        api_url=source.get("NOTION_API_URL", NOTION_API),
        version=source.get("NOTION_VERSION", NOTION_VERSION),
    )
