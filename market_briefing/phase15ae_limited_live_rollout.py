from __future__ import annotations

from pathlib import Path
from typing import Any

from .automation import AutomationSchedule, build_automation_plan
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .market_calendar import MarketCalendar
from .phase15ae_windows_tasks import (
    phase15ae_windows_task_artifacts,
    write_phase15ae_windows_task_artifacts,
)


PHASE15AE_REPORT_SCHEMA_VERSION = "phase15ae_limited_live_rollout_plan.v1"
PHASE15AE_VERIFICATION_SCHEMA_VERSION = "phase15ae_limited_live_rollout_verification.v1"
PHASE15AE_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15ae_limited_live_rollout"
PHASE15AE_STAGE = "phase15ae_limited_scheduled_live_rollout_plan"
PHASE15AE_VERIFICATION_STAGE = "phase15ae_limited_scheduled_live_rollout_verification"
PHASE15AE_DEFAULT_TARGET_BRIEFINGS = (
    "morning_intraday_briefing",
    "afternoon_briefing",
    "closing_briefing",
)
PHASE15AE_DEFAULT_PHASE15H_REPORT = Path(
    "outputs/phase15ac_afternoon_provider_rerun_plan/2026-06-19/"
    "phase15h_first_window_verification_report.json"
)
PHASE15AE_DEFAULT_PHASE15I_REPORT = Path(
    "outputs/phase15ac_afternoon_provider_rerun_plan/2026-06-19/"
    "phase15i_pre_live_security_gate_report.json"
)
PHASE15AE_DEFAULT_PHASE15AD_VERIFICATION_REPORT = Path(
    "outputs/phase15ad_live_canary_plan/2026-06-22/"
    "phase15ad_live_canary_verification_report.json"
)


class Phase15AELimitedLiveRolloutError(MarketBriefingError):
    """Raised when Phase 15AE limited live rollout planning is invalid."""


class Phase15AELimitedLiveRolloutVerificationError(MarketBriefingError):
    """Raised when Phase 15AE limited live rollout verification is invalid."""


def generate_phase15ae_limited_live_rollout_plan(
    *,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    runtime: RuntimeConfig,
    market_calendar: MarketCalendar | None = None,
    target_briefing_types: tuple[str, ...] = PHASE15AE_DEFAULT_TARGET_BRIEFINGS,
    phase15h_report_path: Path = PHASE15AE_DEFAULT_PHASE15H_REPORT,
    phase15i_report_path: Path = PHASE15AE_DEFAULT_PHASE15I_REPORT,
    phase15ad_verification_report_path: Path = PHASE15AE_DEFAULT_PHASE15AD_VERIFICATION_REPORT,
    schedule_path: str | None = None,
    durable_output_bucket: str | None = None,
    llm_run_call_budget: int = 8,
    restore_llm_run_call_budget: int = 2,
    llm_timeout_seconds: int = 120,
    restore_llm_timeout_seconds: int = 60,
) -> dict[str, Any]:
    resolved_date = date_kst.strip()
    if not resolved_date:
        raise Phase15AELimitedLiveRolloutError("date_kst is required for Phase 15AE.")
    _validate_target_briefings(schedule=schedule, target_briefing_types=target_briefing_types)
    if (
        llm_run_call_budget < 0
        or restore_llm_run_call_budget < 0
        or llm_timeout_seconds < 0
        or restore_llm_timeout_seconds < 0
    ):
        raise Phase15AELimitedLiveRolloutError("LLM budgets and timeouts must be non-negative.")

    config = _runtime_config(runtime, durable_output_bucket=durable_output_bucket)
    plan = build_automation_plan(
        schedule=schedule,
        date_kst=resolved_date,
        output_dir=output_dir,
        market_calendar=market_calendar,
        due_only=False,
        llm_mode="live",
        collector_mode="live",
        schedule_path=schedule_path,
    )
    target_set = set(target_briefing_types)
    all_jobs = [
        _scheduled_job_spec(
            job=job,
            config=config,
            date_kst=resolved_date,
            is_target=str(job["briefing_type"]) in target_set,
        )
        for job in plan["jobs"]
        if job.get("enabled")
    ]
    target_jobs = [job for job in all_jobs if job["briefing_type"] in target_set]
    non_target_jobs = [job for job in all_jobs if job["briefing_type"] not in target_set]

    phase15h_report = _load_report(phase15h_report_path)
    phase15i_report = _load_report(phase15i_report_path)
    phase15ad_report = _load_report(phase15ad_verification_report_path)
    checks = [
        _runtime_metadata_check(config),
        _target_jobs_check(target_jobs=target_jobs, target_briefing_types=target_briefing_types),
        _target_due_check(target_jobs),
        _phase15h_evidence_check(phase15h_report_path, phase15h_report),
        _phase15i_security_check(phase15i_report_path, phase15i_report),
        _phase15ad_canary_check(phase15ad_verification_report_path, phase15ad_report),
        _live_boundary_check(),
    ]
    summary = _summary(
        checks=checks,
        target_jobs=target_jobs,
        non_target_jobs=non_target_jobs,
        llm_run_call_budget=llm_run_call_budget,
    )
    command_sections = _command_sections(
        config=config,
        target_jobs=target_jobs,
        non_target_jobs=non_target_jobs,
        date_kst=resolved_date,
        llm_run_call_budget=llm_run_call_budget,
        restore_llm_run_call_budget=restore_llm_run_call_budget,
        llm_timeout_seconds=llm_timeout_seconds,
        restore_llm_timeout_seconds=restore_llm_timeout_seconds,
        schedule_path=schedule_path or "configs/automation_schedule.example.json",
    )
    report_dir = output_dir / resolved_date
    report = {
        "schema_version": PHASE15AE_REPORT_SCHEMA_VERSION,
        "phase": PHASE15AE_STAGE,
        "date_kst": resolved_date,
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "inputs": {
            "phase15h_report": str(phase15h_report_path),
            "phase15i_report": str(phase15i_report_path),
            "phase15ad_verification_report": str(phase15ad_verification_report_path),
            "schedule_path": schedule_path,
        },
        "resolved_config": config,
        "target_briefing_types": list(target_briefing_types),
        "due_jobs": target_jobs,
        "non_target_jobs": non_target_jobs,
        "checks": checks,
        "llm_call_budget_policy": {
            "target_llm_run_call_budget": llm_run_call_budget,
            "restore_llm_run_call_budget": restore_llm_run_call_budget,
            "target_llm_timeout_seconds": llm_timeout_seconds,
            "restore_llm_timeout_seconds": restore_llm_timeout_seconds,
            "estimated_max_provider_calls": len(target_jobs) * llm_run_call_budget,
            "budget_scope": "per Cloud Run Job execution",
            "budget_is_limit_not_target": True,
            "timeout_scope": "per target Cloud Run Job during the operator rollout window",
        },
        "operator_approval_policy": {
            "operator_approval_required": True,
            "this_cli_executes_gcp": False,
            "this_cli_executes_telegram_api": False,
            "limited_live_allowed_by_this_report": False,
            "target_live_requires_operator_script": True,
            "broad_scheduled_telegram_live": "closed",
            "default_cloud_run_telegram_mode": "must_remain_dry_run",
            "restore_required_after_rollout": True,
        },
        "command_sections": command_sections,
        "acceptance_policy": {
            "pass_after_operator_run": (
                "All three target briefings have scheduled, durable, and Telegram "
                "manifests in matching execution namespaces with live sends confirmed."
            ),
            "needs_review": (
                "Evidence is incomplete, a target is not due, provider limits block "
                "completion, or manifests are missing before the rollout window closes."
            ),
            "fail": (
                "A non-target live send is observed, target live-send proof is absent "
                "after the window, a secret leaks, or broad live is enabled."
            ),
        },
        "safety_policy": {
            "broad_live_telegram": "closed",
            "target_telegram_mode_during_operator_window": "live",
            "default_cloud_run_telegram_mode": "dry_run",
            "expected_target_api_call": True,
            "cli_executes_gcp": False,
            "operator_scripts_required_for_actual_rollout": True,
            "restore_required_after_rollout": True,
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15ae_limited_live_rollout_plan.json"),
            "report_md": str(report_dir / "phase15ae_limited_live_rollout_plan.md"),
            "precheck_script": str(report_dir / "gcloud_15ae_precheck.dry_run.ps1"),
            "isolate_targets_live_script": str(
                report_dir / "gcloud_15ae_isolate_targets_live.operator_run.ps1"
            ),
            "monitoring_script": str(report_dir / "gcloud_15ae_monitoring.dry_run.ps1"),
            "manifest_fetch_script": str(report_dir / "gcloud_15ae_manifest_fetch.dry_run.ps1"),
            "restore_script": str(report_dir / "gcloud_15ae_restore_dry_run.operator_run.ps1"),
            **phase15ae_windows_task_artifacts(report_dir).as_dict(),
        },
        "next_verification_commands": [
            (
                "powershell -ExecutionPolicy Bypass -File "
                f'"{report_dir / "gcloud_15ae_monitoring.dry_run.ps1"}"'
            ),
            (
                "powershell -ExecutionPolicy Bypass -File "
                f'"{report_dir / "gcloud_15ae_manifest_fetch.dry_run.ps1"}"'
            ),
            (
                "python -m market_briefing phase15ae-limited-live-rollout-verification "
                f'--phase15ae-report "{report_dir / "phase15ae_limited_live_rollout_plan.json"}" '
                f'--manifest-dir "{report_dir / "downloaded_manifests"}" '
                "--output-dir outputs\\phase15ae_limited_live_rollout "
                "--strict-after-rollout"
            ),
        ],
    }
    _write_plan_artifacts(report_dir=report_dir, report=report)
    return report


def generate_phase15ae_limited_live_rollout_verification_report(
    *,
    phase15ae_report_path: Path,
    manifest_dir: Path,
    output_dir: Path,
    strict_after_rollout: bool = False,
) -> dict[str, Any]:
    phase15ae_report = load_json_file(phase15ae_report_path)
    date_kst = str(phase15ae_report.get("date_kst", "")).strip()
    if not date_kst:
        raise Phase15AELimitedLiveRolloutVerificationError(
            "Phase 15AE report is missing date_kst."
        )
    target_types = [
        str(item).strip()
        for item in phase15ae_report.get("target_briefing_types", [])
        if str(item).strip()
    ]
    if not target_types:
        raise Phase15AELimitedLiveRolloutVerificationError(
            "Phase 15AE report has no target_briefing_types."
        )

    manifests = _load_downloaded_manifests(manifest_dir)
    target_results = [
        _verify_target(
            briefing_type=briefing_type,
            date_kst=date_kst,
            manifests=manifests,
            manifest_dir=manifest_dir,
            strict_after_rollout=strict_after_rollout,
            expected_llm_run_call_budget=_expected_target_llm_run_call_budget(
                phase15ae_report
            ),
        )
        for briefing_type in target_types
    ]
    non_target_live_sends = _non_target_live_sends(
        manifests=manifests,
        target_types=set(target_types),
        date_kst=date_kst,
    )
    issues = [
        {
            "severity": "fail",
            "category": "non_target_live_send",
            "message": str(item.get("briefing_type", "")),
            "manifest_path": str(item.get("_local_path", "")),
        }
        for item in non_target_live_sends
    ]
    summary = _verification_summary(
        target_results=target_results,
        non_target_live_sends=non_target_live_sends,
        issues=issues,
    )
    report_dir = output_dir / date_kst
    report = {
        "schema_version": PHASE15AE_VERIFICATION_SCHEMA_VERSION,
        "phase": PHASE15AE_VERIFICATION_STAGE,
        "date_kst": date_kst,
        "phase15ae_report": str(phase15ae_report_path),
        "manifest_dir": str(manifest_dir),
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "strict_after_rollout": strict_after_rollout,
        "summary": summary,
        "target_results": target_results,
        "issues": issues,
        "acceptance_policy": {
            "pass": (
                "All target briefings are live-sent and confirmed from matching "
                "scheduled/durable/Telegram manifest namespaces, with no non-target live send."
            ),
            "needs_review": "Target evidence is incomplete before the strict rollout boundary.",
            "fail": (
                "Required target proof is missing after the rollout, or any non-target "
                "Telegram live send is observed."
            ),
        },
        "safety_policy": {
            "broad_scheduled_telegram_live": "closed",
            "verification_calls_telegram_api": False,
            "expected_target_telegram_mode": "live",
            "expected_target_api_call_performed": True,
            "default_cloud_run_telegram_mode": "must_remain_dry_run_after_restore",
        },
        "artifacts": {
            "report_json": str(
                report_dir / "phase15ae_limited_live_rollout_verification_report.json"
            ),
            "report_md": str(
                report_dir / "phase15ae_limited_live_rollout_verification_report.md"
            ),
        },
    }
    _write_verification_artifacts(report_dir=report_dir, report=report)
    return report


def _validate_target_briefings(
    *,
    schedule: AutomationSchedule,
    target_briefing_types: tuple[str, ...],
) -> None:
    if not target_briefing_types:
        raise Phase15AELimitedLiveRolloutError("At least one target briefing type is required.")
    if len(target_briefing_types) > 3:
        raise Phase15AELimitedLiveRolloutError("Phase 15AE is limited to at most 3 targets.")
    if len(set(target_briefing_types)) != len(target_briefing_types):
        raise Phase15AELimitedLiveRolloutError("Duplicate target briefing types are not allowed.")
    known = {job["briefing_type"] for job in schedule.jobs}
    unknown = [briefing for briefing in target_briefing_types if briefing not in known]
    if unknown:
        raise Phase15AELimitedLiveRolloutError(
            "Unknown target briefing type(s): " + ", ".join(unknown)
        )


def _runtime_config(
    runtime: RuntimeConfig,
    *,
    durable_output_bucket: str | None = None,
) -> dict[str, str]:
    project_id = runtime.value("GCP_PROJECT_ID").strip()
    region = runtime.value("GCP_REGION", "asia-northeast3").strip() or "asia-northeast3"
    scheduler_region = runtime.value("CLOUD_SCHEDULER_REGION", region).strip() or region
    durable_bucket = (durable_output_bucket or "").strip() or (
        runtime.value("DURABLE_OUTPUT_GCS_BUCKET").strip()
        or runtime.value("GCS_BUCKET").strip()
        or runtime.value("TELEGRAM_IDEMPOTENCY_GCS_BUCKET").strip()
    )
    durable_prefix = (
        runtime.value("DURABLE_OUTPUT_GCS_PREFIX", "scheduled_outputs").strip()
        or "scheduled_outputs"
    )
    return {
        "project_id": project_id or "${GCP_PROJECT_ID}",
        "region": region,
        "scheduler_region": scheduler_region,
        "durable_output_bucket": durable_bucket,
        "durable_output_prefix": durable_prefix,
    }


def _scheduled_job_spec(
    *,
    job: dict[str, Any],
    config: dict[str, str],
    date_kst: str,
    is_target: bool,
) -> dict[str, Any]:
    cloud_run_job_name = str(job["cloud_run_job_name"])
    scheduler_job_name = f"scheduler-{cloud_run_job_name}"
    briefing_type = str(job["briefing_type"])
    gcs_prefix = ""
    if config["durable_output_bucket"]:
        gcs_prefix = (
            f'gs://{config["durable_output_bucket"]}/'
            f'{config["durable_output_prefix"]}/{date_kst}/{briefing_type}/'
        )
    return {
        "briefing_type": briefing_type,
        "cloud_run_job_name": cloud_run_job_name,
        "scheduler_job_name": scheduler_job_name,
        "send_time_kst": job["send_time_kst"],
        "cutoff_time_kst": job["cutoff_time_kst"],
        "as_of_kst": job["as_of_kst"],
        "schedule_due": bool(job["schedule_due"]),
        "schedule_label": job["schedule_label"],
        "expected_default_telegram_mode": "dry_run",
        "rollout_scheduler_action": "resume_live" if is_target else "pause",
        "rollout_telegram_mode": "live" if is_target else "dry_run",
        "expected_api_call_performed": bool(is_target),
        "expected_durable_files": [
            "scheduled_job_run_manifest.json",
            "durable_output_manifest.json",
            "telegram_send_manifest.json",
        ],
        "gcs_prefix": gcs_prefix,
    }


def _load_report(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"_missing": True, "_local_path": str(path), "summary": {}}
    report = load_json_file(path)
    if not isinstance(report, dict):
        return {"_invalid": True, "_local_path": str(path), "summary": {}}
    report["_local_path"] = str(path)
    return report


def _runtime_metadata_check(config: dict[str, str]) -> dict[str, Any]:
    issues = []
    if not config["project_id"] or config["project_id"] == "${GCP_PROJECT_ID}":
        issues.append({"category": "missing_project_id", "message": "GCP_PROJECT_ID"})
    if not config["durable_output_bucket"]:
        issues.append({"category": "missing_durable_output_bucket", "message": "DURABLE_OUTPUT_GCS_BUCKET"})
    return {
        "name": "runtime_metadata_ready",
        "status": "PASS" if not issues else "FAIL",
        "issues": issues,
    }


def _target_jobs_check(
    *,
    target_jobs: list[dict[str, Any]],
    target_briefing_types: tuple[str, ...],
) -> dict[str, Any]:
    found = {job["briefing_type"] for job in target_jobs}
    missing = [briefing for briefing in target_briefing_types if briefing not in found]
    return {
        "name": "target_jobs_resolved",
        "status": "PASS" if not missing else "FAIL",
        "target_count": len(target_jobs),
        "issues": [{"category": "missing_target_job", "message": item} for item in missing],
    }


def _target_due_check(target_jobs: list[dict[str, Any]]) -> dict[str, Any]:
    not_due = [job["briefing_type"] for job in target_jobs if not job["schedule_due"]]
    return {
        "name": "target_jobs_due_on_date",
        "status": "PASS" if not not_due else "NEEDS_REVIEW",
        "not_due_briefing_types": not_due,
        "issues": [{"category": "target_not_due_on_date", "message": item} for item in not_due],
    }


def _phase15h_evidence_check(path: Path, report: dict[str, Any]) -> dict[str, Any]:
    summary = report.get("summary", {}) if isinstance(report.get("summary"), dict) else {}
    issues = []
    if report.get("_missing"):
        issues.append({"category": "missing_phase15h_report", "message": str(path)})
    if summary.get("overall_status") != "PASS":
        issues.append({"category": "phase15h_not_pass", "message": str(summary.get("overall_status", ""))})
    if int(summary.get("telegram_api_call_performed_count", 0) or 0) != 0:
        issues.append({"category": "phase15h_telegram_api_call", "message": str(summary.get("telegram_api_call_performed_count"))})
    if int(summary.get("provider_limit_blocked_count", 0) or 0) != 0:
        issues.append({"category": "phase15h_provider_limit_blocked", "message": str(summary.get("provider_limit_blocked_count"))})
    return {
        "name": "phase15h_strict_dry_run_evidence",
        "status": "PASS" if not issues else "NEEDS_REVIEW",
        "phase15h_report": str(path),
        "issues": issues,
    }


def _phase15i_security_check(path: Path, report: dict[str, Any]) -> dict[str, Any]:
    summary = report.get("summary", {}) if isinstance(report.get("summary"), dict) else {}
    issues = []
    if report.get("_missing"):
        issues.append({"category": "missing_phase15i_report", "message": str(path)})
    if summary.get("overall_status") != "PASS":
        issues.append({"category": "phase15i_not_pass", "message": str(summary.get("overall_status", ""))})
    if int(summary.get("secret_finding_count", 0) or 0) != 0:
        issues.append({"category": "phase15i_secret_findings", "message": str(summary.get("secret_finding_count"))})
    if summary.get("broad_live_ready") is not True:
        issues.append({"category": "phase15i_not_broad_live_ready", "message": str(summary.get("broad_live_ready"))})
    return {
        "name": "phase15i_security_gate_evidence",
        "status": "PASS" if not issues else "NEEDS_REVIEW",
        "phase15i_report": str(path),
        "issues": issues,
    }


def _phase15ad_canary_check(path: Path, report: dict[str, Any]) -> dict[str, Any]:
    summary = report.get("summary", {}) if isinstance(report.get("summary"), dict) else {}
    issues = []
    if report.get("_missing"):
        issues.append({"category": "missing_phase15ad_verification_report", "message": str(path)})
    if summary.get("overall_status") != "PASS":
        issues.append({"category": "phase15ad_not_pass", "message": str(summary.get("overall_status", ""))})
    if summary.get("live_send_confirmed") is not True:
        issues.append({"category": "phase15ad_live_send_not_confirmed", "message": str(summary.get("live_send_confirmed"))})
    if int(summary.get("telegram_api_call_performed_count", 0) or 0) != 1:
        issues.append({"category": "phase15ad_unexpected_telegram_call_count", "message": str(summary.get("telegram_api_call_performed_count"))})
    if summary.get("broad_live_telegram_closed") is not True:
        issues.append({"category": "phase15ad_broad_live_not_closed", "message": str(summary.get("broad_live_telegram_closed"))})
    return {
        "name": "phase15ad_single_live_canary_evidence",
        "status": "PASS" if not issues else "NEEDS_REVIEW",
        "phase15ad_verification_report": str(path),
        "issues": issues,
    }


def _live_boundary_check() -> dict[str, Any]:
    return {
        "name": "live_transition_boundary",
        "status": "PASS",
        "broad_scheduled_telegram_live": "closed",
        "this_cli_enables_live": False,
        "operator_script_required": True,
        "target_count_limit": 3,
        "issues": [],
    }


def _summary(
    *,
    checks: list[dict[str, Any]],
    target_jobs: list[dict[str, Any]],
    non_target_jobs: list[dict[str, Any]],
    llm_run_call_budget: int,
) -> dict[str, Any]:
    statuses = [check["status"] for check in checks]
    evidence_ready = all(status == "PASS" for status in statuses)
    if "FAIL" in statuses:
        overall_status = "FAIL"
    elif evidence_ready:
        overall_status = "NEEDS_OPERATOR_APPROVAL"
    else:
        overall_status = "NEEDS_REVIEW"
    return {
        "overall_status": overall_status,
        "evidence_ready": evidence_ready,
        "operator_approval_required": True,
        "target_job_count": len(target_jobs),
        "non_target_job_count": len(non_target_jobs),
        "target_briefing_types": [job["briefing_type"] for job in target_jobs],
        "not_due_target_count": sum(1 for job in target_jobs if not job["schedule_due"]),
        "llm_run_call_budget": llm_run_call_budget,
        "estimated_max_provider_calls": len(target_jobs) * llm_run_call_budget,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "broad_live_telegram_closed": True,
        "operator_script_execution_required": True,
        "restore_required_after_rollout": True,
        "check_count": len(checks),
        "pass_count": sum(1 for check in checks if check["status"] == "PASS"),
        "needs_review_count": sum(1 for check in checks if check["status"] == "NEEDS_REVIEW"),
        "fail_count": sum(1 for check in checks if check["status"] == "FAIL"),
    }


def _command_sections(
    *,
    config: dict[str, str],
    target_jobs: list[dict[str, Any]],
    non_target_jobs: list[dict[str, Any]],
    date_kst: str,
    llm_run_call_budget: int,
    restore_llm_run_call_budget: int,
    llm_timeout_seconds: int,
    restore_llm_timeout_seconds: int,
    schedule_path: str,
) -> dict[str, list[str]]:
    precheck = [
        f'gcloud scheduler jobs list --location "{config["scheduler_region"]}" --project "{config["project_id"]}" --format "table(name.basename(),state,schedule,timeZone,lastAttemptTime)"',
    ]
    for job in target_jobs:
        precheck.extend(
            [
                f'Write-Output "=== target live rollout precheck: {job["briefing_type"]} ==="',
                _cloud_run_env_guard_command(
                    job_name=job["cloud_run_job_name"],
                    config=config,
                    expected_telegram_mode="dry_run",
                    expected_budget=str(restore_llm_run_call_budget),
                ),
                _cloud_run_telegram_secret_guard_command(
                    job_name=job["cloud_run_job_name"],
                    config=config,
                ),
                _cloud_run_args_guard_command(
                    job=job,
                    config=config,
                    expect_confirm_live_send=False,
                ),
                _scheduler_describe_command(job=job, config=config),
            ]
        )
    for job in non_target_jobs:
        precheck.extend(
            [
                f'Write-Output "=== non-target dry-run precheck: {job["briefing_type"]} ==="',
                _cloud_run_env_guard_command(
                    job_name=job["cloud_run_job_name"],
                    config=config,
                    expected_telegram_mode="dry_run",
                    expected_budget=str(restore_llm_run_call_budget),
                ),
                _cloud_run_args_guard_command(
                    job=job,
                    config=config,
                    expect_confirm_live_send=False,
                ),
                _scheduler_describe_command(job=job, config=config),
            ]
        )

    isolate_live = [
        "# Operator-reviewed mutation script.",
        "# This enables Telegram live only for the three Phase 15AE target schedulers.",
        "# Non-target schedulers are paused before target jobs are switched to live.",
    ]
    for job in non_target_jobs:
        isolate_live.append(
            f'gcloud scheduler jobs pause "{job["scheduler_job_name"]}" --location "{config["scheduler_region"]}" --project "{config["project_id"]}"'
        )
        isolate_live.append(
            _scheduler_state_guard_command(job=job, config=config, expected_state="PAUSED")
        )
        isolate_live.append(
            _cloud_run_env_guard_command(
                job_name=job["cloud_run_job_name"],
                config=config,
                expected_telegram_mode="dry_run",
                expected_budget=str(restore_llm_run_call_budget),
            )
        )
        isolate_live.append(
            _cloud_run_args_guard_command(
                job=job,
                config=config,
                expect_confirm_live_send=False,
            )
        )
    for job in target_jobs:
        isolate_live.extend(
            [
                (
                    f'gcloud run jobs update "{job["cloud_run_job_name"]}" '
                    f'--region "{config["region"]}" --project "{config["project_id"]}" '
                    f'--args "{_scheduled_job_args(job=job, schedule_path=schedule_path, confirm_live_send=True)}" '
                    '--update-env-vars '
                    f'"TELEGRAM_MODE=live,LLM_RUN_CALL_BUDGET={llm_run_call_budget},'
                    f'LLM_TIMEOUT_SECONDS={llm_timeout_seconds},'
                    'DURABLE_OUTPUT_STORE=gcs,TELEGRAM_IDEMPOTENCY_STORE=gcs"'
                ),
                _cloud_run_env_guard_command(
                    job_name=job["cloud_run_job_name"],
                    config=config,
                    expected_telegram_mode="live",
                    expected_budget=str(llm_run_call_budget),
                    expected_timeout=str(llm_timeout_seconds),
                ),
                _cloud_run_args_guard_command(
                    job=job,
                    config=config,
                    expect_confirm_live_send=True,
                ),
                (
                    f'gcloud scheduler jobs resume "{job["scheduler_job_name"]}" '
                    f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}"'
                ),
                _scheduler_state_guard_command(job=job, config=config, expected_state="ENABLED"),
            ]
        )

    monitoring = [
        f'gcloud scheduler jobs list --location "{config["scheduler_region"]}" --project "{config["project_id"]}" --format "table(name.basename(),state,lastAttemptTime)"',
    ]
    for job in target_jobs:
        monitoring.extend(
            [
                f'Write-Output "=== Phase 15AE monitor: {job["briefing_type"]} ==="',
                _cloud_run_env_guard_command(
                    job_name=job["cloud_run_job_name"],
                    config=config,
                    expected_telegram_mode="live",
                    expected_budget=str(llm_run_call_budget),
                    expected_timeout=str(llm_timeout_seconds),
                ),
                _cloud_run_args_guard_command(
                    job=job,
                    config=config,
                    expect_confirm_live_send=True,
                ),
                _scheduler_state_guard_command(job=job, config=config, expected_state="ENABLED"),
                (
                    f'gcloud run jobs executions list --job "{job["cloud_run_job_name"]}" '
                    f'--region "{config["region"]}" --project "{config["project_id"]}" '
                    '--limit 10 --format "table(name.basename(),createTime,completionTime)"'
                ),
                (
                    'gcloud logging read '
                    f'\'resource.type="cloud_run_job" AND resource.labels.job_name="{job["cloud_run_job_name"]}"\' '
                    f'--limit 80 --format "table(timestamp,severity,textPayload)" '
                    f'--project "{config["project_id"]}"'
                ),
                _gcs_list_command(job=job, config=config),
            ]
        )
    for job in non_target_jobs:
        monitoring.extend(
            [
                f'Write-Output "=== Phase 15AE non-target guard: {job["briefing_type"]} ==="',
                _cloud_run_env_guard_command(
                    job_name=job["cloud_run_job_name"],
                    config=config,
                    expected_telegram_mode="dry_run",
                    expected_budget=str(restore_llm_run_call_budget),
                ),
                _cloud_run_args_guard_command(
                    job=job,
                    config=config,
                    expect_confirm_live_send=False,
                ),
                _scheduler_state_guard_command(job=job, config=config, expected_state="PAUSED"),
            ]
        )

    fetch = [
        "$ErrorActionPreference = 'Stop'",
        f'$OutRoot = Join-Path (Get-Location) "outputs\\phase15ae_limited_live_rollout\\{date_kst}\\downloaded_manifests"',
        "New-Item -ItemType Directory -Force -Path $OutRoot | Out-Null",
    ]
    for job in target_jobs + non_target_jobs:
        fetch.extend(
            [
                f'Write-Output "=== Fetch Phase 15AE manifests: {job["briefing_type"]} ==="',
                (
                    f'$objects = Invoke-OptionalGcloudStorageLs -Url "{job["gcs_prefix"]}**" '
                    f'-Project "{config["project_id"]}" -Label "{job["briefing_type"]}"'
                ),
                "$manifests = $objects | Where-Object { $_ -match 'scheduled_job_run_manifest\\.json$|durable_output_manifest\\.json$|telegram_send_manifest\\.json$|llm_trace.*\\.json$' }",
                "foreach ($object in $manifests) {",
                "  $safeName = ($object -replace '^gs://', '' -replace '[/:\\\\]', '_')",
                f'  gcloud storage cp $object (Join-Path $OutRoot $safeName) --project "{config["project_id"]}"',
                "}",
            ]
        )

    restore = ["# Operator-reviewed restore script. Run after the limited live rollout window."]
    for job in target_jobs + non_target_jobs:
        restore.append(
            f'gcloud run jobs update "{job["cloud_run_job_name"]}" '
            f'--region "{config["region"]}" --project "{config["project_id"]}" '
            f'--args "{_scheduled_job_args(job=job, schedule_path=schedule_path, confirm_live_send=False)}" '
            '--update-env-vars '
            f'"TELEGRAM_MODE=dry_run,LLM_RUN_CALL_BUDGET={restore_llm_run_call_budget},'
            f'LLM_TIMEOUT_SECONDS={restore_llm_timeout_seconds}"'
        )
        restore.append(
            _cloud_run_env_guard_command(
                job_name=job["cloud_run_job_name"],
                config=config,
                expected_telegram_mode="dry_run",
                expected_budget=str(restore_llm_run_call_budget),
                expected_timeout=str(restore_llm_timeout_seconds),
            )
        )
        restore.append(
            _cloud_run_args_guard_command(
                job=job,
                config=config,
                expect_confirm_live_send=False,
            )
        )
    for job in target_jobs + non_target_jobs:
        restore.append(
            f'gcloud scheduler jobs resume "{job["scheduler_job_name"]}" '
            f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}"'
        )
        restore.append(
            _scheduler_state_guard_command(job=job, config=config, expected_state="ENABLED")
        )

    return {
        "precheck": precheck,
        "isolate_targets_live": isolate_live,
        "monitoring": monitoring,
        "manifest_fetch": fetch,
        "restore": restore,
    }


def _cloud_run_env_guard_command(
    *,
    job_name: str,
    config: dict[str, str],
    expected_telegram_mode: str,
    expected_budget: str,
    expected_timeout: str | None = None,
) -> str:
    timeout_guard = (
        ""
        if expected_timeout is None
        else f'if ($env["LLM_TIMEOUT_SECONDS"] -ne "{expected_timeout}") {{ throw "{job_name}: LLM_TIMEOUT_SECONDS must be {expected_timeout}" }}; '
    )
    return (
        f'$job = gcloud run jobs describe "{job_name}" '
        f'--region "{config["region"]}" --project "{config["project_id"]}" '
        f'--format json | ConvertFrom-Json; '
        "$env = @{}; "
        '$job.spec.template.spec.template.spec.containers[0].env | ForEach-Object { $env[$_.name] = $_.value }; '
        f'if ($env["TELEGRAM_MODE"] -ne "{expected_telegram_mode}") {{ throw "{job_name}: TELEGRAM_MODE must be {expected_telegram_mode}" }}; '
        f'if ($env["DURABLE_OUTPUT_STORE"] -ne "gcs") {{ throw "{job_name}: DURABLE_OUTPUT_STORE must be gcs" }}; '
        f'if ($env["TELEGRAM_IDEMPOTENCY_STORE"] -ne "gcs") {{ throw "{job_name}: TELEGRAM_IDEMPOTENCY_STORE must be gcs" }}; '
        f'if ($env["LLM_RUN_CALL_BUDGET"] -ne "{expected_budget}") {{ throw "{job_name}: LLM_RUN_CALL_BUDGET must be {expected_budget}" }}; '
        + timeout_guard
        +
        f'Write-Output "{job_name}: env guard passed"'
    )


def _cloud_run_telegram_secret_guard_command(
    *,
    job_name: str,
    config: dict[str, str],
) -> str:
    return (
        f'$job = gcloud run jobs describe "{job_name}" '
        f'--region "{config["region"]}" --project "{config["project_id"]}" '
        f'--format json | ConvertFrom-Json; '
        "$env = @{}; "
        '$job.spec.template.spec.template.spec.containers[0].env | ForEach-Object { $env[$_.name] = $_ }; '
        '$bot = $env["TELEGRAM_BOT_TOKEN"]; '
        '$chat = $env["TELEGRAM_CHAT_ID"]; '
        'if (-not $bot.valueFrom.secretKeyRef.name) '
        f'{{ throw "{job_name}: TELEGRAM_BOT_TOKEN must be bound from Secret Manager" }}; '
        'if (-not $chat.valueFrom.secretKeyRef.name) '
        f'{{ throw "{job_name}: TELEGRAM_CHAT_ID must be bound from Secret Manager" }}; '
        'if ($bot.valueFrom.secretKeyRef.name -ne "TELEGRAM_BOT_TOKEN") '
        f'{{ throw "{job_name}: TELEGRAM_BOT_TOKEN secret binding has unexpected name" }}; '
        'if ($chat.valueFrom.secretKeyRef.name -ne "TELEGRAM_CHAT_ID") '
        f'{{ throw "{job_name}: TELEGRAM_CHAT_ID secret binding has unexpected name" }}; '
        f'Write-Output "{job_name}: Telegram secret binding guard passed"'
    )


def _cloud_run_args_guard_command(
    *,
    job: dict[str, Any],
    config: dict[str, str],
    expect_confirm_live_send: bool,
) -> str:
    expected_message = (
        "must include --confirm-live-send"
        if expect_confirm_live_send
        else "must not include --confirm-live-send"
    )
    condition = (
        'if (-not ($argsList -contains "--confirm-live-send"))'
        if expect_confirm_live_send
        else 'if ($argsList -contains "--confirm-live-send")'
    )
    return (
        f'$job = gcloud run jobs describe "{job["cloud_run_job_name"]}" '
        f'--region "{config["region"]}" --project "{config["project_id"]}" '
        f'--format json | ConvertFrom-Json; '
        '$argsList = @($job.spec.template.spec.template.spec.containers[0].args); '
        f'{condition} '
        f'{{ throw "{job["cloud_run_job_name"]}: Cloud Run args {expected_message}" }}; '
        f'Write-Output "{job["cloud_run_job_name"]}: Cloud Run args guard passed"'
    )


def _scheduled_job_args(
    *,
    job: dict[str, Any],
    schedule_path: str,
    confirm_live_send: bool,
) -> str:
    args = [
        "scheduled-briefing-job",
        "--briefing-type",
        str(job["briefing_type"]),
        "--schedule",
        schedule_path,
        "--output-dir",
        "/workspace/outputs",
        "--due-only",
    ]
    if confirm_live_send:
        args.append("--confirm-live-send")
    return ",".join(args)


def _scheduler_describe_command(*, job: dict[str, Any], config: dict[str, str]) -> str:
    return (
        f'gcloud scheduler jobs describe "{job["scheduler_job_name"]}" '
        f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}" '
        '--format "yaml(name,state,schedule,timeZone,lastAttemptTime)"'
    )


def _scheduler_state_guard_command(
    *,
    job: dict[str, Any],
    config: dict[str, str],
    expected_state: str,
) -> str:
    return (
        f'$scheduler = gcloud scheduler jobs describe "{job["scheduler_job_name"]}" '
        f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}" '
        f'--format json | ConvertFrom-Json; '
        f'if ($scheduler.state -ne "{expected_state}") '
        f'{{ throw "{job["scheduler_job_name"]}: scheduler state must be {expected_state}" }}; '
        f'Write-Output "{job["scheduler_job_name"]}: scheduler state guard passed"'
    )


def _gcs_list_command(*, job: dict[str, Any], config: dict[str, str]) -> str:
    if not job["gcs_prefix"]:
        return 'Write-Output "No durable output bucket configured."'
    return (
        f'Invoke-OptionalGcloudStorageLs -Url "{job["gcs_prefix"]}**" '
        f'-Project "{config["project_id"]}" -Label "{job["briefing_type"]}"'
    )


def _write_plan_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15ae_limited_live_rollout_plan.json", report)
    (report_dir / "phase15ae_limited_live_rollout_plan.md").write_text(
        _render_plan_markdown(report),
        encoding="utf-8",
    )
    script_names = {
        "precheck": "gcloud_15ae_precheck.dry_run.ps1",
        "isolate_targets_live": "gcloud_15ae_isolate_targets_live.operator_run.ps1",
        "monitoring": "gcloud_15ae_monitoring.dry_run.ps1",
        "manifest_fetch": "gcloud_15ae_manifest_fetch.dry_run.ps1",
        "restore": "gcloud_15ae_restore_dry_run.operator_run.ps1",
    }
    for key, filename in script_names.items():
        (report_dir / filename).write_text(
            _render_script(title=key, commands=report["command_sections"][key]),
            encoding="utf-8",
        )
    write_phase15ae_windows_task_artifacts(
        report_dir=report_dir,
        date_kst=str(report["date_kst"]),
    )


def _render_script(*, title: str, commands: list[str]) -> str:
    lines = [
        f"# Phase 15AE limited scheduled live rollout: {title}",
        "# Generated by the CLI. Review before running.",
        "# The CLI did not execute this script.",
        "$ErrorActionPreference = 'Stop'",
        "",
        "function Invoke-OptionalGcloudStorageLs {",
        "  param([string]$Url, [string]$Project, [string]$Label)",
        "  $oldPreference = $ErrorActionPreference",
        "  $ErrorActionPreference = 'Continue'",
        "  try {",
        "    $output = & gcloud storage ls $Url --project $Project 2>$null",
        "    if ($LASTEXITCODE -ne 0) {",
        "      Write-Host \"No GCS artifacts yet for ${Label}: $Url\"",
        "      $global:LASTEXITCODE = 0",
        "      return @()",
        "    }",
        "    return $output",
        "  } finally {",
        "    $ErrorActionPreference = $oldPreference",
        "  }",
        "}",
        "",
    ]
    lines.extend(commands)
    return "\n".join(lines) + "\n"


def _render_plan_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Phase 15AE Limited Scheduled Live Rollout Plan",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- evidence_ready: `{summary['evidence_ready']}`",
        f"- target_job_count: `{summary['target_job_count']}`",
        f"- target_briefing_types: `{', '.join(summary['target_briefing_types'])}`",
        f"- telegram_api_execution_by_cli: `{report['telegram_api_execution']}`",
        f"- gcp_execution_by_cli: `{report['gcp_execution']}`",
        f"- broad_live_telegram_closed: `{summary['broad_live_telegram_closed']}`",
        "",
        "## Target Jobs",
        "",
        "| Briefing | Send KST | Due | Cloud Run Job | Default Telegram | Rollout Telegram | GCS Prefix |",
        "|---|---:|---|---|---|---|---|",
    ]
    for job in report["due_jobs"]:
        lines.append(
            f"| {job['briefing_type']} | {job['send_time_kst']} | {job['schedule_due']} | "
            f"{job['cloud_run_job_name']} | {job['expected_default_telegram_mode']} | "
            f"{job['rollout_telegram_mode']} | `{job['gcs_prefix']}` |"
        )
    lines.extend(
        [
            "",
            "## Operator Sequence",
            "",
            "1. Run the read-only precheck script.",
            "2. Review and run the isolate-targets-live script only after explicit approval.",
            "3. Wait for the three target scheduled windows.",
            "4. Run monitoring and manifest fetch.",
            "5. Run `phase15ae-limited-live-rollout-verification --strict-after-rollout`.",
            "6. Run the restore script and confirm defaults are dry_run again.",
            "",
            "## Safety",
            "",
            "- This CLI does not execute GCP commands.",
            "- This CLI does not call Telegram.",
            "- Only the three target briefings are allowed to run live.",
            "- Broad scheduled Telegram live remains closed.",
            "",
            "## Artifacts",
            "",
        ]
    )
    for key, value in report["artifacts"].items():
        lines.append(f"- {key}: `{value}`")
    lines.extend(["", "## Next Verification Commands", ""])
    for command in report["next_verification_commands"]:
        lines.append(f"- `{command}`")
    return "\n".join(lines) + "\n"


def _load_downloaded_manifests(manifest_dir: Path) -> list[dict[str, Any]]:
    if not manifest_dir.exists():
        return []
    manifests: list[dict[str, Any]] = []
    for path in sorted(manifest_dir.rglob("*.json")):
        try:
            data = load_json_file(path)
        except Exception as exc:
            manifests.append(
                {
                    "schema_version": "invalid_json",
                    "_local_path": str(path),
                    "errors": [{"category": "invalid_json", "message": str(exc)}],
                }
            )
            continue
        if isinstance(data, dict):
            data["_local_path"] = str(path)
            manifests.append(data)
    return manifests


def _expected_target_llm_run_call_budget(report: dict[str, Any]) -> int | None:
    policy = report.get("llm_call_budget_policy", {})
    if not isinstance(policy, dict):
        return None
    return _optional_int(policy.get("target_llm_run_call_budget"))


def _optional_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _verify_target(
    *,
    briefing_type: str,
    date_kst: str,
    manifests: list[dict[str, Any]],
    manifest_dir: Path,
    strict_after_rollout: bool,
    expected_llm_run_call_budget: int | None,
) -> dict[str, Any]:
    scheduled = _latest_manifest(
        [
            manifest
            for manifest in manifests
            if manifest.get("schema_version") == "scheduled_briefing_job_run.v1"
            and str(manifest.get("briefing_type", "")) == briefing_type
            and str(manifest.get("date_kst", "")) == date_kst
        ],
        fields=("completed_at_utc", "started_at_utc", "_local_path"),
    )
    durable_candidates = [
        manifest
        for manifest in manifests
        if manifest.get("schema_version") == "durable_output_manifest.v1"
        and str(manifest.get("briefing_type", "")) == briefing_type
        and str(manifest.get("date_kst", "")) == date_kst
    ]
    durable = _matching_durable_manifest(scheduled=scheduled, candidates=durable_candidates)
    telegram_candidates = [
        manifest
        for manifest in manifests
        if manifest.get("schema_version") == "telegram_send_manifest.v1"
        and str(manifest.get("briefing_type", "")) == briefing_type
        and str(manifest.get("as_of_kst", "")).startswith(date_kst)
    ]
    telegram = _matching_telegram_manifest(
        scheduled=scheduled,
        durable=durable,
        candidates=telegram_candidates,
    )
    issues: list[dict[str, str]] = []
    missing_severity = "fail" if strict_after_rollout else "needs_review"
    if scheduled is None:
        issues.append({"severity": missing_severity, "category": "missing_scheduled_manifest", "message": briefing_type})
    if durable is None:
        issues.append({"severity": missing_severity, "category": "missing_durable_manifest", "message": briefing_type})
    if telegram is None:
        issues.append({"severity": missing_severity, "category": "missing_telegram_send_manifest", "message": briefing_type})
    if telegram is None and telegram_candidates:
        issues.append(
            {
                "severity": missing_severity,
                "category": "telegram_manifest_namespace_mismatch",
                "message": _expected_manifest_namespace(scheduled=scheduled, durable=durable) or "<empty>",
            }
        )

    send_step = _send_step(scheduled) if scheduled else None
    if scheduled:
        if str(scheduled.get("status", "")) != "completed":
            issues.append({"severity": "fail", "category": "scheduled_job_not_completed", "message": str(scheduled.get("status", ""))})
        if str(scheduled.get("telegram_mode", "")) != "live":
            issues.append({"severity": "fail", "category": "scheduled_telegram_mode_not_live", "message": str(scheduled.get("telegram_mode", ""))})
        scheduled_budget = _optional_int(scheduled.get("llm_run_call_budget"))
        if (
            expected_llm_run_call_budget is not None
            and scheduled_budget != expected_llm_run_call_budget
        ):
            issues.append(
                {
                    "severity": "fail",
                    "category": "scheduled_llm_budget_mismatch",
                    "message": (
                        f"expected={expected_llm_run_call_budget} "
                        f"actual={scheduled.get('llm_run_call_budget', '')}"
                    ),
                }
            )
        if not send_step:
            issues.append({"severity": "fail", "category": "missing_send_telegram_step", "message": briefing_type})
        else:
            if str(send_step.get("dispatch_decision", "")) != "ready_to_send":
                issues.append({"severity": "fail", "category": "scheduled_dispatch_not_ready_to_send", "message": str(send_step.get("dispatch_decision", ""))})
            if str(send_step.get("status", "")) != "sent":
                issues.append({"severity": "fail", "category": "scheduled_send_status_not_sent", "message": str(send_step.get("status", ""))})
            if bool(send_step.get("api_call_performed")) is not True:
                issues.append({"severity": "fail", "category": "scheduled_api_call_not_performed", "message": briefing_type})
    if durable and str(durable.get("status", "")) != "completed":
        issues.append({"severity": "fail", "category": "durable_output_not_completed", "message": str(durable.get("status", ""))})
    if telegram:
        if str(telegram.get("send_mode", "")) != "live":
            issues.append({"severity": "fail", "category": "telegram_send_mode_not_live", "message": str(telegram.get("send_mode", ""))})
        if str(telegram.get("dispatch_status", "")) != "sent":
            issues.append({"severity": "fail", "category": "telegram_dispatch_status_not_sent", "message": str(telegram.get("dispatch_status", ""))})
        if bool(telegram.get("api_call_performed")) is not True:
            issues.append({"severity": "fail", "category": "telegram_api_call_not_performed", "message": briefing_type})
        if bool(telegram.get("live_send_confirmed")) is not True:
            issues.append({"severity": "fail", "category": "live_send_not_confirmed", "message": briefing_type})
        if _sent_attempt_count(telegram.get("attempts", [])) <= 0:
            issues.append({"severity": "fail", "category": "no_sent_attempt", "message": briefing_type})

    status = _status_from_issues(issues)
    return {
        "briefing_type": briefing_type,
        "status": status,
        "scheduled_manifest_found": scheduled is not None,
        "durable_manifest_found": durable is not None,
        "telegram_manifest_found": telegram is not None,
        "scheduled_status": str(scheduled.get("status", "")) if scheduled else "",
        "scheduled_telegram_mode": str(scheduled.get("telegram_mode", "")) if scheduled else "",
        "scheduled_llm_run_call_budget": scheduled.get("llm_run_call_budget") if scheduled else None,
        "expected_llm_run_call_budget": expected_llm_run_call_budget,
        "durable_output_status": str(durable.get("status", "")) if durable else "",
        "telegram_send_mode": str(telegram.get("send_mode", "")) if telegram else "",
        "telegram_dispatch_status": str(telegram.get("dispatch_status", "")) if telegram else "",
        "telegram_api_call_performed": bool(telegram.get("api_call_performed")) if telegram else False,
        "live_send_confirmed": bool(telegram.get("live_send_confirmed")) if telegram else False,
        "sent_attempt_count": _sent_attempt_count(telegram.get("attempts", [])) if telegram else 0,
        "telegram_candidate_count": len(telegram_candidates),
        "expected_manifest_namespace": _expected_manifest_namespace(scheduled=scheduled, durable=durable),
        "scheduled_manifest_path": str(scheduled.get("_local_path", "")) if scheduled else "",
        "durable_manifest_path": str(durable.get("_local_path", "")) if durable else "",
        "telegram_manifest_path": str(telegram.get("_local_path", "")) if telegram else "",
        "manifest_dir": str(manifest_dir),
        "strict_after_rollout": strict_after_rollout,
        "issues": issues,
    }


def _verification_summary(
    *,
    target_results: list[dict[str, Any]],
    non_target_live_sends: list[dict[str, Any]],
    issues: list[dict[str, Any]],
) -> dict[str, Any]:
    target_fail_count = sum(1 for result in target_results if result["status"] == "FAIL")
    target_review_count = sum(1 for result in target_results if result["status"] == "NEEDS_REVIEW")
    fail_count = target_fail_count + sum(1 for issue in issues if issue.get("severity") == "fail")
    if fail_count:
        overall_status = "FAIL"
    elif target_review_count:
        overall_status = "NEEDS_REVIEW"
    else:
        overall_status = "PASS"
    return {
        "overall_status": overall_status,
        "target_count": len(target_results),
        "target_pass_count": sum(1 for result in target_results if result["status"] == "PASS"),
        "target_needs_review_count": target_review_count,
        "target_fail_count": target_fail_count,
        "telegram_api_call_performed_count": sum(
            1 for result in target_results if result["telegram_api_call_performed"]
        ),
        "live_send_confirmed_count": sum(
            1 for result in target_results if result["live_send_confirmed"]
        ),
        "sent_attempt_count": sum(int(result["sent_attempt_count"]) for result in target_results),
        "non_target_live_send_count": len(non_target_live_sends),
        "scheduled_telegram_mode_mismatch_count": _issue_count(
            target_results,
            "scheduled_telegram_mode_not_live",
        ),
        "scheduled_llm_budget_mismatch_count": _issue_count(
            target_results,
            "scheduled_llm_budget_mismatch",
        ),
        "target_runtime_config_mismatch_count": _issue_count(
            target_results,
            "scheduled_telegram_mode_not_live",
            "scheduled_llm_budget_mismatch",
        ),
        "broad_live_telegram_closed": True,
        "verification_calls_telegram_api": False,
    }


def _issue_count(target_results: list[dict[str, Any]], *categories: str) -> int:
    category_set = set(categories)
    count = 0
    for result in target_results:
        issues = result.get("issues", [])
        if not isinstance(issues, list):
            continue
        if any(
            isinstance(issue, dict) and issue.get("category") in category_set
            for issue in issues
        ):
            count += 1
    return count


def _non_target_live_sends(
    *,
    manifests: list[dict[str, Any]],
    target_types: set[str],
    date_kst: str,
) -> list[dict[str, Any]]:
    return [
        manifest
        for manifest in manifests
        if manifest.get("schema_version") == "telegram_send_manifest.v1"
        and str(manifest.get("briefing_type", "")) not in target_types
        and str(manifest.get("as_of_kst", "")).startswith(date_kst)
        and str(manifest.get("send_mode", "")) == "live"
        and bool(manifest.get("api_call_performed"))
    ]


def _latest_manifest(
    candidates: list[dict[str, Any]],
    *,
    fields: tuple[str, ...],
) -> dict[str, Any] | None:
    if not candidates:
        return None
    return sorted(
        candidates,
        key=lambda manifest: tuple(str(manifest.get(field, "")) for field in fields),
    )[-1]


def _matching_durable_manifest(
    *,
    scheduled: dict[str, Any] | None,
    candidates: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not candidates:
        return None
    namespace = str(scheduled.get("durable_output_namespace", "")) if scheduled else ""
    if namespace:
        matched = [
            manifest
            for manifest in candidates
            if str(manifest.get("namespace", "")) == namespace
        ]
        if matched:
            return _latest_manifest(matched, fields=("namespace", "_local_path"))
        return None
    return _latest_manifest(candidates, fields=("as_of_kst", "namespace", "_local_path"))


def _matching_telegram_manifest(
    *,
    scheduled: dict[str, Any] | None,
    durable: dict[str, Any] | None,
    candidates: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not candidates:
        return None
    namespace = _expected_manifest_namespace(scheduled=scheduled, durable=durable)
    if namespace:
        matched = [
            manifest
            for manifest in candidates
            if _manifest_local_path_matches_namespace(manifest, namespace)
        ]
        if matched:
            return _latest_manifest(matched, fields=("created_at_kst", "_local_path"))
        return None
    return _latest_manifest(candidates, fields=("as_of_kst", "created_at_kst", "_local_path"))


def _expected_manifest_namespace(
    *,
    scheduled: dict[str, Any] | None,
    durable: dict[str, Any] | None,
) -> str:
    if durable:
        namespace = str(durable.get("namespace", "")).strip()
        if namespace:
            return namespace
    if scheduled:
        return str(scheduled.get("durable_output_namespace", "")).strip()
    return ""


def _manifest_local_path_matches_namespace(manifest: dict[str, Any], namespace: str) -> bool:
    local_path = str(manifest.get("_local_path", ""))
    if not local_path:
        return False
    normalized_path = local_path.replace("\\", "/")
    normalized_namespace = namespace.strip("/")
    flattened_namespace = normalized_namespace.replace("/", "_")
    normalized_with_boundaries = "/" + normalized_path.strip("/") + "/"
    flattened_with_boundaries = "_" + local_path.replace("\\", "_").strip("_") + "_"
    return (
        f"/{normalized_namespace}/" in normalized_with_boundaries
        or f"_{flattened_namespace}_" in flattened_with_boundaries
    )


def _send_step(scheduled: dict[str, Any] | None) -> dict[str, Any] | None:
    if not scheduled:
        return None
    steps = scheduled.get("steps", [])
    if not isinstance(steps, list):
        return None
    for step in steps:
        if isinstance(step, dict) and step.get("name") == "send_telegram":
            return step
    return None


def _sent_attempt_count(attempts: Any) -> int:
    if not isinstance(attempts, list):
        return 0
    return sum(1 for attempt in attempts if isinstance(attempt, dict) and attempt.get("status") == "sent")


def _status_from_issues(issues: list[dict[str, str]]) -> str:
    if any(issue.get("severity") == "fail" for issue in issues):
        return "FAIL"
    if issues:
        return "NEEDS_REVIEW"
    return "PASS"


def _write_verification_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15ae_limited_live_rollout_verification_report.json", report)
    (report_dir / "phase15ae_limited_live_rollout_verification_report.md").write_text(
        _render_verification_markdown(report),
        encoding="utf-8",
    )


def _render_verification_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Phase 15AE Limited Scheduled Live Rollout Verification",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- target_count: `{summary['target_count']}`",
        f"- target_pass_count: `{summary['target_pass_count']}`",
        f"- telegram_api_call_performed_count: `{summary['telegram_api_call_performed_count']}`",
        f"- non_target_live_send_count: `{summary['non_target_live_send_count']}`",
        f"- verification_calls_telegram_api: `{report['telegram_api_execution']}`",
        f"- broad_live_telegram_closed: `{summary['broad_live_telegram_closed']}`",
        "",
        "## Target Results",
        "",
        "| Briefing | Status | Telegram | Live Confirmed | Attempts |",
        "|---|---|---|---|---:|",
    ]
    for result in report["target_results"]:
        lines.append(
            f"| {result['briefing_type']} | {result['status']} | "
            f"{result['telegram_dispatch_status']} | {result['live_send_confirmed']} | "
            f"{result['sent_attempt_count']} |"
        )
    lines.extend(["", "## Issues", ""])
    all_issues = list(report.get("issues", []))
    for result in report["target_results"]:
        all_issues.extend(result.get("issues", []))
    if not all_issues:
        lines.append("- none")
    else:
        for issue in all_issues:
            lines.append(
                f"- `{issue.get('severity')}` `{issue.get('category')}`: {issue.get('message')}"
            )
    lines.extend(
        [
            "",
            "## Safety",
            "",
            "- This verifier does not call Telegram.",
            "- Telegram API call count is observed from manifests only.",
            "- A successful limited rollout does not enable broad scheduled Telegram live.",
            "",
        ]
    )
    return "\n".join(lines)
