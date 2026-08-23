from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file


BLOCKING_IDEMPOTENCY_STATUSES = {"pending", "sent", "partial_sent", "completed"}


class DurableIdempotencyError(MarketBriefingError):
    """Raised when a durable idempotency backend cannot be used."""


@dataclass(frozen=True)
class IdempotencyClaim:
    claimed: bool
    existing_record: dict[str, Any] | None = None
    error_category: str | None = None
    error_message: str | None = None


class DurableIdempotencyStore:
    """Durable duplicate-send guard for scheduled live Telegram delivery."""

    store_name = "base"

    def claim(self, key: str, record: dict[str, Any]) -> IdempotencyClaim:
        raise NotImplementedError

    def update(self, key: str, record: dict[str, Any]) -> None:
        raise NotImplementedError


class FileIdempotencyStore(DurableIdempotencyStore):
    store_name = "file"

    def __init__(self, root: Path) -> None:
        self.root = root

    def claim(self, key: str, record: dict[str, Any]) -> IdempotencyClaim:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = self._read(path)
        if existing and str(existing.get("dispatch_status", "")) in BLOCKING_IDEMPOTENCY_STATUSES:
            return IdempotencyClaim(
                claimed=False,
                existing_record=existing,
                error_category="duplicate_send",
                error_message="Durable idempotency store already has a blocking record.",
            )
        if existing:
            write_json_file(path, record)
            return IdempotencyClaim(claimed=True)
        try:
            with path.open("x", encoding="utf-8") as handle:
                json.dump(record, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        except FileExistsError:
            existing = self._read(path)
            return IdempotencyClaim(
                claimed=False,
                existing_record=existing,
                error_category="duplicate_send",
                error_message="Durable idempotency claim already exists.",
            )
        return IdempotencyClaim(claimed=True)

    def update(self, key: str, record: dict[str, Any]) -> None:
        write_json_file(self._path(key), record)

    def _read(self, path: Path) -> dict[str, Any] | None:
        if not path.exists():
            return None
        try:
            value = load_json_file(path)
        except MarketBriefingError:
            return None
        return value if isinstance(value, dict) else None

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.root / f"{digest}.json"


class GcsIdempotencyStore(DurableIdempotencyStore):
    store_name = "gcs"

    def __init__(
        self,
        *,
        bucket: str,
        prefix: str,
        token: str | None = None,
        timeout_seconds: int = 10,
    ) -> None:
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.token = token
        self.timeout_seconds = timeout_seconds

    def claim(self, key: str, record: dict[str, Any]) -> IdempotencyClaim:
        object_name = self._object_name(key)
        try:
            self._upload(
                object_name,
                record,
                query={"uploadType": "media", "name": object_name, "ifGenerationMatch": "0"},
            )
        except urllib.error.HTTPError as exc:
            status_code = exc.code
            exc.close()
            if status_code in {409, 412}:
                return self._claim_existing(
                    object_name=object_name,
                    record=record,
                )
            return IdempotencyClaim(
                claimed=False,
                error_category="idempotency_store_error",
                error_message=f"GCS claim failed with HTTP {status_code}.",
            )
        except (OSError, DurableIdempotencyError) as exc:
            return IdempotencyClaim(
                claimed=False,
                error_category="idempotency_store_error",
                error_message=str(exc),
            )
        return IdempotencyClaim(claimed=True)

    def _claim_existing(
        self,
        *,
        object_name: str,
        record: dict[str, Any],
    ) -> IdempotencyClaim:
        try:
            existing, generation = self._read_versioned(object_name)
        except (
            OSError,
            DurableIdempotencyError,
            json.JSONDecodeError,
        ) as exc:
            return IdempotencyClaim(
                claimed=False,
                error_category="idempotency_store_error",
                error_message=str(exc),
            )
        status = str((existing or {}).get("dispatch_status", ""))
        if status in BLOCKING_IDEMPOTENCY_STATUSES:
            return IdempotencyClaim(
                claimed=False,
                existing_record=existing,
                error_category="duplicate_send",
                error_message="GCS idempotency object already has a blocking record.",
            )
        if not generation:
            return IdempotencyClaim(
                claimed=False,
                existing_record=existing,
                error_category="idempotency_store_error",
                error_message="GCS generation metadata was unavailable.",
            )
        try:
            self._upload(
                object_name,
                record,
                query={
                    "uploadType": "media",
                    "name": object_name,
                    "ifGenerationMatch": generation,
                },
            )
        except urllib.error.HTTPError as exc:
            status_code = exc.code
            exc.close()
            category = (
                "duplicate_send"
                if status_code in {409, 412}
                else "idempotency_store_error"
            )
            return IdempotencyClaim(
                claimed=False,
                existing_record=existing,
                error_category=category,
                error_message="GCS idempotency retry claim was rejected.",
            )
        except (OSError, DurableIdempotencyError) as exc:
            return IdempotencyClaim(
                claimed=False,
                existing_record=existing,
                error_category="idempotency_store_error",
                error_message=str(exc),
            )
        return IdempotencyClaim(claimed=True)

    def update(self, key: str, record: dict[str, Any]) -> None:
        object_name = self._object_name(key)
        self._upload(
            object_name,
            record,
            query={"uploadType": "media", "name": object_name},
        )

    def _object_name(self, key: str) -> str:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return f"{self.prefix}/{digest}.json" if self.prefix else f"{digest}.json"

    def _read(self, object_name: str) -> dict[str, Any] | None:
        record, _ = self._read_versioned(object_name)
        return record

    def _read_versioned(
        self,
        object_name: str,
    ) -> tuple[dict[str, Any] | None, str | None]:
        encoded = urllib.parse.quote(object_name, safe="")
        url = (
            f"https://storage.googleapis.com/download/storage/v1/b/"
            f"{urllib.parse.quote(self.bucket, safe='')}/o/{encoded}?alt=media"
        )
        request = urllib.request.Request(url, headers=self._headers(), method="GET")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                body = response.read().decode("utf-8")
                generation = response.headers.get("x-goog-generation")
        except urllib.error.HTTPError as exc:
            status_code = exc.code
            exc.close()
            if status_code == 404:
                return None, None
            raise
        value = json.loads(body)
        return (value if isinstance(value, dict) else None), generation

    def _upload(self, object_name: str, record: dict[str, Any], query: dict[str, str]) -> None:
        query_text = urllib.parse.urlencode(query)
        url = (
            f"https://storage.googleapis.com/upload/storage/v1/b/"
            f"{urllib.parse.quote(self.bucket, safe='')}/o?{query_text}"
        )
        body = json.dumps(record, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            headers={**self._headers(), "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_seconds):
            return

    def _headers(self) -> dict[str, str]:
        token = self.token or _metadata_access_token(self.timeout_seconds)
        return {"Authorization": f"Bearer {token}"}


def resolve_durable_idempotency_store(
    runtime: RuntimeConfig,
    *,
    require_durable: bool,
) -> tuple[DurableIdempotencyStore | None, dict[str, str] | None]:
    store_name = runtime.value("TELEGRAM_IDEMPOTENCY_STORE", "local").strip().lower() or "local"
    if store_name == "local":
        if require_durable:
            return None, {
                "category": "durable_idempotency_required",
                "message": "Cloud/live Telegram delivery requires durable idempotency storage, not local run_dir manifest only.",
            }
        return None, None

    if store_name in {"file", "local_file"}:
        root = runtime.value("TELEGRAM_IDEMPOTENCY_FILE_DIR").strip()
        if not root:
            root = str(runtime.output_dir / "telegram_idempotency")
        return FileIdempotencyStore(Path(root)), None

    if store_name in {"gcs", "google_cloud_storage"}:
        bucket = runtime.value("TELEGRAM_IDEMPOTENCY_GCS_BUCKET").strip() or runtime.value("GCS_BUCKET").strip()
        if not bucket:
            return None, {
                "category": "idempotency_store_not_configured",
                "message": "TELEGRAM_IDEMPOTENCY_STORE=gcs requires TELEGRAM_IDEMPOTENCY_GCS_BUCKET or GCS_BUCKET.",
            }
        prefix = runtime.value("TELEGRAM_IDEMPOTENCY_GCS_PREFIX", "telegram_idempotency").strip()
        token = runtime.value("GOOGLE_OAUTH_ACCESS_TOKEN").strip() or None
        return GcsIdempotencyStore(bucket=bucket, prefix=prefix, token=token), None

    if store_name == "firestore":
        return None, {
            "category": "durable_idempotency_not_implemented",
            "message": "TELEGRAM_IDEMPOTENCY_STORE=firestore is planned but not implemented yet.",
        }

    return None, {
        "category": "idempotency_store_not_configured",
        "message": f"Unsupported TELEGRAM_IDEMPOTENCY_STORE: {store_name}.",
    }


def build_idempotency_record(
    *,
    key: str,
    manifest: dict[str, Any] | None,
    status: str,
    run_dir: Path,
    briefing_type: str,
    as_of_kst: str,
) -> dict[str, Any]:
    return {
        "schema_version": "telegram_idempotency_record.v1",
        "idempotency_key": key,
        "dispatch_status": status,
        "briefing_type": briefing_type,
        "as_of_kst": as_of_kst,
        "run_dir": str(run_dir),
        "manifest_path": str(run_dir / "telegram_send_manifest.json"),
        "api_call_performed": bool(manifest.get("api_call_performed")) if manifest else False,
        "attempt_count": len(manifest.get("attempts", [])) if manifest else 0,
    }


def _metadata_access_token(timeout_seconds: int) -> str:
    request = urllib.request.Request(
        "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
        headers={"Metadata-Flavor": "Google"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            body = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise DurableIdempotencyError("Cannot obtain Google metadata access token.") from exc
    data = json.loads(body)
    token = data.get("access_token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token:
        raise DurableIdempotencyError("Google metadata access token response was invalid.")
    return token
