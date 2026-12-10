"""Private report storage and the final Baserow write-back.

Report links are written only when ``Review passed`` is set and the review
artifact exists. Two backends are provided:

* ``local`` copies the files into a private directory and requires a base URL.
  Useful for a mounted private volume served behind an authenticated proxy.
* ``s3`` uploads to any S3-compatible bucket (AWS S3, Cloudflare R2, MinIO) and
  returns a time-limited presigned link unless a private CDN base URL is set.

  python tools/report_store.py runs/<run> --check

No upload is attempted by a test or a queue poll. The worker calls this only
through an explicit publish command after human review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Protocol

ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(Path(__file__).resolve().parent))
from approval import ApprovalError, artifact_fingerprint, assess  # noqa: E402
from baserow_client import BaserowError  # noqa: E402
from intake import text, value  # noqa: E402

REPORT_FILES = {
    "summary": ("report_summary.html", "text/html; charset=utf-8"),
    "detailed": ("report_detailed.html", "text/html; charset=utf-8"),
    "calendar": ("activity_calendar.xlsx",
                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
}
REQUIRED_REVIEW = ("review.json",)


class ReportStoreError(RuntimeError):
    """Storage is not configured or an upload failed."""


class Store(Protocol):
    def put(self, local: Path, key: str, content_type: str) -> str:
        ...


class LocalStore:
    """Copy into a private directory; the caller supplies the authenticated base URL."""

    def __init__(self, destination: Path, base_url: str) -> None:
        insecure = os.environ.get("PINCON_ALLOW_INSECURE_REPORTS") == "1"
        if not base_url.startswith("https://") and not (insecure and base_url.startswith("http://")):
            raise ReportStoreError("PINCON_REPORT_BASE_URL must be https:// for private reports")
        self.destination = destination
        self.base_url = base_url.rstrip("/")

    def put(self, local: Path, key: str, content_type: str) -> str:
        target = self.destination / key
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(local, target)
        return f"{self.base_url}/{key}"


class S3Store:
    """Upload to S3/R2 and return a presigned or private-CDN link."""

    def __init__(self, bucket: str, *, prefix: str = "pincon-reports",
                 endpoint: str | None = None, region: str | None = None,
                 base_url: str | None = None, expires: int = 7 * 24 * 3600,
                 client: Any = None) -> None:
        if not bucket:
            raise ReportStoreError("PINCON_S3_BUCKET is not set")
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        if base_url and not base_url.startswith("https://"):
            raise ReportStoreError("PINCON_REPORT_BASE_URL must be https:// for private reports")
        self.base_url = (base_url or "").rstrip("/")
        self.expires = max(60, int(expires))
        if client is not None:
            self.client = client
            return
        try:
            import boto3  # type: ignore
        except ImportError as exc:
            raise ReportStoreError("boto3 is not installed; install it or use local storage") from exc
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint or None,
            region_name=region or None,
            aws_access_key_id=os.environ.get("PINCON_S3_ACCESS_KEY_ID") or None,
            aws_secret_access_key=os.environ.get("PINCON_S3_SECRET_ACCESS_KEY") or None,
        )

    def put(self, local: Path, key: str, content_type: str) -> str:
        remote = f"{self.prefix}/{key}" if self.prefix else key
        self.client.upload_file(str(local), self.bucket, remote,
                                ExtraArgs={"ContentType": content_type})
        if self.base_url:
            return f"{self.base_url}/{remote}"
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": remote},
            ExpiresIn=self.expires)


def store_from_environment(environment: Mapping[str, str] | None = None) -> Store:
    source = environment if environment is not None else os.environ
    backend = (source.get("PINCON_REPORT_STORAGE") or "local").lower()
    if backend == "local":
        return LocalStore(
            Path(source.get("PINCON_REPORT_DIR", "/app/reports")),
            source.get("PINCON_REPORT_BASE_URL", ""),
        )
    if backend == "s3":
        return S3Store(
            source.get("PINCON_S3_BUCKET", ""),
            prefix=source.get("PINCON_S3_PREFIX", "pincon-reports"),
            endpoint=source.get("PINCON_S3_ENDPOINT"),
            region=source.get("PINCON_S3_REGION"),
            base_url=source.get("PINCON_REPORT_BASE_URL"),
            expires=int(source.get("PINCON_REPORT_URL_TTL", str(7 * 24 * 3600))),
        )
    if backend == "notion":
        from notion_store import store_from_environment as notion_store_from_environment
        return notion_store_from_environment(source)
    if backend == "pages":
        from pages_store import store_from_environment as pages_store_from_environment
        return pages_store_from_environment(source)
    if backend == "pages_notion":
        from pages_notion_store import store_from_environment as pages_notion_from_environment
        return pages_notion_from_environment(source)
    raise ReportStoreError(f"Unknown PINCON_REPORT_STORAGE {backend!r}")


def _required_files(run: Path) -> list[Path]:
    missing = [run / name for name in REQUIRED_REVIEW if not (run / name).is_file()]
    for name, _ in REPORT_FILES.values():
        if not (run / name).is_file():
            missing.append(run / name)
    if missing:
        raise ReportStoreError("report is not ready: " + ", ".join(str(p) for p in missing))
    return [run / name for name in REQUIRED_REVIEW] + [
        run / item[0] for item in REPORT_FILES.values()]


def report_bundle_hash(run: Path) -> str:
    """Hash the three reports plus review.json so approval names exact outputs."""
    payload = {}
    for filename, _ in REPORT_FILES.values():
        payload[filename] = _sha256(run / filename)
    payload["review.json"] = _sha256(run / "review.json")
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pipeline_ready(run: Path) -> list[str]:
    """Use the repository's own completion and review gate."""
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "pipeline.py"), str(run), "status"],
        cwd=ROOT, capture_output=True, text=True, timeout=300, check=False)
    if result.returncode != 0:
        tail = "\n".join((result.stdout + result.stderr).strip().splitlines()[-8:])
        return [f"pipeline status failed ({result.returncode}): {tail}"]
    return []


def _verify_review(run: Path) -> list[str]:
    review = json.loads((run / "review.json").read_text(encoding="utf-8"))
    issues: list[str] = []
    if review.get("passed") is not True:
        issues.append("review.json does not say passed: true")
    auto_path = run / "review_auto.json"
    if not auto_path.is_file():
        issues.append("review_auto.json is missing; run pipeline.py verify")
    else:
        auto = json.loads(auto_path.read_text(encoding="utf-8"))
        if auto.get("issues"):
            issues.append(f"review_auto.json has {len(auto['issues'])} open issues")
    hashes = review.get("artifact_hashes") or {}
    for filename, _ctype in REPORT_FILES.values():
        if filename not in hashes:
            issues.append(f"review.json has no reviewed hash for {filename}")
        elif hashes[filename] != _sha256(run / filename):
            issues.append(f"{filename} changed after review")
    issues += _pipeline_ready(run)
    return issues


def publish(run: Path, row: Mapping[str, Any], brief: Mapping[str, Any], client: Any,
            store: Store, *, cap_usd: float, approved_fingerprint: str | None,
            now: datetime | None = None) -> dict:
    """Upload reviewed reports and write their links to the row exactly once."""
    run = Path(run)
    _required_files(run)
    assessment = assess(row, brief, cap_usd, approved_fingerprint=approved_fingerprint, now=now)
    gate = assessment["gates"]["publish"]
    if not gate["allowed"]:
        raise ApprovalError("publish is blocked: " + "; ".join(gate["issues"]))
    bundle_hash = report_bundle_hash(run)
    if text(value(row, "Approved report hash")) != bundle_hash:
        raise ReportStoreError(
            "Approved report hash does not match the current reports and review; "
            "a person must review and approve this exact bundle")
    competitors_path = run / "competitors.json"
    if not competitors_path.is_file():
        raise ReportStoreError("competitors.json is missing")
    competitors = json.loads(competitors_path.read_text(encoding="utf-8"))
    if competitors.get("approved_by_user") is not True:
        raise ReportStoreError("competitors.json is not marked approved_by_user")
    if text(value(row, "Approved competitors hash")) != artifact_fingerprint(competitors):
        raise ReportStoreError("Approved competitors hash does not match competitors.json")
    from validate import schema_errors  # noqa: WPS433
    competitor_errors = schema_errors(competitors, "competitors")
    if competitor_errors:
        raise ReportStoreError("competitors.json is invalid: " + "; ".join(competitor_errors))
    review_issues = _verify_review(run)
    if review_issues:
        raise ReportStoreError("review is not publishable: " + "; ".join(review_issues))

    hashes = {filename: _sha256(run / filename) for filename, _ in REPORT_FILES.values()}
    receipt_path = run / "publish.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.is_file() else {}
    if receipt.get("hashes") == hashes and receipt.get("links"):
        links = dict(receipt["links"])
    else:
        links = {}
        for label, (filename, content_type) in REPORT_FILES.items():
            key = f"{run.name}/{filename}"
            links[label] = store.put(run / filename, key, content_type)
        finalize = getattr(store, "finalize", None)
        if callable(finalize):
            final = finalize(run, brief)
            if isinstance(final, Mapping):
                links.update({label: final[label] for label in REPORT_FILES if label in final})
            else:
                links = {label: final for label in REPORT_FILES}
        receipt_path.write_text(json.dumps({
            "version": 1, "run_id": run.name, "hashes": hashes, "links": links,
            "uploaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }, indent=1) + "\n", encoding="utf-8")

    fields = {
        "Status": "Completed",
        "Current stage": "completed",
        "Summary report URL": links["summary"],
        "Detailed report URL": links["detailed"],
        "Calendar URL": links["calendar"],
        "Review passed": True,
        "Last status update": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "Last error": "",
    }
    try:
        client.update_row(str(value(row, "id")), fields)
    except BaserowError as exc:
        raise ReportStoreError(f"reports were uploaded but Baserow write-back failed: {exc}") from exc
    return {"run_id": run.name, "links": links, "fields": fields}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        files = _required_files(args.run)
        store = store_from_environment()
        print(json.dumps({"ready": True, "files": [p.name for p in files],
                          "store": type(store).__name__}, indent=1))
    except (ReportStoreError, OSError) as exc:
        print(f"BLOCKED {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
