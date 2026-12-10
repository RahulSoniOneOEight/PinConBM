"""Small Baserow REST client for the request queue (no Baserow SDK needed).

Only the handful of endpoints the worker uses are implemented. A token is sent
in the Authorization header and is never printed, logged or written to a run.

  python tools/baserow_client.py --check       verify token, table and fields
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterator, Mapping

DEFAULT_BASE_URL = "https://api.baserow.io"
RETRYABLE = {429, 500, 502, 503, 504}


class BaserowError(RuntimeError):
    """A Baserow call failed; the message never contains the token."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def _json_body(response: Any) -> Any:
    raw = response.read()
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BaserowError(f"Baserow returned non-JSON content: {exc}") from exc


class BaserowClient:
    def __init__(self, token: str, table_id: int | str, base_url: str = DEFAULT_BASE_URL,
                 timeout: float = 20.0, retries: int = 2, opener: Any = None) -> None:
        if not token:
            raise BaserowError("BASEROW_TOKEN is not set")
        self._token = token
        self.table_id = int(table_id)
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.retries = retries
        self._opener = opener or urllib.request.urlopen

    def __repr__(self) -> str:
        return f"BaserowClient(table_id={self.table_id}, base_url={self.base_url!r})"

    def _url(self, path: str, query: Mapping[str, Any] | None = None) -> str:
        url = f"{self.base_url}{path}"
        if query:
            clean = {key: value for key, value in query.items() if value is not None}
            url += "?" + urllib.parse.urlencode(clean)
        return url

    def _request(self, method: str, path: str, *, query: Mapping[str, Any] | None = None,
                 body: Mapping[str, Any] | None = None,
                 idempotent: bool | None = None) -> Any:
        if idempotent is None:
            idempotent = method in ("GET", "PATCH")
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {
            "Authorization": f"Token {self._token}",
            "Accept": "application/json",
            "User-Agent": "pincon-worker/1",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        attempt = 0
        while True:
            request = urllib.request.Request(self._url(path, query), data=payload,
                                             headers=headers, method=method)
            try:
                with self._opener(request, timeout=self.timeout) as response:
                    return _json_body(response)
            except urllib.error.HTTPError as exc:
                detail = ""
                try:
                    raw = exc.read()[:800]
                    detail = raw.decode("utf-8", "replace").strip()
                except Exception:
                    detail = ""
                message = f"{method} {path} failed with HTTP {exc.code}"
                if detail:
                    message += f": {detail}"
                if idempotent and exc.code in RETRYABLE and attempt < self.retries:
                    time.sleep(self._retry_delay(attempt, exc.headers.get("Retry-After")))
                    attempt += 1
                    continue
                raise BaserowError(message, exc.code) from exc
            except urllib.error.URLError as exc:
                if idempotent and attempt < self.retries:
                    time.sleep(self._retry_delay(attempt, None))
                    attempt += 1
                    continue
                raise BaserowError(f"{method} {path} failed: {exc.reason}") from exc

    @staticmethod
    def _retry_delay(attempt: int, header: str | None) -> float:
        if header:
            try:
                return min(10.0, max(0.0, float(header)))
            except ValueError:
                pass
        return min(8.0, 0.5 * (2 ** attempt))

    def list_rows(self, page: int = 1, size: int = 100,
                  user_field_names: bool = True) -> dict:
        return self._request("GET", f"/api/database/rows/table/{self.table_id}/",
                             query={"page": page, "size": max(1, min(200, size)),
                                    "user_field_names": str(user_field_names).lower()})

    def iter_rows(self, size: int = 100, max_pages: int = 20) -> Iterator[dict]:
        page = 1
        while page <= max_pages:
            data = self.list_rows(page=page, size=size)
            results = data.get("results", [])
            for row in results:
                yield row
            next_url = data.get("next")
            if not next_url or not results:
                return
            page += 1

    def get_row(self, row_id: int | str, user_field_names: bool = True) -> dict:
        return self._request("GET", f"/api/database/rows/table/{self.table_id}/{row_id}/",
                             query={"user_field_names": str(user_field_names).lower()})

    def update_row(self, row_id: int | str, fields: Mapping[str, Any],
                   user_field_names: bool = True) -> dict:
        return self._request(
            "PATCH", f"/api/database/rows/table/{self.table_id}/{row_id}/",
            query={"user_field_names": str(user_field_names).lower()}, body=dict(fields),
            idempotent=True)

    def create_row(self, fields: Mapping[str, Any], user_field_names: bool = True) -> dict:
        return self._request(
            "POST", f"/api/database/rows/table/{self.table_id}/",
            query={"user_field_names": str(user_field_names).lower()}, body=dict(fields),
            idempotent=False)

    def list_fields(self) -> list[dict]:
        return self._request("GET", f"/api/database/fields/table/{self.table_id}/")

    def check(self, required_fields: dict[str, str] | None = None) -> dict:
        fields = self.list_fields()
        names = {field.get("name"): field.get("type") for field in fields}
        expected = required_fields or {
            "Brand link": "text",
            "Product": "text",
            "Platforms": "multiple_select",
            "Contact name": "text",
            "Contact email": "text",
            "Scope approved": "boolean",
            "Budget approved": "boolean",
            "Approved for paid run": "boolean",
            "Competitors approved": "boolean",
            "Approved budget USD": "number",
            "Approval by": "text",
            "Approval date": "date",
            "Run ID": "text",
            "Status": "single_select",
            "Scope hash": "text",
            "Approved scope hash": "text",
            "Competitor list hash": "text",
            "Approved competitors hash": "text",
            "Report hash": "text",
            "Approved report hash": "text",
        }
        missing = [name for name in expected if name not in names]
        wrong = [f"{name}: {names[name]} (expected {kind})"
                 for name, kind in expected.items() if name in names and names[name] != kind]
        if missing or wrong:
            raise BaserowError("Table schema does not match the worker: missing="
                               f"{missing}; wrong={wrong}")
        return {"table_id": self.table_id, "fields": len(fields), "required": len(expected)}


def from_environment(environment: Mapping[str, str] | None = None) -> BaserowClient:
    source = environment if environment is not None else os.environ
    token = source.get("BASEROW_TOKEN", "")
    table = source.get("BASEROW_TABLE_ID", "")
    if not table:
        raise BaserowError("BASEROW_TABLE_ID is not set")
    return BaserowClient(token, table, source.get("BASEROW_BASE_URL", DEFAULT_BASE_URL))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify token, table and fields")
    args = parser.parse_args(argv)
    try:
        client = from_environment()
        if args.check:
            print(json.dumps(client.check(), indent=1))
        else:
            data = client.list_rows(size=1)
            print(json.dumps({"count": data.get("count"), "table_id": client.table_id}, indent=1))
    except BaserowError as exc:
        print(f"Baserow error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
