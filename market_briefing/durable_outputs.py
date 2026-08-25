from __future__ import annotations

import hashlib
import urllib.error
from pathlib import Path

from .config import RuntimeConfig
from .durable_output_manifest import (
    artifact_files,
    build_manifest,
    write_self_describing_manifest,
)
from .durable_output_models import (
    DurableOutputError,
    DurableOutputResult,
    DurableOutputStore,
    ObjectWriteReceipt,
    StoredObjectEvidence,
    UploadResult,
    exact_upload_receipt,
)
from .gcp_metadata import MetadataTokenError
from .json_types import JsonObject, JsonValue
from .jsonio import write_json_file
from .durable_output_resolution import resolve_store
from .durable_output_stores import FileOutputStore, GcsOutputStore


def persist_run_outputs(
    *,
    run_dir: Path,
    runtime: RuntimeConfig,
    briefing_type: str,
    date_kst: str,
    as_of_kst: str,
    store: DurableOutputStore | None = None,
) -> DurableOutputResult | None:
    resolved, error = resolve_store(
        runtime=runtime,
        run_dir=run_dir,
        briefing_type=briefing_type,
        date_kst=date_kst,
        store=store,
    )
    if error:
        manifest = build_manifest(
            run_dir=run_dir,
            briefing_type=briefing_type,
            date_kst=date_kst,
            as_of_kst=as_of_kst,
            namespace="",
            store_name="unavailable",
            status="failed",
            files=[],
            errors=[error],
        )
        path = run_dir / "durable_output_manifest.json"
        write_json_file(path, manifest)
        if runtime.app_env == "cloud":
            raise DurableOutputError("durable_output_store_not_configured")
        return DurableOutputResult("unavailable", path, manifest)
    if resolved is None:
        return None
    files: list[JsonObject] = []
    errors: list[JsonObject] = []
    receipts: list[ObjectWriteReceipt] = []
    for path in artifact_files(run_dir):
        relative_path = path.relative_to(run_dir).as_posix()
        try:
            result = resolved.upload_file(source=path, relative_path=relative_path)
            files.append(_manifest_entry(result))
            receipt = exact_upload_receipt(result)
            if receipt is not None:
                receipts.append(receipt)
        except (
            OSError,
            urllib.error.URLError,
            DurableOutputError,
            MetadataTokenError,
        ) as exc:
            errors.append(
                {
                    "category": "durable_output_upload_failed",
                    "message": f"{relative_path}: {exc}",
                }
            )
    manifest = build_manifest(
        run_dir=run_dir,
        briefing_type=briefing_type,
        date_kst=date_kst,
        as_of_kst=as_of_kst,
        namespace=resolved.namespace,
        store_name=resolved.store_name,
        status="completed" if not errors else "failed",
        files=files,
        errors=errors,
    )
    manifest_path = run_dir / "durable_output_manifest.json"
    write_json_file(manifest_path, manifest)
    if not errors:
        _upload_final_manifest(
            resolved, manifest_path, manifest, files, receipts, errors
        )
    if errors:
        manifest["status"] = "failed"
        error_values: list[JsonValue] = [error for error in errors]
        manifest["errors"] = error_values
        write_json_file(manifest_path, manifest)
    pinned = _point_read_receipts(resolved, tuple(receipts)) if not errors else ()
    verified = (
        bool(receipts) and len(receipts) == len(files) and len(pinned) == len(receipts)
    )
    if not verified:
        pinned = ()
    if manifest.get("status") == "failed" and runtime.app_env == "cloud":
        raise DurableOutputError("durable_output_upload_failed")
    return DurableOutputResult(
        store_name=resolved.store_name,
        manifest_path=manifest_path,
        manifest=manifest,
        uploaded_objects=tuple(receipts),
        pinned_objects=pinned,
        evidence_verified=verified,
        reader=resolved,
    )


def _upload_final_manifest(
    store: DurableOutputStore,
    path: Path,
    manifest: JsonObject,
    files: list[JsonObject],
    receipts: list[ObjectWriteReceipt],
    errors: list[JsonObject],
) -> None:
    try:
        first = store.upload_file(
            source=path, relative_path="durable_output_manifest.json"
        )
        entry = _manifest_entry(first)
        files.append(entry)
        manifest_files: list[JsonValue] = [item for item in files]
        manifest["files"] = manifest_files
        write_self_describing_manifest(path, manifest, entry)
        final = store.upload_file(
            source=path, relative_path="durable_output_manifest.json"
        )
        files[-1] = _manifest_entry(final)
        final_manifest_files: list[JsonValue] = [item for item in files]
        manifest["files"] = final_manifest_files
        write_self_describing_manifest(path, manifest, files[-1])
        receipt = exact_upload_receipt(final)
        if receipt is not None and receipt.payload == path.read_bytes():
            receipts.append(receipt)
    except (
        OSError,
        urllib.error.URLError,
        DurableOutputError,
        MetadataTokenError,
    ) as exc:
        errors.append(
            {"category": "durable_output_manifest_upload_failed", "message": str(exc)}
        )


def _point_read_receipts(
    store: DurableOutputStore,
    receipts: tuple[ObjectWriteReceipt, ...],
) -> tuple[StoredObjectEvidence, ...]:
    observed: list[StoredObjectEvidence] = []
    try:
        for receipt in receipts:
            evidence = store.read_object_evidence(receipt.relative_path)
            if not _receipt_matches(receipt, evidence):
                return ()
            observed.append(evidence)
    except (OSError, urllib.error.URLError, DurableOutputError, MetadataTokenError):
        return ()
    return tuple(observed)


def _receipt_matches(
    receipt: ObjectWriteReceipt, evidence: StoredObjectEvidence
) -> bool:
    return (
        receipt.relative_path == evidence.relative_path
        and receipt.object_name == evidence.object_name
        and receipt.generation == evidence.generation
        and receipt.payload == evidence.payload
        and receipt.byte_sha256 == evidence.byte_sha256
        and receipt.byte_sha256 == hashlib.sha256(receipt.payload).hexdigest()
        and evidence.byte_sha256 == hashlib.sha256(evidence.payload).hexdigest()
    )


def _manifest_entry(result: UploadResult) -> JsonObject:
    return {
        "relative_path": result.relative_path,
        "destination_uri": result.destination_uri,
        "size_bytes": result.size_bytes,
        "status": result.status,
    }


__all__ = [
    "DurableOutputError",
    "DurableOutputResult",
    "DurableOutputStore",
    "FileOutputStore",
    "GcsOutputStore",
    "ObjectWriteReceipt",
    "StoredObjectEvidence",
    "UploadResult",
    "persist_run_outputs",
]
