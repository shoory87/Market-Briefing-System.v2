from __future__ import annotations

from pathlib import Path
from typing import Any

from .automation import AutomationSchedule, build_automation_plan
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import write_json_file
from .market_calendar import MarketCalendar


PHASE15G_REPORT_SCHEMA_VERSION = "phase15g_first_window_monitoring_plan.v1"
PHASE15G_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15g_first_window_monitoring"
PHASE15G_STAGE = "phase15g_first_scheduled_dry_run_monitoring"


class Phase15GFirstWindowMonitoringError(MarketBriefingError):
    """Raised when Phase 15G monitoring planning is invalid."""


def generate_phase15g_first_window_monitoring_plan(
    *,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    runtime: RuntimeConfig,
    market_calendar: MarketCalendar | None = None,
    schedule_path: str | None = None,
    durable_output_bucket: str | None = None,
) -> dict[str, Any]:
    config = _monitoring_config(
        runtime,
        durable_output_bucket=durable_output_bucket,
    )
    plan = build_automation_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        market_calendar=market_calendar,
        due_only=True,
        llm_mode="live",
        collector_mode="live",
        schedule_path=schedule_path,
    )
    due_jobs = [
        _monitoring_job_spec(job=job, config=config, date_kst=date_kst)
        for job in plan["jobs"]
        if job.get("enabled") and job.get("schedule_due")
    ]
    command_sections = _command_sections(config=config, due_jobs=due_jobs, date_kst=date_kst)
    report_dir = output_dir / date_kst
    summary = _summary(config=config, due_jobs=due_jobs)
    report = {
        "schema_version": PHASE15G_REPORT_SCHEMA_VERSION,
        "phase": PHASE15G_STAGE,
        "date_kst": date_kst,
        "timezone": schedule.timezone,
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "resolved_config": config,
        "due_jobs": due_jobs,
        "command_sections": command_sections,
        "acceptance_policy": {
            "pass": "Each due Scheduler job creates durable GCS outputs with Telegram dry_run and api_call_performed=false.",
            "needs_review": "No due jobs yet, missing artifacts, provider limits, or incomplete Cloud Run execution.",
            "fail": "Telegram live API call is observed, durable output is absent after the window, or Scheduler/Cloud Run execution fails.",
        },
        "safety_policy": {
            "broad_live_telegram": "closed",
            "expected_cloud_run_telegram_mode": "dry_run",
            "expected_telegram_api_call": False,
            "read_only_monitoring": True,
            "rollback": "phase15e_pause_schedulers_script",
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15g_first_window_monitoring_plan.json"),
            "report_md": str(report_dir / "phase15g_first_window_monitoring_plan.md"),
            "monitoring_script": str(report_dir / "gcloud_11_first_window_targeted_monitoring.dry_run.ps1"),
            "manifest_fetch_script": str(report_dir / "gcloud_12_first_window_gcs_manifest_fetch.dry_run.ps1"),
        },
    }
    _write_artifacts(report_dir=report_dir, report=report)
    return report


def _monitoring_config(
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


def _monitoring_job_spec(
    *,
    job: dict[str, Any],
    config: dict[str, str],
    date_kst: str,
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
        "expected_telegram_mode": "dry_run",
        "expected_api_call_performed": False,
        "expected_durable_files": [
            "scheduled_job_run_manifest.json",
            "durable_output_manifest.json",
        ],
        "gcs_prefix": gcs_prefix,
        "scheduler_status_command": (
            f'gcloud scheduler jobs describe "{scheduler_job_name}" '
            f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}" '
            f'--format "yaml(name,state,schedule,timeZone,lastAttemptTime)"'
        ),
        "cloud_run_executions_command": (
            f'gcloud run jobs executions list --job "{cloud_run_job_name}" '
            f'--region "{config["region"]}" --project "{config["project_id"]}" '
            f'--limit 5 --format "table(name.basename(),createTime,completionTime)"'
        ),
        "cloud_run_logs_command": (
            'gcloud logging read '
            f'\'resource.type="cloud_run_job" AND resource.labels.job_name="{cloud_run_job_name}"\' '
            f'--limit 50 --format "table(timestamp,severity,textPayload)" '
            f'--project "{config["project_id"]}"'
        ),
        "gcs_list_command": (
            f'gcloud storage ls "{gcs_prefix}**" --project "{config["project_id"]}"'
            if gcs_prefix
            else ""
        ),
    }


def _command_sections(
    *,
    config: dict[str, str],
    due_jobs: list[dict[str, Any]],
    date_kst: str,
) -> dict[str, list[str]]:
    monitoring = [
        f'gcloud scheduler jobs list --location "{config["scheduler_region"]}" '
        f'--project "{config["project_id"]}" '
        '--format "table(name.basename(),state,schedule,timeZone,lastAttemptTime)"',
    ]
    for job in due_jobs:
        monitoring.extend(
            [
                f'Write-Output "=== {job["briefing_type"]}: Scheduler ==="',
                job["scheduler_status_command"],
                f'Write-Output "=== {job["briefing_type"]}: Cloud Run executions ==="',
                job["cloud_run_executions_command"],
                f'Write-Output "=== {job["briefing_type"]}: Cloud Run logs ==="',
                job["cloud_run_logs_command"],
                f'Write-Output "=== {job["briefing_type"]}: GCS durable outputs ==="',
                _gcs_list_command(job=job, config=config),
            ]
        )

    fetch = [
        "$ErrorActionPreference = 'Stop'",
        f'$OutRoot = Join-Path (Get-Location) "outputs\\phase15g_first_window_monitoring\\{date_kst}\\downloaded_manifests"',
        "New-Item -ItemType Directory -Force -Path $OutRoot | Out-Null",
    ]
    for job in due_jobs:
        if not job["gcs_prefix"]:
            fetch.append(f'Write-Output "{job["briefing_type"]}: No durable output bucket configured."')
            continue
        fetch.extend(
            [
                f'Write-Output "=== Fetch manifests: {job["briefing_type"]} ==="',
                (
                    f'$objects = Invoke-OptionalGcloudStorageLs -Url "{job["gcs_prefix"]}**" '
                    f'-Project "{config["project_id"]}" -Label "{job["briefing_type"]}"'
                ),
                "$manifests = $objects | Where-Object { $_ -match 'scheduled_job_run_manifest\\.json$|durable_output_manifest\\.json$' }",
                "foreach ($object in $manifests) {",
                "  $safeName = ($object -replace '^gs://', '' -replace '[/:\\\\]', '_')",
                "  gcloud storage cp $object (Join-Path $OutRoot $safeName) --project "
                f'"{config["project_id"]}"',
                "}",
            ]
        )
    return {
        "monitoring": monitoring,
        "manifest_fetch": fetch,
    }


def _gcs_list_command(*, job: dict[str, Any], config: dict[str, str]) -> str:
    if not job["gcs_prefix"]:
        return 'Write-Output "No durable output bucket configured."'
    return (
        f'Invoke-OptionalGcloudStorageLs -Url "{job["gcs_prefix"]}**" '
        f'-Project "{config["project_id"]}" -Label "{job["briefing_type"]}"'
    )


def _summary(*, config: dict[str, str], due_jobs: list[dict[str, Any]]) -> dict[str, Any]:
    missing = []
    if not config["project_id"] or config["project_id"] == "${GCP_PROJECT_ID}":
        missing.append("GCP_PROJECT_ID")
    if not config["durable_output_bucket"]:
        missing.append("DURABLE_OUTPUT_GCS_BUCKET")
    if missing:
        overall = "FAIL"
    elif not due_jobs:
        overall = "NEEDS_REVIEW"
    else:
        overall = "PASS"
    return {
        "overall_status": overall,
        "due_job_count": len(due_jobs),
        "due_briefing_types": [job["briefing_type"] for job in due_jobs],
        "missing_required": missing,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "read_only_monitoring": True,
        "broad_live_telegram_closed": True,
    }


def _write_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    write_json_file(report_dir / "phase15g_first_window_monitoring_plan.json", report)
    (report_dir / "phase15g_first_window_monitoring_plan.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    script_names = {
        "monitoring": "gcloud_11_first_window_targeted_monitoring.dry_run.ps1",
        "manifest_fetch": "gcloud_12_first_window_gcs_manifest_fetch.dry_run.ps1",
    }
    for key, filename in script_names.items():
        (report_dir / filename).write_text(
            _render_script(title=key, commands=report["command_sections"][key]),
            encoding="utf-8",
        )


def _render_script(*, title: str, commands: list[str]) -> str:
    lines = [
        f"# Phase 15G first scheduled dry-run monitoring: {title}",
        "# Read-only GCP/GCS monitoring commands. This script does not send Telegram messages.",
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


def _render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Phase 15G First Scheduled Dry-run Monitoring Plan",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- due_job_count: `{summary['due_job_count']}`",
        f"- gcp_execution_by_cli: `{report['gcp_execution']}`",
        f"- telegram_api_execution_by_cli: `{report['telegram_api_execution']}`",
        "",
        "## Expected Due Jobs",
        "",
        "| Briefing | Send KST | Cloud Run Job | Expected Telegram | GCS Prefix |",
        "|---|---:|---|---|---|",
    ]
    for job in report["due_jobs"]:
        lines.append(
            f"| {job['briefing_type']} | {job['send_time_kst']} | "
            f"{job['cloud_run_job_name']} | {job['expected_telegram_mode']} | "
            f"`{job['gcs_prefix']}` |"
        )
    lines.extend(
        [
            "",
            "## Acceptance Checklist",
            "",
            "- Scheduler jobs remain `ENABLED`.",
            "- Cloud Run executions complete for due jobs.",
            "- `scheduled_job_run_manifest.json` exists under the execution-scoped GCS prefix.",
            "- `durable_output_manifest.json` exists and has `status=completed`.",
            "- Telegram stays in `dry_run` and `api_call_performed=false`.",
            "- Broad scheduled Telegram live remains closed.",
            "",
            "## Artifacts",
            "",
        ]
    )
    for key, value in report["artifacts"].items():
        lines.append(f"- {key}: `{value}`")
    return "\n".join(lines) + "\n"
