from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

from .errors import MarketBriefingError
from .json_types import JsonObject
from .jsonio import write_json_file
from .llm_budget import REGULAR_BRIEFING_REPAIR_CALL_BUDGET
from .market_calendar import MarketCalendar, load_market_calendar
from .phase15bb_closeout import generate_phase15bb_closeout_plan
from .phase15bb_scripts import (
    PHASE15BB_JOBS,
    Phase15BBScriptContext,
    Phase15BBScripts,
    build_phase15bb_scripts,
)


PHASE15BB_SCHEMA_VERSION = "phase15bb_cloud_task_plan.v1"
PHASE15BB_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15bb_cloud_task_retry"
PHASE15BB_LIVE_MAX_RETRIES: Final = 1
PHASE15BB_SAFE_MAX_RETRIES: Final = 0


class Phase15BBCloudTaskPlanError(MarketBriefingError):
    """Raised when the cloud-native retry plan is unsafe."""


@dataclass(frozen=True, slots=True)
class Phase15BBCloudTaskRequest:
    date_kst: str
    output_dir: Path
    project_id: str
    region: str
    durable_output_bucket: str
    expected_image: str
    service_account: str
    queue_name: str = "market-briefing-phase15bb"
    live_budget: int = REGULAR_BRIEFING_REPAIR_CALL_BUDGET
    safe_budget: int = 2
    live_max_retries: int = PHASE15BB_LIVE_MAX_RETRIES
    safe_max_retries: int = PHASE15BB_SAFE_MAX_RETRIES


def generate_phase15bb_cloud_task_plan(
    request: Phase15BBCloudTaskRequest,
    market_calendar: MarketCalendar,
) -> JsonObject:
    _validate_request(request, market_calendar)
    report_dir = (request.output_dir / request.date_kst).resolve()
    task_id = f"phase15bb-closing-{request.date_kst.replace('-', '')}"
    scripts = build_phase15bb_scripts(
        Phase15BBScriptContext(
            date_kst=request.date_kst,
            project_id=request.project_id,
            region=request.region,
            durable_output_bucket=request.durable_output_bucket,
            expected_image=request.expected_image,
            service_account=request.service_account,
            queue_name=request.queue_name,
            task_id=task_id,
            live_budget=request.live_budget,
            safe_budget=request.safe_budget,
            live_max_retries=request.live_max_retries,
            safe_max_retries=request.safe_max_retries,
        )
    )
    report: JsonObject = {
        "schema_version": PHASE15BB_SCHEMA_VERSION,
        "phase": "phase15bb_cloud_native_closing_retry",
        "date_kst": request.date_kst,
        "timezone": "Asia/Seoul",
        "gcp_execution": False,
        "telegram_api_execution": False,
        "windows_task_dependency": False,
        "scheduler_isolation_required": True,
        "summary": {
            "overall_status": "READY_FOR_APPROVAL",
            "target_count": 1,
            "default_job_count": len(PHASE15BB_JOBS),
            "operator_approval_required": True,
            "broad_live_telegram_closed": True,
        },
        "target": {
            "briefing_type": "closing_briefing",
            "cloud_run_job": "market-briefing-closing-briefing",
            "execution_method": "cloud_tasks_http_one_shot",
            "send_time_kst": "16:20",
            "llm_mode": "live",
            "llm_run_call_budget": request.live_budget,
            "llm_max_retries": request.live_max_retries,
            "telegram_mode": "dry_run",
            "task_id": task_id,
            "queue_name": request.queue_name,
        },
        "safe_defaults": {
            "job_count": len(PHASE15BB_JOBS),
            "llm_mode": "sample",
            "llm_run_call_budget": request.safe_budget,
            "llm_max_retries": request.safe_max_retries,
            "telegram_mode": "dry_run",
        },
        "approval_gates": [
            "normalize_all_jobs_to_sample_budget2_dry_run",
            "grant_job_scoped_run_with_overrides_permission",
            "create_cloud_tasks_queue_if_missing",
            "pause_only_closing_scheduler",
            "schedule_one_shot_task",
            "resume_closing_scheduler_and_remove_override_permission",
        ],
        "request": asdict(request) | {"output_dir": str(request.output_dir)},
        "artifacts": _artifact_paths(report_dir),
    }
    _write_artifacts(
        report_dir,
        report,
        scripts,
        request.live_budget,
        request.live_max_retries,
    )
    generate_phase15bb_closeout_plan(
        date_kst=request.date_kst,
        output_dir=request.output_dir,
        project_id=request.project_id,
        region=request.region,
    )
    return report


def _validate_request(
    request: Phase15BBCloudTaskRequest,
    market_calendar: MarketCalendar,
) -> None:
    if not market_calendar.is_business_day(request.date_kst):
        raise Phase15BBCloudTaskPlanError("Phase 15BB date must be a business day")
    if (
        request.live_budget < REGULAR_BRIEFING_REPAIR_CALL_BUDGET
        or request.safe_budget != 2
        or request.live_max_retries != PHASE15BB_LIVE_MAX_RETRIES
        or request.safe_max_retries != PHASE15BB_SAFE_MAX_RETRIES
    ):
        raise Phase15BBCloudTaskPlanError(
            "Phase 15BB requires live budget >=10, live retries 1, "
            "safe budget 2, and safe retries 0"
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
        raise Phase15BBCloudTaskPlanError("Phase 15BB requires an immutable phase15 image")
    expected_suffix = f"@{request.project_id}.iam.gserviceaccount.com"
    if not request.service_account.endswith(expected_suffix):
        raise Phase15BBCloudTaskPlanError("Phase 15BB service account must belong to the project")


def _override_body(live_budget: int, live_max_retries: int) -> JsonObject:
    return {
        "overrides": {
            "containerOverrides": [
                {
                    "env": [
                        {"name": "LLM_MODE", "value": "live"},
                        {"name": "LLM_RUN_CALL_BUDGET", "value": str(live_budget)},
                        {"name": "LLM_MAX_RETRIES", "value": str(live_max_retries)},
                        {"name": "TELEGRAM_MODE", "value": "dry_run"},
                    ]
                }
            ]
        }
    }


def _artifact_paths(report_dir: Path) -> JsonObject:
    return {
        key: str(report_dir / filename)
        for key, filename in _artifact_names().items()
    }


def _artifact_names() -> dict[str, str]:
    return {
        "report_json": "phase15bb_cloud_task_plan.json",
        "report_md": "phase15bb_cloud_task_plan.md",
        "override_body": "cloud_run_override_request.json",
        "current_state": "gcloud_15bb_current_state.dry_run.ps1",
        "normalize_defaults": "gcloud_15bb_normalize_defaults.operator_run.ps1",
        "post_normalization_precheck": "gcloud_15bb_post_normalization_precheck.dry_run.ps1",
        "cloud_tasks_setup": "gcloud_15bb_cloud_tasks_setup.operator_run.ps1",
        "isolate_closing_scheduler": "gcloud_15bb_isolate_closing_scheduler.operator_run.ps1",
        "schedule_one_shot": "gcloud_15bb_schedule_one_shot.operator_run.ps1",
        "status": "gcloud_15bb_status.dry_run.ps1",
        "manifest_fetch": "gcloud_15bb_manifest_fetch.dry_run.ps1",
        "verify": "gcloud_15bb_verify.dry_run.ps1",
        "iam_cleanup": "gcloud_15bb_iam_cleanup.operator_run.ps1",
        "closeout_with_cleanup": "gcloud_15bb_closeout_with_cleanup.operator_run.ps1",
        "closeout_plan": "phase15bb_closeout_plan.json",
        "closeout_snapshot": "gcloud_15bb_closeout_snapshot.dry_run.ps1",
        "closeout_verify": "phase15bb_closeout_verify.dry_run.ps1",
    }


def _write_artifacts(
    report_dir: Path,
    report: JsonObject,
    scripts: Phase15BBScripts,
    live_budget: int,
    live_max_retries: int,
) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15bb_cloud_task_plan.json", report)
    write_json_file(
        report_dir / "cloud_run_override_request.json",
        _override_body(live_budget, live_max_retries),
    )
    contents = {
        "gcloud_15bb_current_state.dry_run.ps1": scripts.current_state,
        "gcloud_15bb_normalize_defaults.operator_run.ps1": scripts.normalize_defaults,
        "gcloud_15bb_post_normalization_precheck.dry_run.ps1": scripts.post_normalization_precheck,
        "gcloud_15bb_cloud_tasks_setup.operator_run.ps1": scripts.cloud_tasks_setup,
        "gcloud_15bb_isolate_closing_scheduler.operator_run.ps1": scripts.isolate_closing_scheduler,
        "gcloud_15bb_schedule_one_shot.operator_run.ps1": scripts.schedule_one_shot,
        "gcloud_15bb_status.dry_run.ps1": scripts.status,
        "gcloud_15bb_manifest_fetch.dry_run.ps1": scripts.manifest_fetch,
        "gcloud_15bb_verify.dry_run.ps1": scripts.verify,
        "gcloud_15bb_iam_cleanup.operator_run.ps1": scripts.iam_cleanup,
        "gcloud_15bb_closeout_with_cleanup.operator_run.ps1": scripts.closeout_with_cleanup,
    }
    for filename, content in contents.items():
        (report_dir / filename).write_text(content, encoding="utf-8")
    (report_dir / "phase15bb_cloud_task_plan.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )


def _render_markdown(report: JsonObject) -> str:
    target = report["target"]
    return "\n".join(
        [
            "# Phase 15BB Cloud-native Closing Retry",
            "",
            "- Status: `READY_FOR_APPROVAL`",
            f"- Date: `{report['date_kst']}` KST",
            f"- Target: `{target['briefing_type']}` only",
            "- Trigger: one-shot Cloud Tasks request with execution overrides",
            "- Base Jobs: `sample / budget2 / Telegram dry_run`",
            (
                "- Target execution: "
                f"`live / budget{target['llm_run_call_budget']} / "
                f"retries{target['llm_max_retries']} / Telegram dry_run`"
            ),
            "- Windows Task Scheduler dependency: none",
            "- The regular closing Scheduler must be paused to prevent a duplicate sample run.",
            "- Plan generation performed no GCP or Telegram call.",
            "",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a Phase 15BB cloud-native retry plan")
    parser.add_argument("--date-kst", required=True)
    parser.add_argument("--expected-image", required=True)
    parser.add_argument("--service-account", required=True)
    parser.add_argument("--output-dir", default=str(PHASE15BB_DEFAULT_OUTPUT_DIR))
    parser.add_argument("--project-id", default="marketsignalnote-v2")
    parser.add_argument("--region", default="asia-northeast3")
    parser.add_argument(
        "--durable-output-bucket",
        default="marketsignalnote-v2-briefing-artifacts",
    )
    parser.add_argument(
        "--live-budget",
        type=int,
        default=REGULAR_BRIEFING_REPAIR_CALL_BUDGET,
    )
    parser.add_argument(
        "--live-max-retries",
        type=int,
        default=PHASE15BB_LIVE_MAX_RETRIES,
    )
    args = parser.parse_args()
    calendar = load_market_calendar(Path("configs") / "market_calendar.example.json")
    report = generate_phase15bb_cloud_task_plan(
        Phase15BBCloudTaskRequest(
            date_kst=args.date_kst,
            output_dir=Path(args.output_dir),
            project_id=args.project_id,
            region=args.region,
            durable_output_bucket=args.durable_output_bucket,
            expected_image=args.expected_image,
            service_account=args.service_account,
            live_budget=args.live_budget,
            live_max_retries=args.live_max_retries,
        ),
        calendar,
    )
    print(f"phase15bb_report: {report['artifacts']['report_json']}")
    print(f"overall_status: {report['summary']['overall_status']}")
    print("gcp_execution: False")
    print("telegram_api_execution: False")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
