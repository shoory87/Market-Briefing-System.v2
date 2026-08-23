from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import write_json_file
from .llm_budget import REGULAR_BRIEFING_REPAIR_CALL_BUDGET
from .market_calendar import MarketCalendar
from .phase15ba_scripts import Phase15BAScriptContext, build_phase15ba_cloud_scripts
from .phase15ba_windows import Phase15BAWindowsContext, build_phase15ba_windows_scripts


PHASE15BA_SCHEMA_VERSION = "phase15ba_scheduled_closing_plan.v1"
PHASE15BA_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15ba_scheduled_closing"


class Phase15BAScheduledClosingError(MarketBriefingError):
    """Raised when the limited scheduled closing window is unsafe."""


@dataclass(frozen=True, slots=True)
class Phase15BAScheduledClosingRequest:
    date_kst: str
    output_dir: Path
    project_id: str
    region: str
    durable_output_bucket: str
    expected_image: str
    live_budget: int = REGULAR_BRIEFING_REPAIR_CALL_BUDGET
    restore_budget: int = 2


def generate_phase15ba_scheduled_closing_plan(
    request: Phase15BAScheduledClosingRequest,
    market_calendar: MarketCalendar,
) -> dict[str, Any]:
    _validate_request(request, market_calendar)
    report_dir = (request.output_dir / request.date_kst).resolve()
    project_root = Path.cwd().resolve()
    cloud_scripts = build_phase15ba_cloud_scripts(
        Phase15BAScriptContext(
            date_kst=request.date_kst,
            project_id=request.project_id,
            region=request.region,
            durable_output_bucket=request.durable_output_bucket,
            expected_image=request.expected_image,
            live_budget=request.live_budget,
            restore_budget=request.restore_budget,
        )
    )
    windows_scripts = build_phase15ba_windows_scripts(
        Phase15BAWindowsContext(
            date_kst=request.date_kst,
            report_dir=report_dir,
            project_root=project_root,
        )
    )
    artifacts = _artifact_paths(report_dir)
    report: dict[str, Any] = {
        "schema_version": PHASE15BA_SCHEMA_VERSION,
        "phase": "phase15ba_scheduled_closing_live_llm_dry_run",
        "date_kst": request.date_kst,
        "timezone": "Asia/Seoul",
        "gcp_execution": False,
        "telegram_api_execution": False,
        "windows_task_registration_performed": False,
        "summary": {
            "overall_status": "READY_FOR_OPERATOR_APPROVAL",
            "operator_approval_received": False,
            "target_count": 1,
            "broad_live_telegram_closed": True,
        },
        "target": {
            "briefing_type": "closing_briefing",
            "cloud_run_job": "market-briefing-closing-briefing",
            "scheduler_job": "scheduler-market-briefing-closing-briefing",
            "send_time_kst": "16:20",
            "prepare_time_kst": "16:10",
            "restore_time_kst": "16:35",
            "verify_time_kst": "16:40",
            "failsafe_time_kst": "17:05",
            "llm_mode": "live",
            "llm_run_call_budget": request.live_budget,
            "telegram_mode": "dry_run",
            "expected_image": request.expected_image,
        },
        "restore_contract": {
            "llm_mode": "sample",
            "llm_run_call_budget": request.restore_budget,
            "telegram_mode": "dry_run",
        },
        "request": asdict(request) | {"output_dir": str(request.output_dir)},
        "artifacts": artifacts,
    }
    _write_artifacts(report_dir, report, cloud_scripts, windows_scripts)
    return report


def _validate_request(
    request: Phase15BAScheduledClosingRequest,
    market_calendar: MarketCalendar,
) -> None:
    if not market_calendar.is_business_day(request.date_kst):
        raise Phase15BAScheduledClosingError("Phase 15BA date must be a business day")
    if (
        request.live_budget < REGULAR_BRIEFING_REPAIR_CALL_BUDGET
        or request.restore_budget != 2
    ):
        raise Phase15BAScheduledClosingError(
            "Phase 15BA requires repair-capable live budget >=10 and restore budget 2"
        )
    image_prefix = (
        f"{request.region}-docker.pkg.dev/{request.project_id}/market-briefing/"
        "market-briefing-system-v2:"
    )
    image_tag = request.expected_image.removeprefix(image_prefix)
    if (
        not request.expected_image.startswith(image_prefix)
        or image_tag == request.expected_image
        or image_tag == "latest"
        or not image_tag.startswith("phase15")
    ):
        raise Phase15BAScheduledClosingError(
            "Phase 15BA requires an immutable project Artifact Registry image"
        )


def _artifact_paths(report_dir: Path) -> dict[str, str]:
    names = _artifact_names()
    return {key: str(report_dir / name) for key, name in names.items()}


def _artifact_names() -> dict[str, str]:
    return {
        "report_json": "phase15ba_scheduled_closing_plan.json",
        "report_md": "phase15ba_scheduled_closing_plan.md",
        "precheck": "gcloud_15ba_precheck.dry_run.ps1",
        "prepare": "gcloud_15ba_prepare_closing_live_llm.operator_run.ps1",
        "restore": "gcloud_15ba_restore_closing_defaults.operator_run.ps1",
        "manifest_fetch": "gcloud_15ba_manifest_fetch.dry_run.ps1",
        "task_register": "gcloud_15ba_windows_task_register.operator_run.ps1",
        "task_status": "gcloud_15ba_windows_task_status.dry_run.ps1",
        "task_unregister": "gcloud_15ba_windows_task_unregister.operator_run.ps1",
        "prepare_wrapper": "windows_task_15ba_1610_prepare.operator_run.ps1",
        "restore_wrapper": "windows_task_15ba_1635_restore.operator_run.ps1",
        "fetch_verify_wrapper": "windows_task_15ba_1640_fetch_verify.dry_run.ps1",
        "failsafe_wrapper": "windows_task_15ba_1705_restore_failsafe.operator_run.ps1",
    }


def _write_artifacts(report_dir: Path, report: dict[str, Any], cloud: Any, windows: Any) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15ba_scheduled_closing_plan.json", report)
    contents = {
        "gcloud_15ba_precheck.dry_run.ps1": cloud.precheck,
        "gcloud_15ba_prepare_closing_live_llm.operator_run.ps1": cloud.prepare,
        "gcloud_15ba_restore_closing_defaults.operator_run.ps1": cloud.restore,
        "gcloud_15ba_manifest_fetch.dry_run.ps1": cloud.manifest_fetch,
        "gcloud_15ba_windows_task_register.operator_run.ps1": windows.register,
        "gcloud_15ba_windows_task_status.dry_run.ps1": windows.status,
        "gcloud_15ba_windows_task_unregister.operator_run.ps1": windows.unregister,
        "windows_task_15ba_1610_prepare.operator_run.ps1": windows.prepare_wrapper,
        "windows_task_15ba_1635_restore.operator_run.ps1": windows.restore_wrapper,
        "windows_task_15ba_1640_fetch_verify.dry_run.ps1": windows.fetch_verify_wrapper,
        "windows_task_15ba_1705_restore_failsafe.operator_run.ps1": windows.failsafe_wrapper,
    }
    for filename, content in contents.items():
        (report_dir / filename).write_text(content, encoding="utf-8")
    (report_dir / "phase15ba_scheduled_closing_plan.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )


def _render_markdown(report: dict[str, Any]) -> str:
    target = report["target"]
    return "\n".join(
        [
            "# Phase 15BA Scheduled Closing Live-LLM Dry-run",
            "",
            "- Status: `READY_FOR_OPERATOR_APPROVAL`",
            f"- Date: `{report['date_kst']}` KST",
            f"- Target: `{target['briefing_type']}` only",
            f"- Live LLM repair-capable budget: `{target['llm_run_call_budget']}`",
            "- Telegram: `dry_run`; API calls are forbidden",
            "- Prepare: 16:10, scheduled run: 16:20",
            "- Restore: 16:35, verify: 16:40, failsafe: 17:05",
            "- The prepare task refuses execution outside 16:05-16:18:59 KST.",
            "- Existing same-name Windows tasks are never overwritten.",
            "",
        ]
    )
