from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import RuntimeConfig
from .durable_outputs import persist_run_outputs
from .errors import MarketBriefingError
from .jsonio import write_json_file
from .operational_events import emit_scheduled_operational_event


def persist_outputs_and_emit(
    *,
    run_dir: Path,
    runtime: RuntimeConfig,
    manifest: dict[str, Any],
) -> None:
    try:
        _persist_outputs(run_dir=run_dir, runtime=runtime, manifest=manifest)
    except (MarketBriefingError, OSError) as exc:
        manifest["status"] = "failed"
        manifest["completed_at_utc"] = _utc_now()
        manifest["errors"].append(
            {
                "category": "durable_output_upload_failed",
                "error_type": exc.__class__.__name__,
            }
        )
        write_json_file(run_dir / "scheduled_job_run_manifest.json", manifest)
        emit_scheduled_operational_event(manifest)
        raise
    emit_scheduled_operational_event(manifest)


def persist_outputs_best_effort(
    *,
    run_dir: Path,
    runtime: RuntimeConfig,
    manifest: dict[str, Any],
) -> None:
    try:
        _persist_outputs(run_dir=run_dir, runtime=runtime, manifest=manifest)
    except (MarketBriefingError, OSError) as exc:
        manifest["errors"].append(
            {
                "category": "durable_output_upload_failed",
                "error_type": exc.__class__.__name__,
            }
        )
        write_json_file(run_dir / "scheduled_job_run_manifest.json", manifest)


def _persist_outputs(
    *,
    run_dir: Path,
    runtime: RuntimeConfig,
    manifest: dict[str, Any],
) -> None:
    result = persist_run_outputs(
        run_dir=run_dir,
        runtime=runtime,
        briefing_type=str(manifest["briefing_type"]),
        date_kst=str(manifest["date_kst"]),
        as_of_kst=str(manifest["as_of_kst"]),
    )
    if result is None:
        return
    manifest["durable_output_namespace"] = result.manifest["namespace"]
    manifest["durable_output_store"] = result.manifest["store"]
    manifest["steps"].append(
        {
            "name": "persist_outputs",
            "status": result.manifest["status"],
            "store": result.manifest["store"],
            "namespace": result.manifest["namespace"],
            "manifest": str(result.manifest_path),
            "file_count": result.manifest["file_count"],
        }
    )
    write_json_file(run_dir / "scheduled_job_run_manifest.json", manifest)
    persist_run_outputs(
        run_dir=run_dir,
        runtime=runtime,
        briefing_type=str(manifest["briefing_type"]),
        date_kst=str(manifest["date_kst"]),
        as_of_kst=str(manifest["as_of_kst"]),
    )


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")
