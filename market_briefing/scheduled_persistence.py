from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from .config import RuntimeConfig
from .durable_output_models import DurableOutputResult
from .durable_outputs import persist_run_outputs
from .errors import MarketBriefingError
from .json_types import JsonObject
from .jsonio import write_json_file
from .operational_events import emit_scheduled_operational_event

PostPersistenceHook = Callable[[DurableOutputResult], None]


def persist_outputs_and_emit(
    *,
    run_dir: Path,
    runtime: RuntimeConfig,
    manifest: JsonObject,
    post_persistence: PostPersistenceHook | None = None,
) -> None:
    try:
        final_result = _persist_outputs(
            run_dir=run_dir,
            runtime=runtime,
            manifest=manifest,
        )
    except (MarketBriefingError, OSError) as exc:
        manifest["status"] = "failed"
        manifest["completed_at_utc"] = _utc_now()
        errors = manifest.get("errors")
        if isinstance(errors, list):
            errors.append(
                {
                    "category": "durable_output_upload_failed",
                    "error_type": exc.__class__.__name__,
                }
            )
        write_json_file(run_dir / "scheduled_job_run_manifest.json", manifest)
        emit_scheduled_operational_event(manifest)
        raise
    if final_result is not None and post_persistence is not None:
        post_persistence(final_result)
    emit_scheduled_operational_event(manifest)


def persist_outputs_best_effort(
    *,
    run_dir: Path,
    runtime: RuntimeConfig,
    manifest: JsonObject,
) -> None:
    try:
        _ = _persist_outputs(run_dir=run_dir, runtime=runtime, manifest=manifest)
    except (MarketBriefingError, OSError) as exc:
        errors = manifest.get("errors")
        if isinstance(errors, list):
            errors.append(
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
    manifest: JsonObject,
) -> DurableOutputResult | None:
    first = persist_run_outputs(
        run_dir=run_dir,
        runtime=runtime,
        briefing_type=str(manifest["briefing_type"]),
        date_kst=str(manifest["date_kst"]),
        as_of_kst=str(manifest["as_of_kst"]),
    )
    if first is None:
        return None
    manifest["durable_output_namespace"] = first.manifest["namespace"]
    manifest["durable_output_store"] = first.manifest["store"]
    steps = manifest.get("steps")
    if isinstance(steps, list):
        steps.append(
            {
                "name": "persist_outputs",
                "status": first.manifest["status"],
                "store": first.manifest["store"],
                "namespace": first.manifest["namespace"],
                "manifest": str(first.manifest_path),
                "file_count": first.manifest["file_count"],
            }
        )
    write_json_file(run_dir / "scheduled_job_run_manifest.json", manifest)
    return persist_run_outputs(
        run_dir=run_dir,
        runtime=runtime,
        briefing_type=str(manifest["briefing_type"]),
        date_kst=str(manifest["date_kst"]),
        as_of_kst=str(manifest["as_of_kst"]),
    )


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")
