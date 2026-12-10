"""GitHub Pages report publisher.

The worker writes only to a dedicated public report repository, never to the
code repository. Each report file is committed through the GitHub Contents API
and the returned Pages URL is written back to Baserow.

Configuration:
  PAGES_TOKEN       fine-grained/classic token with contents:write on the report repo
  PAGES_REPO        owner/repo, default pinakacom/pinaka-content-reports
  PAGES_BASE_URL    default https://<owner>.github.io/<repo>
  PAGES_BRANCH      default main
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import quote

import requests

GITHUB_API = "https://api.github.com"
DEFAULT_REPO = "pinakacom/pinaka-content-reports"
DEFAULT_BRANCH = "main"


class PagesError(RuntimeError):
    """A GitHub Pages publication failed."""


class PagesStore:
    def __init__(self, token: str, repo: str = DEFAULT_REPO,
                 base_url: str | None = None, branch: str = DEFAULT_BRANCH,
                 session: Any | None = None) -> None:
        if not token:
            raise PagesError("PAGES_TOKEN is not set")
        if "/" not in repo:
            raise PagesError("PAGES_REPO must be owner/repo")
        self.token = token
        self.repo = repo
        self.owner, self.name = repo.split("/", 1)
        self.branch = branch
        self.base_url = (base_url or f"https://{self.owner}.github.io/{self.name}").rstrip("/")
        self.session = session or requests.Session()
        self.pending: list[tuple[Path, str]] = []

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "pincon-worker/1",
            "Content-Type": "application/json",
        }

    def _response(self, response: Any, action: str) -> dict:
        if getattr(response, "status_code", 200) >= 400:
            raise PagesError(f"{action} failed HTTP {response.status_code}: "
                             f"{getattr(response, 'text', '')[:400]}")
        try:
            return response.json()
        except (ValueError, json.JSONDecodeError) as exc:
            raise PagesError(f"{action} returned non-JSON") from exc

    def _put_file(self, path: str, content: bytes, message: str) -> None:
        body = {
            "message": message,
            "content": base64.b64encode(content).decode("ascii"),
            "branch": self.branch,
        }
        url = f"{GITHUB_API}/repos/{self.repo}/contents/{quote(path)}"
        response = self.session.put(url, headers=self._headers(), json=body, timeout=60)
        if getattr(response, "status_code", 200) in (409, 422):
            # Existing file: fetch its sha and replace it.
            existing = self.session.get(url, headers=self._headers(), timeout=30)
            data = self._response(existing, f"read {path}")
            body["sha"] = data["sha"]
            response = self.session.put(url, headers=self._headers(), json=body, timeout=60)
        self._response(response, f"write {path}")

    def put(self, local: Path, key: str, content_type: str) -> str:
        self.pending.append((Path(local), key))
        return key

    def finalize(self, run: Path, brief: Mapping[str, Any] | None = None) -> dict[str, str]:
        run = Path(run)
        for local, key in self.pending:
            path = f"reports/{key}"
            self._put_file(path, local.read_bytes(), f"Publish {run.name} {local.name}")
        summary = f"{self.base_url}/reports/{run.name}/report_summary.html"
        detailed = f"{self.base_url}/reports/{run.name}/report_detailed.html"
        calendar = f"{self.base_url}/reports/{run.name}/activity_calendar.xlsx"
        index = (
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            f"<title>{run.name} report</title></head><body>"
            f"<h1>{run.name}</h1><ul>"
            f"<li><a href=\"report_summary.html\">Summary</a></li>"
            f"<li><a href=\"report_detailed.html\">Combined report</a></li>"
            f"<li><a href=\"activity_calendar.xlsx\">Activity calendar and 90-day plan</a></li>"
            "</ul></body></html>"
        ).encode("utf-8")
        self._put_file(f"reports/{run.name}/index.html", index,
                       f"Add report index for {run.name}")
        return {
            "summary": summary,
            "detailed": detailed,
            "calendar": calendar,
        }


def store_from_environment(environment: Mapping[str, str] | None = None) -> PagesStore:
    source = environment if environment is not None else os.environ
    repo = source.get("PAGES_REPO", DEFAULT_REPO)
    return PagesStore(
        source.get("PAGES_TOKEN", ""),
        repo=repo,
        base_url=source.get("PAGES_BASE_URL") or None,
        branch=source.get("PAGES_BRANCH", DEFAULT_BRANCH),
    )
