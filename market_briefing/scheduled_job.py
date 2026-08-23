from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .automation import AutomationSchedule, default_date_kst
from .collection_promotion import promote_collection_run
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import write_json_file
from .market_calendar import MarketCalendar, parse_date
from .operational_events import (
    emit_scheduled_operational_event,
    summarize_source_collection,
)
from .operational_trace import summarize_llm_trace
from .pipeline import run_briefing_pipeline
from .routing import ModelRouting
from .scheduled_persistence import persist_outputs_and_emit, persist_outputs_best_effort
from .source_collection import write_collection_skeleton
from .source_dataset_mapping import SourceDatasetMapping
from .source_registry import SourceRegistry
from .telegram_sender import send_telegram_from_run_dir
from .time_utils import now_kst, timezone_or_kst


SCHEDULED_JOB_MANIFEST_SCHEMA_VERSION = "scheduled_briefing_job_run.v1"


class ScheduledBriefingJobError(MarketBriefingError):
    """Raised when a scheduled briefing job cannot be executed."""


def run_scheduled_briefing_job(
    *,
    project_root: Path,
    schedule: AutomationSchedule,
    market_calendar: MarketCalendar,
    registry: SourceRegistry,
    dataset_mapping: SourceDatasetMapping,
    routing: ModelRouting,
    runtime: RuntimeConfig,
    briefing_type: str,
    output_dir: Path,
    date_kst: str | None = None,
    collector_mode: str = "planned",
    llm_mode: str = "sample",
    telegram_mode: str = "dry_run",
    due_only: bool = True,
    confirm_live_send: bool = False,
) -> dict[str, Any]:
    job = schedule.jobs_for_briefing(briefing_type)[0]
    run_date = date_kst or default_date_kst(schedule.timezone)
    as_of_kst = f"{run_date} {job['cutoff_time_kst']}"
    send_at_kst = f"{run_date} {job['send_time_kst']}"
    run_dir = output_dir / run_date / briefing_type
    calendar_due = market_calendar.schedule_due(
        str(job["schedule_label"]), parse_date(run_date)
    )
    evaluated_at_kst = now_kst(schedule.timezone)
    scheduled_send_at = _scheduled_send_datetime(
        send_at_kst,
        schedule.timezone,
    )
    time_due = evaluated_at_kst >= scheduled_send_at
    due = calendar_due and time_due

    manifest: dict[str, Any] = {
        "schema_version": SCHEDULED_JOB_MANIFEST_SCHEMA_VERSION,
        "briefing_type": briefing_type,
        "date_kst": run_date,
        "as_of_kst": as_of_kst,
        "send_at_kst": send_at_kst,
        "evaluated_at_kst": evaluated_at_kst.strftime("%Y-%m-%d %H:%M:%S%z"),
        "started_at_utc": _utc_now(),
        "timezone": schedule.timezone,
        "collector_mode": collector_mode,
        "llm_mode": llm_mode,
        "llm_run_call_budget": runtime.llm_run_call_budget,
        "telegram_mode": telegram_mode,
        "due_only": due_only,
        "calendar_due": calendar_due,
        "time_due": time_due,
        "schedule_due": due,
        "status": "started",
        "run_dir": str(run_dir),
        "durable_output_namespace": "",
        "steps": [],
        "errors": [],
    }

    if due_only and not due:
        manifest["status"] = "skipped_not_due"
        manifest["completed_at_utc"] = _utc_now()
        gate_name = "calendar_gate" if not calendar_due else "send_time_gate"
        manifest["steps"].append(
            {
                "name": gate_name,
                "status": "skipped_not_due",
            }
        )
        write_json_file(run_dir / "scheduled_job_run_manifest.json", manifest)
        persist_outputs_and_emit(
            run_dir=run_dir,
            runtime=runtime,
            manifest=manifest,
        )
        return manifest

    try:
        collection = write_collection_skeleton(
            registry=registry,
            briefing_type=briefing_type,
            as_of_kst=as_of_kst,
            output_dir=output_dir,
            write_raw_stubs=True,
            collector_mode=collector_mode,
            runtime=runtime,
            dataset_mapping=dataset_mapping,
        )
        manifest["steps"].append(
            {
                "name": "collect_sources",
                "status": "completed",
                "collection_manifest": str(collection.manifest_path),
                **summarize_source_collection(collection.manifest),
            }
        )

        promotion = promote_collection_run(
            run_dir=collection.run_dir,
            schedule=schedule,
            dataset_mapping=dataset_mapping,
        )
        manifest["steps"].append(
            {
                "name": "promote_collection",
                "status": "completed",
                "briefing_input": str(promotion.input_path),
            }
        )

        pipeline_summary = run_briefing_pipeline(
            project_root=project_root,
            fixture_path=promotion.input_path,
            runtime=runtime,
            routing=routing,
            output_dir=output_dir,
            llm_mode=llm_mode,
        )
        manifest.update(summarize_llm_trace(Path(str(pipeline_summary["run_dir"]))))
        manifest["steps"].append(
            {
                "name": "run_pipeline",
                "status": "completed",
                "run_dir": pipeline_summary["run_dir"],
                "quality_score": pipeline_summary["quality_score"],
                "professional_quality_score": pipeline_summary["professional_quality_score"],
                "delivery_decision": pipeline_summary["delivery_decision"],
            }
        )

        telegram_result = send_telegram_from_run_dir(
            run_dir=Path(str(pipeline_summary["run_dir"])),
            runtime=runtime,
            mode=telegram_mode,
            confirm_live_send=confirm_live_send,
        )
        telegram_manifest = telegram_result.manifest
        manifest["steps"].append(
            {
                "name": "send_telegram",
                "status": telegram_manifest["dispatch_status"],
                "manifest": str(telegram_result.manifest_path),
                "dispatch_decision": telegram_manifest["dispatch_decision"],
                "api_call_performed": telegram_manifest["api_call_performed"],
            }
        )
        manifest["status"] = _status_from_telegram(telegram_manifest)
    except Exception as exc:  # noqa: BROAD_EXCEPT_OK - top-level job boundary records and re-raises.
        manifest["status"] = "failed"
        manifest["completed_at_utc"] = _utc_now()
        manifest.update(summarize_llm_trace(run_dir))
        manifest["errors"].append(
            {
                "category": "scheduled_job_error",
                "error_type": exc.__class__.__name__,
            }
        )
        write_json_file(run_dir / "scheduled_job_run_manifest.json", manifest)
        persist_outputs_best_effort(
            run_dir=run_dir,
            runtime=runtime,
            manifest=manifest,
        )
        emit_scheduled_operational_event(manifest)
        raise

    manifest["completed_at_utc"] = _utc_now()
    write_json_file(run_dir / "scheduled_job_run_manifest.json", manifest)
    persist_outputs_and_emit(
        run_dir=run_dir,
        runtime=runtime,
        manifest=manifest,
    )
    return manifest


def _scheduled_send_datetime(value: str, timezone_name: str) -> datetime:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d %H:%M")
    except ValueError as exc:
        raise ScheduledBriefingJobError(
            f"Invalid scheduled send time: {value!r}."
        ) from exc
    return parsed.replace(tzinfo=timezone_or_kst(timezone_name))


def _status_from_telegram(telegram_manifest: dict[str, Any]) -> str:
    dispatch_status = str(telegram_manifest.get("dispatch_status", ""))
    dispatch_decision = str(telegram_manifest.get("dispatch_decision", ""))
    if dispatch_status in {"failed"}:
        return "failed"
    if dispatch_decision == "repair_required":
        return "repair_required"
    if dispatch_decision in {"blocked_by_safety", "blocked_by_policy"}:
        return "blocked"
    if dispatch_decision == "do_not_send":
        return "skipped"
    if dispatch_status == "partial_sent":
        return "partial_sent"
    return "completed"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")
