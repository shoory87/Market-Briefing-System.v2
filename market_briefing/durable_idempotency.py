from __future__ import annotations

from pathlib import Path
from typing import Final

from .config import RuntimeConfig
from .durable_idempotency_gcs import GcsIdempotencyStore
from .durable_idempotency_models import (
    BLOCKING_IDEMPOTENCY_STATUSES,
    DurableIdempotencyError,
    DurableIdempotencyStore,
    FileIdempotencyStore,
    IdempotencyClaim,
    VersionedIdempotencyRecord,
    parse_record,
    record_digest,
    serialize_record,
)
from .durable_idempotency_receipt import (
    IdempotencyWriteEvidence,
    IdempotencyWriteReceipt,
)
from .json_types import JsonObject

_DEFAULT_PREFIX: Final = "telegram_idempotency"


def resolve_durable_idempotency_store(
    runtime: RuntimeConfig,
    *,
    require_durable: bool,
) -> tuple[DurableIdempotencyStore | None, dict[str, str] | None]:
    store_name = (
        runtime.value("TELEGRAM_IDEMPOTENCY_STORE", "local").strip().lower() or "local"
    )
    if store_name == "local":
        if require_durable:
            return None, {
                "category": "durable_idempotency_required",
                "message": "Cloud/live Telegram delivery requires durable idempotency storage.",
            }
        return None, None
    if store_name in {"file", "local_file"}:
        configured = runtime.value("TELEGRAM_IDEMPOTENCY_FILE_DIR").strip()
        root = (
            Path(configured)
            if configured
            else runtime.output_dir / "telegram_idempotency"
        )
        return FileIdempotencyStore(root), None
    if store_name in {"gcs", "google_cloud_storage"}:
        bucket = (
            runtime.value("TELEGRAM_IDEMPOTENCY_GCS_BUCKET").strip()
            or runtime.value("GCS_BUCKET").strip()
        )
        if not bucket:
            return None, {
                "category": "idempotency_store_not_configured",
                "message": "TELEGRAM_IDEMPOTENCY_STORE=gcs requires a bucket.",
            }
        prefix = runtime.value(
            "TELEGRAM_IDEMPOTENCY_GCS_PREFIX", _DEFAULT_PREFIX
        ).strip()
        token = runtime.value("GOOGLE_OAUTH_ACCESS_TOKEN").strip() or None
        return GcsIdempotencyStore(bucket=bucket, prefix=prefix, token=token), None
    if store_name == "firestore":
        return None, {
            "category": "durable_idempotency_not_implemented",
            "message": "TELEGRAM_IDEMPOTENCY_STORE=firestore is not implemented.",
        }
    return None, {
        "category": "idempotency_store_not_configured",
        "message": f"Unsupported TELEGRAM_IDEMPOTENCY_STORE: {store_name}.",
    }


def build_idempotency_record(
    *,
    key: str,
    manifest: JsonObject | None,
    status: str,
    run_dir: Path,
    briefing_type: str,
    as_of_kst: str,
) -> JsonObject:
    attempts = None if manifest is None else manifest.get("attempts")
    return {
        "schema_version": "telegram_idempotency_record.v1",
        "idempotency_key": key,
        "dispatch_status": status,
        "briefing_type": briefing_type,
        "as_of_kst": as_of_kst,
        "run_dir": str(run_dir),
        "manifest_path": str(run_dir / "telegram_send_manifest.json"),
        "api_call_performed": bool(manifest.get("api_call_performed"))
        if manifest
        else False,
        "attempt_count": len(attempts) if isinstance(attempts, list) else 0,
    }


__all__ = [
    "BLOCKING_IDEMPOTENCY_STATUSES",
    "DurableIdempotencyError",
    "DurableIdempotencyStore",
    "FileIdempotencyStore",
    "GcsIdempotencyStore",
    "IdempotencyClaim",
    "IdempotencyWriteEvidence",
    "IdempotencyWriteReceipt",
    "VersionedIdempotencyRecord",
    "build_idempotency_record",
    "parse_record",
    "record_digest",
    "resolve_durable_idempotency_store",
    "serialize_record",
]
