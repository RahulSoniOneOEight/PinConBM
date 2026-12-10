"""Deployment assets stay private and keep the paid switch off by default."""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from worker_health import heartbeat_age  # noqa: E402


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_image_runs_as_a_non_root_user_and_has_no_public_port():
    dockerfile = read("deploy/Dockerfile")
    assert "USER pincon" in dockerfile
    assert "EXPOSE" not in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "auth.json" not in dockerfile
    assert ".env" not in dockerfile.replace("ENV ", "")


def test_dockerignore_keeps_secrets_and_runs_out_of_the_image():
    ignored = read(".dockerignore").splitlines()
    assert "auth.json" in ignored
    assert ".env" in ignored
    assert "runs/" in ignored
    assert ".worker-state/" in ignored


def test_entrypoint_supports_a_documented_read_only_override():
    entrypoint = read("deploy/entrypoint.sh")
    assert "/opt/venv/bin/python|opencode|bash|sh" in entrypoint
    assert "exec /opt/venv/bin/python /app/tools/vps_worker.py" in entrypoint


def test_compose_is_one_private_replica_with_the_paid_switch_off():
    compose = read("deploy/compose.yaml")
    assert "replicas: 1" in compose
    assert "ports: []" in compose
    assert "PINCON_BUDGET_CAP_USD: ${PINCON_BUDGET_CAP_USD:-0}" in compose
    assert "PINCON_ALLOW_PAID: ${PINCON_ALLOW_PAID:-0}" in compose
    assert "pincon-secrets:/run/secrets/pincon:ro" in compose


def test_vps_browser_profile_is_headless_and_points_at_system_chromium():
    config = json.loads(read("deploy/opencode.vps.jsonc"))
    servers = config["mcp"]["servers"]
    assert set(servers) == {"browser1", "browser2", "browser3", "browser4"}
    for server in servers.values():
        command = server["command"]
        assert "--headless" in command
        assert "/usr/bin/chromium" in command
        assert "auth.json" in command


def test_env_example_has_no_secret_values():
    example = read("deploy/coolify.env.example")
    assert "BASEROW_TOKEN=\n" in example
    assert "PINCON_BUDGET_CAP_USD=0" in example
    assert "PINCON_ALLOW_PAID=0" in example


def test_heartbeat_health_accepts_a_fresh_file_and_rejects_a_stale_one(tmp_path):
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    path = tmp_path / "heartbeat.json"
    path.write_text(json.dumps({"at": (now - timedelta(seconds=10)).isoformat()}), encoding="utf-8")
    assert heartbeat_age(path, now=now) == 10
    path.write_text(json.dumps({"at": (now - timedelta(seconds=900)).isoformat()}), encoding="utf-8")
    assert heartbeat_age(path, now=now) == 900
    assert heartbeat_age(tmp_path / "missing.json", now=now) is None


def test_docs_name_the_report_storage_and_approval_gates():
    docs = read("docs/VPS_DEPLOYMENT.md")
    assert "Report storage credentials are not supplied" in docs
    assert "45 days" in docs
    assert "Competitors approved" in docs
    assert "--publish" in docs
    assert "not available in this release" in docs
    assert "provider-side hard limit" in docs
