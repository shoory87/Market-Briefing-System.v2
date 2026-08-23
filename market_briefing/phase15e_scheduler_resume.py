from __future__ import annotations

from pathlib import Path
from typing import Any

from .automation import AutomationSchedule, build_automation_plan
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import write_json_file
from .market_calendar import MarketCalendar


PHASE15E_REPORT_SCHEMA_VERSION = "phase15e_scheduler_resume_plan.v1"
PHASE15E_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15e_scheduler_resume_plan"
PHASE15E_STAGE = "phase15e_scheduler_resume_policy"
RESUME_POLICIES = {"dry_run_all", "dry_run_single", "operator_approved_live_later"}


class Phase15ESchedulerResumeError(MarketBriefingError):
    """Raised when Phase 15E scheduler resume planning is invalid."""


def generate_phase15e_scheduler_resume_plan(
    *,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    runtime: RuntimeConfig,
    market_calendar: MarketCalendar | None = None,
    briefing_type: str | None = None,
    resume_policy: str = "dry_run_all",
    schedule_path: str | None = None,
) -> dict[str, Any]:
    if resume_policy not in RESUME_POLICIES:
        raise Phase15ESchedulerResumeError(
            "resume_policy must be one of: " + ", ".join(sorted(RESUME_POLICIES))
        )
    if resume_policy == "dry_run_single" and not briefing_type:
        raise Phase15ESchedulerResumeError("dry_run_single requires --briefing-type")

    config = _scheduler_config(runtime)
    plan = build_automation_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        briefing_type=briefing_type,
        market_calendar=market_calendar,
        due_only=False,
        llm_mode="live",
        collector_mode="live",
        schedule_path=schedule_path,
    )
    scheduler_jobs = [
        _scheduler_resume_spec(job=job, config=config)
        for job in plan["jobs"]
        if job["enabled"]
    ]
    command_sections = _command_sections(
        config=config,
        scheduler_jobs=scheduler_jobs,
    )
    report_dir = output_dir / date_kst
    summary = _summary(
        config=config,
        resume_policy=resume_policy,
        scheduler_jobs=scheduler_jobs,
    )
    report = {
        "schema_version": PHASE15E_REPORT_SCHEMA_VERSION,
        "phase": PHASE15E_STAGE,
        "date_kst": date_kst,
        "timezone": schedule.timezone,
        "resume_policy": resume_policy,
        "briefing_type": briefing_type or "",
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "resolved_config": config,
        "scheduler_jobs": scheduler_jobs,
        "command_sections": command_sections,
        "acceptance_policy": {
            "pass": "Dry-run Scheduler resume commands are generated without executing GCP or Telegram calls.",
            "needs_review": "Live scheduling or missing project metadata requires explicit operator review.",
            "fail": "No scheduler resume plan can be generated.",
        },
        "safety_policy": {
            "broad_live_telegram": "closed_until_operator_approval",
            "default_resume_mode": "scheduler_resume_to_existing_cloud_run_jobs",
            "current_expected_cloud_run_telegram_mode": "dry_run",
            "rollback": "pause_schedulers_script",
            "monitoring_required": True,
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15e_scheduler_resume_plan.json"),
            "report_md": str(report_dir / "phase15e_scheduler_resume_plan.md"),
            "status_script": str(report_dir / "gcloud_07_scheduler_status.dry_run.ps1"),
            "resume_script": str(report_dir / "gcloud_08_resume_schedulers.dry_run.ps1"),
            "pause_script": str(report_dir / "gcloud_09_pause_schedulers.dry_run.ps1"),
            "monitoring_script": str(report_dir / "gcloud_10_first_window_monitoring.dry_run.ps1"),
        },
    }
    _write_artifacts(report_dir=report_dir, report=report)
    return report


def _scheduler_config(runtime: RuntimeConfig) -> dict[str, str]:
    project_id = runtime.value("GCP_PROJECT_ID").strip()
    region = runtime.value("GCP_REGION", "asia-northeast3").strip() or "asia-northeast3"
    scheduler_region = runtime.value("CLOUD_SCHEDULER_REGION", region).strip() or region
    return {
        "project_id": project_id or "${GCP_PROJECT_ID}",
        "region": region,
        "scheduler_region": scheduler_region,
        "durable_output_bucket": (
            runtime.value("DURABLE_OUTPUT_GCS_BUCKET").strip()
            or runtime.value("GCS_BUCKET").strip()
        ),
        "durable_output_prefix": (
            runtime.value("DURABLE_OUTPUT_GCS_PREFIX", "scheduled_outputs").strip()
            or "scheduled_outputs"
        ),
        "idempotency_bucket": (
            runtime.value("TELEGRAM_IDEMPOTENCY_GCS_BUCKET").strip()
            or runtime.value("GCS_BUCKET").strip()
        ),
        "idempotency_prefix": (
            runtime.value("TELEGRAM_IDEMPOTENCY_GCS_PREFIX", "telegram_idempotency").strip()
            or "telegram_idempotency"
        ),
    }


def _scheduler_resume_spec(*, job: dict[str, Any], config: dict[str, str]) -> dict[str, Any]:
    cloud_run_job_name = str(job["cloud_run_job_name"])
    scheduler_job_name = f"scheduler-{cloud_run_job_name}"
    return {
        "briefing_type": job["briefing_type"],
        "cloud_run_job_name": cloud_run_job_name,
        "scheduler_job_name": scheduler_job_name,
        "send_time_kst": job["send_time_kst"],
        "cutoff_time_kst": job["cutoff_time_kst"],
        "schedule_label": job["schedule_label"],
        "expected_cloud_run_telegram_mode": "dry_run",
        "expected_cloud_run_collector_mode": "live",
        "expected_cloud_run_llm_mode": "live",
        "status_command": (
            f'gcloud scheduler jobs describe "{scheduler_job_name}" '
            f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}" '
            f'--format "value(state)"'
        ),
        "cloud_run_env_check_command": _cloud_run_env_check_command(
            job_name=cloud_run_job_name,
            config=config,
        ),
        "resume_command": (
            f'gcloud scheduler jobs resume "{scheduler_job_name}" '
            f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}"'
        ),
        "pause_command": (
            f'gcloud scheduler jobs pause "{scheduler_job_name}" '
            f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}"'
        ),
    }


def _cloud_run_env_check_command(*, job_name: str, config: dict[str, str]) -> str:
    return (
        f'$job = gcloud run jobs describe "{job_name}" '
        f'--region "{config["region"]}" --project "{config["project_id"]}" '
        f'--format json | ConvertFrom-Json; '
        f'$env = @{{}}; '
        f'$job.spec.template.spec.template.spec.containers[0].env | ForEach-Object {{ $env[$_.name] = $_.value }}; '
        f'if ($env["TELEGRAM_MODE"] -ne "dry_run") {{ throw "{job_name}: TELEGRAM_MODE must stay dry_run before broad Scheduler resume" }}; '
        f'if ($env["DURABLE_OUTPUT_STORE"] -ne "gcs") {{ throw "{job_name}: DURABLE_OUTPUT_STORE must be gcs" }}; '
        f'if ($env["TELEGRAM_IDEMPOTENCY_STORE"] -ne "gcs") {{ throw "{job_name}: TELEGRAM_IDEMPOTENCY_STORE must be gcs" }}; '
        f'Write-Output "{job_name}: env guard passed"'
    )


def _command_sections(
    *,
    config: dict[str, str],
    scheduler_jobs: list[dict[str, Any]],
) -> dict[str, list[str]]:
    status = [
        f'gcloud scheduler jobs list --location "{config["scheduler_region"]}" '
        f'--project "{config["project_id"]}" --format "table(name.basename(),state,schedule,timeZone)"'
    ]
    status.extend(job["cloud_run_env_check_command"] for job in scheduler_jobs)
    status.extend(job["status_command"] for job in scheduler_jobs)

    resume = [
        "# Resume only after status script passes and operator approves this dry_run Scheduler window.",
    ]
    resume.extend(job["resume_command"] for job in scheduler_jobs)

    pause = [
        "# Rollback command set. Safe to run if the first window behaves unexpectedly.",
    ]
    pause.extend(job["pause_command"] for job in scheduler_jobs)

    monitoring = [
        f'gcloud scheduler jobs list --location "{config["scheduler_region"]}" '
        f'--project "{config["project_id"]}" --format "table(name.basename(),state,lastAttemptTime)"',
        (
            'gcloud logging read '
            '\'resource.type="cloud_run_job"\' '
            f'--limit 100 --format "table(timestamp,resource.labels.job_name,textPayload)" '
            f'--project "{config["project_id"]}"'
        ),
    ]
    if config["durable_output_bucket"]:
        monitoring.append(
            f'gcloud storage ls "gs://{config["durable_output_bucket"]}/{config["durable_output_prefix"]}/**" '
            f'--project "{config["project_id"]}"'
        )
    if config["idempotency_bucket"]:
        monitoring.append(
            f'gcloud storage ls "gs://{config["idempotency_bucket"]}/{config["idempotency_prefix"]}/**" '
            f'--project "{config["project_id"]}"'
        )
    return {
        "status": status,
        "resume": resume,
        "pause": pause,
        "monitoring": monitoring,
    }


def _summary(
    *,
    config: dict[str, str],
    resume_policy: str,
    scheduler_jobs: list[dict[str, Any]],
) -> dict[str, Any]:
    missing = []
    if not config["project_id"] or config["project_id"] == "${GCP_PROJECT_ID}":
        missing.append("GCP_PROJECT_ID")
    if not scheduler_jobs:
        missing.append("scheduler_jobs")
    if resume_policy == "operator_approved_live_later":
        overall = "NEEDS_REVIEW"
    elif missing:
        overall = "FAIL"
    else:
        overall = "PASS"
    return {
        "overall_status": overall,
        "resume_policy": resume_policy,
        "scheduler_job_count": len(scheduler_jobs),
        "resume_command_count": len(scheduler_jobs),
        "pause_command_count": len(scheduler_jobs),
        "missing_required": missing,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "requires_operator_approval": True,
        "broad_live_telegram_closed": True,
    }


def _write_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    write_json_file(report_dir / "phase15e_scheduler_resume_plan.json", report)
    (report_dir / "phase15e_scheduler_resume_plan.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    script_names = {
        "status": "gcloud_07_scheduler_status.dry_run.ps1",
        "resume": "gcloud_08_resume_schedulers.dry_run.ps1",
        "pause": "gcloud_09_pause_schedulers.dry_run.ps1",
        "monitoring": "gcloud_10_first_window_monitoring.dry_run.ps1",
    }
    for key, filename in script_names.items():
        (report_dir / filename).write_text(
            _render_script(title=key, commands=report["command_sections"][key]),
            encoding="utf-8",
        )


def _render_script(*, title: str, commands: list[str]) -> str:
    lines = [
        f"# Phase 15E Scheduler resume plan: {title}",
        "# Review before running. This generated script was not executed by the CLI.",
        "$ErrorActionPreference = 'Stop'",
        "",
    ]
    lines.extend(commands)
    return "\n".join(lines) + "\n"


def _render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Phase 15E Scheduler Resume Plan",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- resume_policy: `{report['resume_policy']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- scheduler_job_count: `{summary['scheduler_job_count']}`",
        f"- gcp_execution: `{report['gcp_execution']}`",
        f"- telegram_api_execution: `{report['telegram_api_execution']}`",
        "",
        "## Safety",
        "",
        "- Broad scheduled Telegram live remains closed.",
        "- Generated resume commands target existing Cloud Run Jobs, which must keep `TELEGRAM_MODE=dry_run`.",
        "- Run the status script first, then resume, then monitor the first window.",
        "- Use the pause script as rollback.",
        "",
        "## Scheduler Jobs",
        "",
        "| Briefing | Scheduler | Send KST | Expected Telegram |",
        "|---|---|---:|---|",
    ]
    for job in report["scheduler_jobs"]:
        lines.append(
            f"| {job['briefing_type']} | {job['scheduler_job_name']} | "
            f"{job['send_time_kst']} | {job['expected_cloud_run_telegram_mode']} |"
        )
    lines.extend(["", "## Artifacts", ""])
    for key, value in report["artifacts"].items():
        lines.append(f"- {key}: `{value}`")
    return "\n".join(lines) + "\n"
