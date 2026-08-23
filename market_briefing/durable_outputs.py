from __future__ import annotations

import json
import mimetypes
import shutil
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import RuntimeConfig
from .durable_idempotency import _metadata_access_token
from .errors import MarketBriefingError
from .jsonio import write_json_file


DURABLE_OUTPUT_MANIFEST_SCHEMA_VERSION = "durable_output_manifest.v1"
DEFAULT_DURABLE_OUTPUT_PREFIX = "scheduled_outputs"
TEXT_EXTENSIONS = {".json", ".txt", ".md", ".csv", ".log"}


class DurableOutputError(MarketBriefingError):
    """Raised when scheduled output artifacts cannot be persisted."""


@dataclass(frozen=True)
class DurableOutputResult:
    store_name: str
    manifest_path: Path
    manifest: dict[str, Any]


@dataclass(frozen=True)
class UploadResult:
    relative_path: str
    destination_uri: str
    size_bytes: int
    status: str
    error_message: str | None = None


class DurableOutputStore:
    store_name = "base"

    def upload_file(self, *, source: Path, relative_path: str) -> UploadResult:
        raise NotImplementedError


class FileOutputStore(DurableOutputStore):
    store_name = "file"

    def __init__(self, root: Path, namespace: str) -> None:
        self.root = root
        self.namespace = _sanitize_namespace(namespace)

    def upload_file(self, *, source: Path, relative_path: str) -> UploadResult:
        target = self.root / self.namespace / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        return UploadResult(
            relative_path=relative_path,
            destination_uri=str(target),
            size_bytes=source.stat().st_size,
            status="uploaded",
        )


class GcsOutputStore(DurableOutputStore):
    store_name = "gcs"

    def __init__(
        self,
        *,
        bucket: str,
        prefix: str,
        namespace: str,
        token: str | None = None,
        timeout_seconds: int = 20,
    ) -> None:
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.namespace = _sanitize_namespace(namespace)
        self.token = token
        self.timeout_seconds = timeout_seconds

    def upload_file(self, *, source: Path, relative_path: str) -> UploadResult:
        object_name = self._object_name(relative_path)
        query = urllib.parse.urlencode({"uploadType": "media", "name": object_name})
        url = (
            f"https://storage.googleapis.com/upload/storage/v1/b/"
            f"{urllib.parse.quote(self.bucket, safe='')}/o?{query}"
        )
        content_type = _content_type(source)
        request = urllib.request.Request(
            url,
            data=source.read_bytes(),
            headers={
                "Authorization": self._authorization_header(),
                "Content-Type": content_type,
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_seconds):
            return UploadResult(
                relative_path=relative_path,
                destination_uri=f"gs://{self.bucket}/{object_name}",
                size_bytes=source.stat().st_size,
                status="uploaded",
            )

    def _object_name(self, relative_path: str) -> str:
        pieces = [self.prefix, self.namespace, relative_path]
        return "/".join(piece.strip("/") for piece in pieces if piece.strip("/"))

    def _authorization_header(self) -> str:
        if not self.token:
            self.token = _metadata_access_token(self.timeout_seconds)
        return f"Bearer {self.token}"


def persist_run_outputs(
    *,
    run_dir: Path,
    runtime: RuntimeConfig,
    briefing_type: str,
    date_kst: str,
    as_of_kst: str,
    store: DurableOutputStore | None = None,
) -> DurableOutputResult | None:
    resolved_store, error = _resolve_store(
        runtime=runtime,
        run_dir=run_dir,
        briefing_type=briefing_type,
        date_kst=date_kst,
        store=store,
    )
    if error:
        manifest = _manifest(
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
        manifest_path = run_dir / "durable_output_manifest.json"
        write_json_file(manifest_path, manifest)
        if runtime.app_env == "cloud":
            raise DurableOutputError(error["message"])
        return DurableOutputResult(
            store_name="unavailable",
            manifest_path=manifest_path,
            manifest=manifest,
        )
    if resolved_store is None:
        return None

    uploaded: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for path in _artifact_files(run_dir):
        relative_path = path.relative_to(run_dir).as_posix()
        try:
            result = resolved_store.upload_file(source=path, relative_path=relative_path)
            uploaded.append(
                {
                    "relative_path": result.relative_path,
                    "destination_uri": result.destination_uri,
                    "size_bytes": result.size_bytes,
                    "status": result.status,
                }
            )
        except Exception as exc:  # pragma: no cover - exact cloud/network exception varies.
            errors.append(
                {
                    "category": "durable_output_upload_failed",
                    "message": f"{relative_path}: {exc}",
                }
            )

    status = "completed" if not errors else "failed"
    manifest = _manifest(
        run_dir=run_dir,
        briefing_type=briefing_type,
        date_kst=date_kst,
        as_of_kst=as_of_kst,
        namespace=getattr(resolved_store, "namespace", ""),
        store_name=resolved_store.store_name,
        status=status,
        files=uploaded,
        errors=errors,
    )
    manifest_path = run_dir / "durable_output_manifest.json"
    write_json_file(manifest_path, manifest)

    if not errors:
        try:
            result = resolved_store.upload_file(
                source=manifest_path,
                relative_path="durable_output_manifest.json",
            )
            manifest_entry = {
                "relative_path": result.relative_path,
                "destination_uri": result.destination_uri,
                "size_bytes": result.size_bytes,
                "status": result.status,
            }
            manifest["files"].append(manifest_entry)
            _write_self_describing_manifest(manifest_path, manifest, manifest_entry)
            write_json_file(manifest_path, manifest)
            result = resolved_store.upload_file(
                source=manifest_path,
                relative_path="durable_output_manifest.json",
            )
            manifest_entry["destination_uri"] = result.destination_uri
            manifest_entry["size_bytes"] = result.size_bytes
        except Exception as exc:  # pragma: no cover - exact cloud/network exception varies.
            manifest["status"] = "failed"
            manifest["errors"].append(
                {
                    "category": "durable_output_manifest_upload_failed",
                    "message": str(exc),
                }
            )
            write_json_file(manifest_path, manifest)

    if manifest["status"] == "failed" and runtime.app_env == "cloud":
        raise DurableOutputError("Durable output upload failed.")
    return DurableOutputResult(
        store_name=resolved_store.store_name,
        manifest_path=manifest_path,
        manifest=manifest,
    )


def _resolve_store(
    *,
    runtime: RuntimeConfig,
    run_dir: Path,
    briefing_type: str,
    date_kst: str,
    store: DurableOutputStore | None,
) -> tuple[DurableOutputStore | None, dict[str, str] | None]:
    if store is not None:
        return store, None
    store_name = runtime.value("DURABLE_OUTPUT_STORE", "local").strip().lower() or "local"
    if store_name in {"off", "none", "local"}:
        return None, None

    namespace = _namespace(runtime=runtime, date_kst=date_kst, briefing_type=briefing_type)
    if store_name in {"file", "local_file"}:
        root = runtime.value("DURABLE_OUTPUT_FILE_DIR").strip()
        if not root:
            root = str(runtime.output_dir / "durable_outputs")
        return FileOutputStore(Path(root), namespace), None

    if store_name in {"gcs", "google_cloud_storage"}:
        bucket = runtime.value("DURABLE_OUTPUT_GCS_BUCKET").strip() or runtime.value("GCS_BUCKET").strip()
        if not bucket:
            return None, {
                "category": "durable_output_store_not_configured",
                "message": "DURABLE_OUTPUT_STORE=gcs requires DURABLE_OUTPUT_GCS_BUCKET or GCS_BUCKET.",
            }
        prefix = runtime.value("DURABLE_OUTPUT_GCS_PREFIX", DEFAULT_DURABLE_OUTPUT_PREFIX).strip()
        token = runtime.value("GOOGLE_OAUTH_ACCESS_TOKEN").strip() or None
        return (
            GcsOutputStore(
                bucket=bucket,
                prefix=prefix or DEFAULT_DURABLE_OUTPUT_PREFIX,
                namespace=namespace,
                token=token,
                timeout_seconds=runtime.llm_timeout_seconds,
            ),
            None,
        )

    return None, {
        "category": "durable_output_store_not_configured",
        "message": f"Unsupported DURABLE_OUTPUT_STORE: {store_name}.",
    }


def _artifact_files(run_dir: Path) -> list[Path]:
    if not run_dir.exists():
        return []
    files = [
        path
        for path in run_dir.rglob("*")
        if path.is_file()
        and path.name != "durable_output_manifest.json"
        and _should_upload(path)
    ]
    return sorted(files, key=lambda value: value.relative_to(run_dir).as_posix())


def _write_self_describing_manifest(
    manifest_path: Path,
    manifest: dict[str, Any],
    manifest_entry: dict[str, Any],
) -> None:
    manifest["file_count"] = len(manifest["files"])
    for _ in range(10):
        write_json_file(manifest_path, manifest)
        current_size = manifest_path.stat().st_size
        if manifest_entry["size_bytes"] == current_size:
            return
        manifest_entry["size_bytes"] = current_size
    write_json_file(manifest_path, manifest)


def _should_upload(path: Path) -> bool:
    return path.suffix.lower() in TEXT_EXTENSIONS


def _namespace(*, runtime: RuntimeConfig, date_kst: str, briefing_type: str) -> str:
    pieces = [date_kst, briefing_type]
    run_id = _run_namespace_id(runtime)
    if run_id:
        pieces.append(run_id)
    return "/".join(_sanitize_namespace(piece) for piece in pieces if piece)


def _run_namespace_id(runtime: RuntimeConfig) -> str:
    explicit = runtime.value("DURABLE_OUTPUT_RUN_ID").strip()
    if explicit:
        return explicit
    for name in (
        "CLOUD_RUN_EXECUTION",
        "CLOUD_RUN_JOB_EXECUTION",
        "K_SERVICE",
        "RUN_ID",
    ):
        value = runtime.value(name).strip()
        if value:
            return value
    return ""


def _sanitize_namespace(value: str) -> str:
    normalized = value.strip().replace("\\", "/")
    parts: list[str] = []
    for raw_part in normalized.split("/"):
        part = raw_part.strip()
        if not part or part in {".", ".."}:
            continue
        safe = "".join(
            ch if ch.isalnum() or ch in {"-", "_", ".", ":", " "} else "-"
            for ch in part
        )
        parts.append(safe)
    return "/".join(parts)


def _manifest(
    *,
    run_dir: Path,
    briefing_type: str,
    date_kst: str,
    as_of_kst: str,
    namespace: str,
    store_name: str,
    status: str,
    files: list[dict[str, Any]],
    errors: list[dict[str, str]],
) -> dict[str, Any]:
    return {
        "schema_version": DURABLE_OUTPUT_MANIFEST_SCHEMA_VERSION,
        "briefing_type": briefing_type,
        "date_kst": date_kst,
        "as_of_kst": as_of_kst,
        "namespace": namespace,
        "run_dir": str(run_dir),
        "store": store_name,
        "status": status,
        "file_count": len(files),
        "files": files,
        "errors": errors,
    }


def _content_type(path: Path) -> str:
    if path.suffix.lower() == ".json":
        return "application/json; charset=utf-8"
    if path.suffix.lower() in {".txt", ".md", ".log", ".csv"}:
        return "text/plain; charset=utf-8"
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"
