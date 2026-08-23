from __future__ import annotations

from pathlib import Path
from typing import Any

from .automation import AutomationSchedule, build_automation_plan
from .config import RuntimeConfig
from .errors import MarketBriefingError
from .jsonio import write_json_file
from .market_calendar import MarketCalendar


PHASE15AB_REPORT_SCHEMA_VERSION = "phase15ab_limited_scheduled_dry_run_batch.v1"
PHASE15AB_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15ab_limited_scheduled_dry_run_batch"
PHASE15AB_STAGE = "phase15ab_limited_scheduled_dry_run_batch"
PHASE15AB_DEFAULT_TARGET_BRIEFINGS = (
    "morning_intraday_briefing",
    "afternoon_briefing",
    "closing_briefing",
)


class Phase15ABLimitedScheduledDryRunError(MarketBriefingError):
    """Raised when the Phase 15AB limited scheduled dry-run plan is invalid."""


def generate_phase15ab_limited_scheduled_dry_run_plan(
    *,
    schedule: AutomationSchedule,
    date_kst: str,
    output_dir: Path,
    runtime: RuntimeConfig,
    market_calendar: MarketCalendar | None = None,
    target_briefing_types: tuple[str, ...] = PHASE15AB_DEFAULT_TARGET_BRIEFINGS,
    schedule_path: str | None = None,
    durable_output_bucket: str | None = None,
    llm_run_call_budget: int = 8,
    restore_llm_run_call_budget: int = 2,
) -> dict[str, Any]:
    _validate_target_briefings(schedule=schedule, target_briefing_types=target_briefing_types)
    if llm_run_call_budget < 0 or restore_llm_run_call_budget < 0:
        raise Phase15ABLimitedScheduledDryRunError("LLM run call budgets must be non-negative.")

    config = _runtime_config(runtime, durable_output_bucket=durable_output_bucket)
    plan = build_automation_plan(
        schedule=schedule,
        date_kst=date_kst,
        output_dir=output_dir,
        market_calendar=market_calendar,
        due_only=False,
        llm_mode="live",
        collector_mode="live",
        schedule_path=schedule_path,
    )
    all_jobs = [
        _scheduled_job_spec(job=job, config=config, date_kst=date_kst)
        for job in plan["jobs"]
        if job.get("enabled")
    ]
    target_set = set(target_briefing_types)
    target_jobs = [job for job in all_jobs if job["briefing_type"] in target_set]
    non_target_jobs = [job for job in all_jobs if job["briefing_type"] not in target_set]
    checks = _plan_checks(
        config=config,
        target_jobs=target_jobs,
        target_briefing_types=target_briefing_types,
    )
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
        date_kst=date_kst,
        llm_run_call_budget=llm_run_call_budget,
        restore_llm_run_call_budget=restore_llm_run_call_budget,
    )
    report_dir = output_dir / date_kst
    report = {
        "schema_version": PHASE15AB_REPORT_SCHEMA_VERSION,
        "phase": PHASE15AB_STAGE,
        "date_kst": date_kst,
        "timezone": schedule.timezone,
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "resolved_config": config,
        "target_briefing_types": list(target_briefing_types),
        "due_jobs": target_jobs,
        "non_target_jobs": non_target_jobs,
        "checks": checks,
        "llm_call_budget_policy": {
            "target_llm_run_call_budget": llm_run_call_budget,
            "restore_llm_run_call_budget": restore_llm_run_call_budget,
            "estimated_max_provider_calls": len(target_jobs) * llm_run_call_budget,
            "budget_scope": "per Cloud Run Job execution",
            "budget_is_limit_not_target": True,
        },
        "command_sections": command_sections,
        "acceptance_policy": {
            "pass": (
                "Selected target Scheduler jobs run in Telegram dry_run, create completed "
                "scheduled and durable manifests, and perform no Telegram API calls."
            ),
            "needs_review": (
                "A target job is not due, provider limits block completion, manifests are "
                "missing, or quality requires review."
            ),
            "fail": (
                "Telegram live/API call is observed, a non-target job runs during the "
                "isolated batch, or a target job fails for a non-provider-limit reason."
            ),
        },
        "safety_policy": {
            "broad_live_telegram": "closed",
            "expected_cloud_run_telegram_mode": "dry_run",
            "expected_telegram_api_call": False,
            "cli_executes_gcp": False,
            "operator_scripts_required_for_actual_batch": True,
            "restore_required_after_batch": True,
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15ab_limited_scheduled_dry_run_batch.json"),
            "report_md": str(report_dir / "phase15ab_limited_scheduled_dry_run_batch.md"),
            "precheck_script": str(report_dir / "gcloud_15ab_precheck.dry_run.ps1"),
            "isolate_targets_script": str(report_dir / "gcloud_15ab_isolate_targets.operator_run.ps1"),
            "monitoring_script": str(report_dir / "gcloud_15ab_monitoring.dry_run.ps1"),
            "manifest_fetch_script": str(report_dir / "gcloud_15ab_manifest_fetch.dry_run.ps1"),
            "restore_script": str(report_dir / "gcloud_15ab_restore.operator_run.ps1"),
        },
        "next_verification_commands": [
            (
                "python -m market_briefing phase15h-first-window-verification "
                f'--phase15g-report "{report_dir / "phase15ab_limited_scheduled_dry_run_batch.json"}" '
                f'--manifest-dir "{report_dir / "downloaded_manifests"}" '
                "--output-dir outputs\\phase15ab_limited_scheduled_dry_run_batch "
                "--strict-after-window"
            ),
            (
                "python -m market_briefing phase15i-pre-live-security-gate "
                f'--phase15h-report "{report_dir / "phase15h_first_window_verification_report.json"}" '
                "--output-dir outputs\\phase15ab_limited_scheduled_dry_run_batch"
            ),
        ],
    }
    _write_artifacts(report_dir=report_dir, report=report)
    return report


def _validate_target_briefings(
    *,
    schedule: AutomationSchedule,
    target_briefing_types: tuple[str, ...],
) -> None:
    if not target_briefing_types:
        raise Phase15ABLimitedScheduledDryRunError("At least one target briefing type is required.")
    known = {job["briefing_type"] for job in schedule.jobs}
    unknown = [briefing for briefing in target_briefing_types if briefing not in known]
    if unknown:
        raise Phase15ABLimitedScheduledDryRunError(
            "Unknown target briefing type(s): " + ", ".join(unknown)
        )
    if len(set(target_briefing_types)) != len(target_briefing_types):
        raise Phase15ABLimitedScheduledDryRunError("Duplicate target briefing types are not allowed.")
    if len(target_briefing_types) > 3:
        raise Phase15ABLimitedScheduledDryRunError(
            "Phase 15AB is limited to at most 3 target briefing types."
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
        "expected_telegram_mode": "dry_run",
        "expected_api_call_performed": False,
        "expected_durable_files": [
            "scheduled_job_run_manifest.json",
            "durable_output_manifest.json",
        ],
        "gcs_prefix": gcs_prefix,
    }


def _plan_checks(
    *,
    config: dict[str, str],
    target_jobs: list[dict[str, Any]],
    target_briefing_types: tuple[str, ...],
) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    config_issues = []
    if not config["project_id"] or config["project_id"] == "${GCP_PROJECT_ID}":
        config_issues.append({"category": "missing_project_id", "message": "GCP_PROJECT_ID"})
    if not config["durable_output_bucket"]:
        config_issues.append(
            {"category": "missing_durable_output_bucket", "message": "DURABLE_OUTPUT_GCS_BUCKET"}
        )
    checks.append(
        {
            "name": "runtime_metadata_ready",
            "status": "PASS" if not config_issues else "FAIL",
            "issues": config_issues,
        }
    )

    found = {job["briefing_type"] for job in target_jobs}
    missing_targets = [briefing for briefing in target_briefing_types if briefing not in found]
    checks.append(
        {
            "name": "target_jobs_resolved",
            "status": "PASS" if not missing_targets else "FAIL",
            "target_count": len(target_jobs),
            "issues": [
                {"category": "missing_target_job", "message": briefing}
                for briefing in missing_targets
            ],
        }
    )

    not_due = [job["briefing_type"] for job in target_jobs if not job["schedule_due"]]
    checks.append(
        {
            "name": "target_jobs_due_on_date",
            "status": "PASS" if not not_due else "NEEDS_REVIEW",
            "not_due_briefing_types": not_due,
            "issues": [
                {"category": "target_not_due_on_date", "message": briefing}
                for briefing in not_due
            ],
        }
    )

    checks.append(
        {
            "name": "live_transition_boundary",
            "status": "PASS",
            "broad_scheduled_telegram_live": "closed",
            "expected_telegram_mode": "dry_run",
            "this_plan_enables_live": False,
            "issues": [],
        }
    )
    return checks


def _summary(
    *,
    checks: list[dict[str, Any]],
    target_jobs: list[dict[str, Any]],
    non_target_jobs: list[dict[str, Any]],
    llm_run_call_budget: int,
) -> dict[str, Any]:
    statuses = [check["status"] for check in checks]
    if "FAIL" in statuses:
        overall_status = "FAIL"
    elif "NEEDS_REVIEW" in statuses:
        overall_status = "NEEDS_REVIEW"
    else:
        overall_status = "PASS"
    return {
        "overall_status": overall_status,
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
        "restore_required_after_batch": True,
    }


def _command_sections(
    *,
    config: dict[str, str],
    target_jobs: list[dict[str, Any]],
    non_target_jobs: list[dict[str, Any]],
    date_kst: str,
    llm_run_call_budget: int,
    restore_llm_run_call_budget: int,
) -> dict[str, list[str]]:
    precheck = [
        f'gcloud scheduler jobs list --location "{config["scheduler_region"]}" '
        f'--project "{config["project_id"]}" '
        '--format "table(name.basename(),state,schedule,timeZone,lastAttemptTime)"',
    ]
    for job in target_jobs:
        precheck.extend(
            [
                f'Write-Output "=== target precheck: {job["briefing_type"]} ==="',
                _cloud_run_env_guard_command(
                    job_name=job["cloud_run_job_name"],
                    config=config,
                    expected_budget=str(restore_llm_run_call_budget),
                ),
                _scheduler_describe_command(job=job, config=config),
            ]
        )
    for job in non_target_jobs:
        precheck.extend(
            [
                f'Write-Output "=== non-target status: {job["briefing_type"]} ==="',
                _scheduler_describe_command(job=job, config=config),
            ]
        )

    isolate = [
        "# Operator-reviewed mutation script.",
        "# This keeps Telegram in dry_run, pauses non-target schedulers, resumes target schedulers,",
        "# and temporarily raises only target jobs' LLM_RUN_CALL_BUDGET for this dry-run batch.",
    ]
    for job in non_target_jobs:
        isolate.append(
            f'gcloud scheduler jobs pause "{job["scheduler_job_name"]}" '
            f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}"'
        )
    for job in target_jobs:
        isolate.extend(
            [
                (
                    f'gcloud run jobs update "{job["cloud_run_job_name"]}" '
                    f'--region "{config["region"]}" --project "{config["project_id"]}" '
                    '--update-env-vars '
                    f'"TELEGRAM_MODE=dry_run,LLM_RUN_CALL_BUDGET={llm_run_call_budget},'
                    'DURABLE_OUTPUT_STORE=gcs,TELEGRAM_IDEMPOTENCY_STORE=gcs"'
                ),
                (
                    f'gcloud scheduler jobs resume "{job["scheduler_job_name"]}" '
                    f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}"'
                ),
            ]
        )

    monitoring = [
        f'gcloud scheduler jobs list --location "{config["scheduler_region"]}" '
        f'--project "{config["project_id"]}" '
        '--format "table(name.basename(),state,lastAttemptTime)"',
    ]
    for job in target_jobs:
        monitoring.extend(
            [
                f'Write-Output "=== monitor: {job["briefing_type"]} ==="',
                (
                    f'gcloud run jobs executions list --job "{job["cloud_run_job_name"]}" '
                    f'--region "{config["region"]}" --project "{config["project_id"]}" '
                    '--limit 5 --format "table(name.basename(),createTime,completionTime)"'
                ),
                (
                    'gcloud logging read '
                    f'\'resource.type="cloud_run_job" AND resource.labels.job_name="{job["cloud_run_job_name"]}"\' '
                    f'--limit 50 --format "table(timestamp,severity,textPayload)" '
                    f'--project "{config["project_id"]}"'
                ),
                _gcs_list_command(job=job, config=config),
            ]
        )

    fetch = [
        "$ErrorActionPreference = 'Stop'",
        f'$OutRoot = Join-Path (Get-Location) "outputs\\phase15ab_limited_scheduled_dry_run_batch\\{date_kst}\\downloaded_manifests"',
        "New-Item -ItemType Directory -Force -Path $OutRoot | Out-Null",
    ]
    for job in target_jobs:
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

    restore = [
        "# Operator-reviewed restore script. Run this after the scheduled dry-run batch.",
    ]
    for job in target_jobs:
        restore.append(
            f'gcloud run jobs update "{job["cloud_run_job_name"]}" '
            f'--region "{config["region"]}" --project "{config["project_id"]}" '
            '--update-env-vars '
            f'"TELEGRAM_MODE=dry_run,LLM_RUN_CALL_BUDGET={restore_llm_run_call_budget}"'
        )
    for job in target_jobs + non_target_jobs:
        restore.append(
            f'gcloud scheduler jobs resume "{job["scheduler_job_name"]}" '
            f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}"'
        )
    return {
        "precheck": precheck,
        "isolate_targets": isolate,
        "monitoring": monitoring,
        "manifest_fetch": fetch,
        "restore": restore,
    }


def _cloud_run_env_guard_command(
    *,
    job_name: str,
    config: dict[str, str],
    expected_budget: str,
) -> str:
    budget_check = ""
    if expected_budget:
        budget_check = (
            f'if ($env["LLM_RUN_CALL_BUDGET"] -ne "{expected_budget}") '
            f'{{ throw "{job_name}: LLM_RUN_CALL_BUDGET must be {expected_budget}" }}; '
        )
    return (
        f'$job = gcloud run jobs describe "{job_name}" '
        f'--region "{config["region"]}" --project "{config["project_id"]}" '
        f'--format json | ConvertFrom-Json; '
        "$env = @{}; "
        '$job.spec.template.spec.template.spec.containers[0].env | ForEach-Object { $env[$_.name] = $_.value }; '
        f'if ($env["TELEGRAM_MODE"] -ne "dry_run") {{ throw "{job_name}: TELEGRAM_MODE must stay dry_run" }}; '
        f'if ($env["DURABLE_OUTPUT_STORE"] -ne "gcs") {{ throw "{job_name}: DURABLE_OUTPUT_STORE must be gcs" }}; '
        f'if ($env["TELEGRAM_IDEMPOTENCY_STORE"] -ne "gcs") {{ throw "{job_name}: TELEGRAM_IDEMPOTENCY_STORE must be gcs" }}; '
        f"{budget_check}"
        f'Write-Output "{job_name}: env guard passed"'
    )


def _scheduler_describe_command(*, job: dict[str, Any], config: dict[str, str]) -> str:
    return (
        f'gcloud scheduler jobs describe "{job["scheduler_job_name"]}" '
        f'--location "{config["scheduler_region"]}" --project "{config["project_id"]}" '
        '--format "yaml(name,state,schedule,timeZone,lastAttemptTime)"'
    )


def _gcs_list_command(*, job: dict[str, Any], config: dict[str, str]) -> str:
    if not job["gcs_prefix"]:
        return 'Write-Output "No durable output bucket configured."'
    return (
        f'Invoke-OptionalGcloudStorageLs -Url "{job["gcs_prefix"]}**" '
        f'-Project "{config["project_id"]}" -Label "{job["briefing_type"]}"'
    )


def _write_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15ab_limited_scheduled_dry_run_batch.json", report)
    (report_dir / "phase15ab_limited_scheduled_dry_run_batch.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    script_names = {
        "precheck": "gcloud_15ab_precheck.dry_run.ps1",
        "isolate_targets": "gcloud_15ab_isolate_targets.operator_run.ps1",
        "monitoring": "gcloud_15ab_monitoring.dry_run.ps1",
        "manifest_fetch": "gcloud_15ab_manifest_fetch.dry_run.ps1",
        "restore": "gcloud_15ab_restore.operator_run.ps1",
    }
    for key, filename in script_names.items():
        (report_dir / filename).write_text(
            _render_script(title=key, commands=report["command_sections"][key]),
            encoding="utf-8",
        )


def _render_script(*, title: str, commands: list[str]) -> str:
    lines = [
        f"# Phase 15AB limited scheduled dry-run batch: {title}",
        "# Generated by the CLI. Review before running.",
        "# Telegram live is not enabled by this script.",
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
        "# Phase 15AB Limited Scheduled Dry-run Batch Plan",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- target_job_count: `{summary['target_job_count']}`",
        f"- target_briefing_types: `{', '.join(summary['target_briefing_types'])}`",
        f"- llm_run_call_budget: `{summary['llm_run_call_budget']}`",
        f"- estimated_max_provider_calls: `{summary['estimated_max_provider_calls']}`",
        f"- telegram_api_execution_by_cli: `{report['telegram_api_execution']}`",
        f"- gcp_execution_by_cli: `{report['gcp_execution']}`",
        "",
        "## Target Jobs",
        "",
        "| Briefing | Send KST | Due | Cloud Run Job | Expected Telegram | GCS Prefix |",
        "|---|---:|---|---|---|---|",
    ]
    for job in report["due_jobs"]:
        lines.append(
            f"| {job['briefing_type']} | {job['send_time_kst']} | "
            f"{job['schedule_due']} | {job['cloud_run_job_name']} | "
            f"{job['expected_telegram_mode']} | `{job['gcs_prefix']}` |"
        )
    lines.extend(
        [
            "",
            "## Operator Sequence",
            "",
            "1. Run the precheck script and confirm all target Cloud Run Jobs are `TELEGRAM_MODE=dry_run`.",
            "2. Run the isolate-targets script only when ready for the limited scheduled window.",
            "3. Wait for the target scheduled send times.",
            "4. Run the monitoring and manifest-fetch scripts.",
            "5. Run Phase 15H strict verification and Phase 15I security gate.",
            "6. Run the restore script after the batch window.",
            "",
            "## Safety",
            "",
            "- This CLI does not execute GCP commands.",
            "- Generated operator scripts do not enable Telegram live.",
            "- Broad scheduled Telegram live remains closed.",
            "- Restore target jobs to the normal low call budget after the batch.",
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
