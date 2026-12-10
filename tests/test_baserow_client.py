"""The persistent VPS worker uses Baserow's REST API, not the agent MCP."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from baserow_client import BaserowClient, BaserowError  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    calls = []
    failures = {"remaining": 0}

    def log_message(self, *_args):
        pass

    def _reply(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        Handler.calls.append(("GET", self.path, dict(self.headers)))
        if Handler.failures["remaining"] > 0:
            Handler.failures["remaining"] -= 1
            self.send_response(429)
            self.send_header("Retry-After", "0")
            self.end_headers()
            return
        if "/api/database/fields/table/42/" in self.path:
            self._reply(200, [
                {"id": 1, "name": "Brand link", "type": "text"},
                {"id": 2, "name": "Product", "type": "text"},
                {"id": 3, "name": "Platforms", "type": "multiple_select"},
                {"id": 4, "name": "Contact name", "type": "text"},
                {"id": 5, "name": "Contact email", "type": "text"},
                {"id": 6, "name": "Scope approved", "type": "boolean"},
                {"id": 7, "name": "Budget approved", "type": "boolean"},
                {"id": 8, "name": "Competitors approved", "type": "boolean"},
                {"id": 20, "name": "Approved for paid run", "type": "boolean"},
                {"id": 9, "name": "Approved budget USD", "type": "number"},
                {"id": 10, "name": "Approval by", "type": "text"},
                {"id": 11, "name": "Approval date", "type": "date"},
                {"id": 12, "name": "Run ID", "type": "text"},
                {"id": 13, "name": "Status", "type": "single_select"},
                {"id": 14, "name": "Scope hash", "type": "text"},
                {"id": 15, "name": "Approved scope hash", "type": "text"},
                {"id": 16, "name": "Competitor list hash", "type": "text"},
                {"id": 17, "name": "Approved competitors hash", "type": "text"},
                {"id": 18, "name": "Report hash", "type": "text"},
                {"id": 19, "name": "Approved report hash", "type": "text"},
            ])
            return
        self._reply(200, {"count": 1, "next": None, "results": [{"id": 7, "Brand link": "https://x.example"}]})

    def do_PATCH(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        Handler.calls.append(("PATCH", self.path, dict(self.headers), body))
        self._reply(200, {"id": 7, **body})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        Handler.calls.append(("POST", self.path, dict(self.headers), body))
        self._reply(500, {"detail": "boom"})

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()


@pytest.fixture()
def server():
    Handler.calls = []
    Handler.failures = {"remaining": 0}
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_list_rows_uses_token_and_user_field_names(server):
    client = BaserowClient("secret-token", 42, base_url=server)
    data = client.list_rows(size=1)
    assert data["results"][0]["id"] == 7
    method, path, headers = Handler.calls[0][:3]
    assert method == "GET"
    assert "user_field_names=true" in path
    assert headers["Authorization"] == "Token secret-token"


def test_list_rows_retries_a_429(server):
    Handler.failures["remaining"] = 1
    client = BaserowClient("secret-token", 42, base_url=server, retries=2)
    assert client.list_rows(size=1)["count"] == 1
    assert len([call for call in Handler.calls if call[0] == "GET"]) == 2


def test_update_row_patches_named_fields(server):
    client = BaserowClient("secret-token", 42, base_url=server)
    result = client.update_row(7, {"Status": "Awaiting scope approval"})
    assert result["Status"] == "Awaiting scope approval"
    patch = next(call for call in Handler.calls if call[0] == "PATCH")
    assert "user_field_names=true" in patch[1]
    assert patch[3] == {"Status": "Awaiting scope approval"}


def test_create_row_is_not_retried(server):
    client = BaserowClient("secret-token", 42, base_url=server, retries=3)
    with pytest.raises(BaserowError):
        client.create_row({"Brand link": "https://x.example"})
    assert len([call for call in Handler.calls if call[0] == "POST"]) == 1


def test_check_accepts_the_expected_schema(server):
    client = BaserowClient("secret-token", 42, base_url=server)
    report = client.check()
    assert report["table_id"] == 42
    assert report["required"] == 20


def test_check_reports_a_wrong_field_type(server):
    client = BaserowClient("secret-token", 42, base_url=server)
    with pytest.raises(BaserowError) as exc:
        client.check({"Platforms": "text"})
    assert "multiple_select" in str(exc.value)


def test_a_server_error_never_contains_the_token(server):
    client = BaserowClient("very-secret-token", 42, base_url=server)
    with pytest.raises(BaserowError) as exc:
        client.create_row({"Brand link": "https://x.example"})
    assert "very-secret-token" not in str(exc.value)
    assert "HTTP 500" in str(exc.value)


def test_environment_requires_a_table(monkeypatch):
    monkeypatch.setenv("BASEROW_TOKEN", "x")
    monkeypatch.delenv("BASEROW_TABLE_ID", raising=False)
    from baserow_client import from_environment
    with pytest.raises(BaserowError):
        from_environment()
