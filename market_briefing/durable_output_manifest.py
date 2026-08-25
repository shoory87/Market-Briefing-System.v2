from __future__ import annotations

from pathlib import Path
from typing import Final

from .config import RuntimeConfig
from .durable_output_stores import sanitize_namespace
from .json_types import JsonObject, JsonValue
from .jsonio import write_json_file

DURABLE_OUTPUT_MANIFEST_SCHEMA_VERSION: Final = "durable_output_manifest.v1"
DEFAULT_DURABLE_OUTPUT_PREFIX: Final = "scheduled_outputs"
TEXT_EXTENSIONS: Final = frozenset((".json", ".txt", ".md", ".csv", ".log"))


def artifact_files(run_dir: Path) -> list[Path]:
    if not run_dir.exists():
        return []
    return sorted(
        (
            path
            for path in run_dir.rglob("*")
            if path.is_file()
            and path.name != "durable_output_manifest.json"
            and path.suffix.lower() in TEXT_EXTENSIONS
        ),
        key=lambda value: value.relative_to(run_dir).as_posix(),
    )


def write_self_describing_manifest(
    manifest_path: Path,
    manifest: JsonObject,
    manifest_entry: JsonObject,
) -> None:
    files = manifest.get("files")
    manifest["file_count"] = len(files) if isinstance(files, list) else 0
    for _ in range(10):
        write_json_file(manifest_path, manifest)
        size = manifest_path.stat().st_size
        if manifest_entry.get("size_bytes") == size:
            return
        manifest_entry["size_bytes"] = size
    write_json_file(manifest_path, manifest)


def output_namespace(
    *, runtime: RuntimeConfig, date_kst: str, briefing_type: str
) -> str:
    pieces = [date_kst, briefing_type]
    run_id = run_namespace_id(runtime)
    if run_id:
        pieces.append(run_id)
    return "/".join(sanitize_namespace(piece) for piece in pieces if piece)


def run_namespace_id(runtime: RuntimeConfig) -> str:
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


def build_manifest(
    *,
    run_dir: Path,
    briefing_type: str,
    date_kst: str,
    as_of_kst: str,
    namespace: str,
    store_name: str,
    status: str,
    files: list[JsonObject],
    errors: list[JsonObject],
) -> JsonObject:
    file_values: list[JsonValue] = [item for item in files]
    error_values: list[JsonValue] = [item for item in errors]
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
        "files": file_values,
        "errors": error_values,
    }
