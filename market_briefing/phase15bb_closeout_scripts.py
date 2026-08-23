from __future__ import annotations

from pathlib import Path
from typing import Final


PHASE15BB_CLOSEOUT_JOBS: Final = (
    ("morning_briefing", "market-briefing-morning-briefing"),
    ("morning_intraday_briefing", "market-briefing-morning-intraday-briefing"),
    ("afternoon_briefing", "market-briefing-afternoon-briefing"),
    (
        "afternoon_intraday_briefing",
        "market-briefing-afternoon-intraday-briefing",
    ),
    ("closing_briefing", "market-briefing-closing-briefing"),
    ("weekend_news_briefing", "market-briefing-weekend-news-briefing"),
    ("weekly_strategy_report", "market-briefing-weekly-strategy-report"),
    ("monthly_strategy_report", "market-briefing-monthly-strategy-report"),
    ("after_hours_briefing", "market-briefing-after-hours-briefing"),
)


def build_phase15bb_runtime_snapshot_script(
    *,
    date_kst: str,
    project_id: str,
    region: str,
    snapshot_path: Path,
) -> str:
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        "# Phase 15BB read-only closeout runtime snapshot",
        f"$DateKst = '{_ps_literal(date_kst)}'",
        f"$Project = '{_ps_literal(project_id)}'",
        f"$Region = '{_ps_literal(region)}'",
        f"$SnapshotPath = '{_ps_literal(str(snapshot_path.resolve()))}'",
        "$ClosingJob = 'market-briefing-closing-briefing'",
        "$ClosingScheduler = 'scheduler-market-briefing-closing-briefing'",
        (
            "$SchedulerServiceAccount = "
            "\"market-briefing-scheduler@$Project.iam.gserviceaccount.com\""
        ),
        "$Jobs = @(",
    ]
    for briefing_type, job_name in PHASE15BB_CLOSEOUT_JOBS:
        lines.append(
            "  @{ "
            f"BriefingType = '{briefing_type}'; Name = '{job_name}' "
            "}"
        )
    lines.extend(
        [
            ")",
            (
                "$SchedulerState = gcloud scheduler jobs describe $ClosingScheduler "
                "--location $Region --project $Project --format='value(state)'"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler describe failed' }",
            (
                "$Policy = gcloud run jobs get-iam-policy $ClosingJob --region $Region "
                "--project $Project --format=json | ConvertFrom-Json"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Closing Job IAM lookup failed' }",
            "$TemporaryMember = \"serviceAccount:$SchedulerServiceAccount\"",
            "$TemporaryBindingPresent = $false",
            "foreach ($Binding in $Policy.bindings) {",
            (
                "  if ($Binding.role -eq 'roles/run.developer' -and "
                "$Binding.members -contains $TemporaryMember) { "
                "$TemporaryBindingPresent = $true }"
            ),
            "}",
            "$JobStates = @()",
            "foreach ($Expected in $Jobs) {",
            (
                "  $Raw = gcloud run jobs describe $Expected.Name --region $Region "
                "--project $Project --format=json"
            ),
            (
                "  if ($LASTEXITCODE -ne 0) { "
                "throw \"Job describe failed: $($Expected.Name)\" }"
            ),
            "  $Job = $Raw | ConvertFrom-Json",
            "  $Container = $Job.spec.template.spec.template.spec.containers[0]",
            "  $Env = @{}",
            "  foreach ($Item in $Container.env) {",
            "    $ValueProperty = $Item.PSObject.Properties['value']",
            (
                "    if ($null -ne $ValueProperty) { "
                "$Env[$Item.name] = [string]$ValueProperty.Value }"
            ),
            "  }",
            "  $JobStates += [ordered]@{",
            "    briefing_type = $Expected.BriefingType",
            "    llm_mode = [string]$Env['LLM_MODE']",
            "    llm_run_call_budget = [int]$Env['LLM_RUN_CALL_BUDGET']",
            "    llm_max_retries = [int]$Env['LLM_MAX_RETRIES']",
            "    telegram_mode = [string]$Env['TELEGRAM_MODE']",
            "    collector_mode = [string]$Env['COLLECTOR_MODE']",
            "    due_only = [bool]($Container.args -contains '--due-only')",
            "  }",
            "}",
            "$Snapshot = [ordered]@{",
            "  schema_version = 'phase15bb_runtime_state_snapshot.v1'",
            "  date_kst = $DateKst",
            "  project_id = $Project",
            "  region = $Region",
            "  closing_scheduler_state = $SchedulerState.Trim()",
            (
                "  temporary_run_developer_binding_present = "
                "[bool]$TemporaryBindingPresent"
            ),
            "  gcp_mutation_performed = $false",
            "  telegram_api_execution = $false",
            "  jobs = $JobStates",
            "}",
            "$Parent = Split-Path -Parent $SnapshotPath",
            "New-Item -ItemType Directory -Path $Parent -Force | Out-Null",
            "$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)",
            (
                "$SnapshotJson = $Snapshot | ConvertTo-Json -Depth 8"
            ),
            (
                "[System.IO.File]::WriteAllText("
                "$SnapshotPath, $SnapshotJson, $Utf8NoBom)"
            ),
            "Write-Output \"Phase 15BB runtime snapshot written: $SnapshotPath\"",
            "",
        ]
    )
    return "\n".join(lines)


def build_phase15bb_closeout_verification_script(
    *,
    report_dir: Path,
    project_root: Path,
) -> str:
    snapshot_script = report_dir / "gcloud_15bb_closeout_snapshot.dry_run.ps1"
    snapshot = report_dir / "phase15bb_runtime_state_snapshot.json"
    strict_report = report_dir / "phase15ba_scheduled_closing_verification_report.json"
    output_dir = report_dir.parent
    return "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            "Set-StrictMode -Version Latest",
            "# Phase 15BB read-only closeout verification wrapper",
            f"$ProjectRoot = '{_ps_literal(str(project_root.resolve()))}'",
            f"$SnapshotScript = '{_ps_literal(str(snapshot_script.resolve()))}'",
            f"$Snapshot = '{_ps_literal(str(snapshot.resolve()))}'",
            f"$StrictReport = '{_ps_literal(str(strict_report.resolve()))}'",
            f"$OutputDir = '{_ps_literal(str(output_dir.resolve()))}'",
            "if (-not (Test-Path -LiteralPath $StrictReport)) {",
            "  throw 'Phase 15BB strict verification report is missing'",
            "}",
            "Set-Location -LiteralPath $ProjectRoot",
            "powershell -NoProfile -ExecutionPolicy Bypass -File $SnapshotScript",
            "if ($LASTEXITCODE -ne 0) { throw 'Runtime snapshot collection failed' }",
            (
                "python -m market_briefing.phase15bb_closeout verify "
                "--strict-report $StrictReport --runtime-snapshot $Snapshot "
                "--output-dir $OutputDir"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Phase 15BB closeout verification failed' }",
            "Write-Output 'Phase 15BB closeout verification PASS'",
            "",
        ]
    )


def _ps_literal(value: str) -> str:
    return value.replace("'", "''")
