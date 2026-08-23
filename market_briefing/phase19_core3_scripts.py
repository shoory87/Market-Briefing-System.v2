from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class Phase19ScriptContext:
    date_kst: date
    project_id: str
    region: str
    artifact_bucket: str


@dataclass(frozen=True, slots=True)
class Phase19Scripts:
    precheck: str
    arm: str
    monitor: str
    fetch: str
    restore: str
    closeout: str


_TARGETS = (
    (
        "morning_intraday_briefing",
        "market-briefing-morning-intraday-briefing",
        "scheduler-market-briefing-morning-intraday-briefing",
        "40 10",
    ),
    (
        "afternoon_briefing",
        "market-briefing-afternoon-briefing",
        "scheduler-market-briefing-afternoon-briefing",
        "30 12",
    ),
    (
        "closing_briefing",
        "market-briefing-closing-briefing",
        "scheduler-market-briefing-closing-briefing",
        "20 16",
    ),
)

_ALL_JOBS = (
    ("morning_briefing", "market-briefing-morning-briefing"),
    ("morning_intraday_briefing", "market-briefing-morning-intraday-briefing"),
    ("afternoon_briefing", "market-briefing-afternoon-briefing"),
    ("afternoon_intraday_briefing", "market-briefing-afternoon-intraday-briefing"),
    ("closing_briefing", "market-briefing-closing-briefing"),
    ("weekend_news_briefing", "market-briefing-weekend-news-briefing"),
    ("weekly_strategy_report", "market-briefing-weekly-strategy-report"),
    ("monthly_strategy_report", "market-briefing-monthly-strategy-report"),
    ("after_hours_briefing", "market-briefing-after-hours-briefing"),
)


def build_phase19_scripts(context: Phase19ScriptContext) -> Phase19Scripts:
    return Phase19Scripts(
        precheck=_precheck(context),
        arm=_arm(context),
        monitor=_monitor(context),
        fetch=_fetch(context),
        restore=_restore(context),
        closeout=_closeout(context),
    )


def _header(context: Phase19ScriptContext, title: str) -> list[str]:
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"# {title}",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        f"$DateKst = '{context.date_kst.isoformat()}'",
        f"$ArtifactBucket = '{context.artifact_bucket}'",
        "",
    ]


def _target_rows(context: Phase19ScriptContext) -> list[str]:
    day = context.date_kst.day
    month = context.date_kst.month
    rows = ["$Targets = @("]
    for briefing, job, scheduler, clock in _TARGETS:
        rows.append(
            "  [pscustomobject]@{"
            f"Briefing='{briefing}';Job='{job}';Scheduler='{scheduler}';"
            f"ExactSchedule='{clock} {day} {month} *';"
            f"RegularSchedule='{clock} * * 1-5'"
            "}"
        )
    rows.extend([")", ""])
    return rows


def _all_job_rows() -> list[str]:
    rows = ["$AllJobs = @("]
    rows.extend(
        "  [pscustomobject]@{"
        f"Briefing='{briefing}';Job='{job}'"
        "}"
        for briefing, job in _ALL_JOBS
    )
    rows.extend([")", ""])
    return rows


def _scheduled_job_args(
    briefing_type: str,
    *,
    confirm_live_send: bool,
) -> str:
    args = [
        "scheduled-briefing-job",
        "--briefing-type",
        briefing_type,
        "--schedule",
        "configs/automation_schedule.example.json",
        "--output-dir",
        "/workspace/outputs",
        "--due-only",
    ]
    if confirm_live_send:
        args.append("--confirm-live-send")
    return ",".join(args)


def _precheck(context: Phase19ScriptContext) -> str:
    lines = _header(context, "Phase 19 Day read-only precheck")
    lines.extend(_target_rows(context))
    lines.extend(
        [
            "$JobsJson = gcloud run jobs list --project $Project --region $Region "
            "--format=json",
            "$Jobs = $JobsJson | ConvertFrom-Json",
            "if ($LASTEXITCODE -ne 0 -or $Jobs.Count -ne 9) { "
            "throw 'Expected exactly nine Cloud Run Jobs' }",
            "foreach ($Job in $Jobs) {",
            "  $Env = @{}",
            "  foreach ($Item in @($Job.spec.template.spec.template.spec.containers[0].env)) {",
            "    if ($Item.PSObject.Properties.Name -contains 'value') { "
            "$Env[[string]$Item.name] = [string]$Item.value }",
            "  }",
            "  if ($Env['LLM_MODE'] -ne 'sample' -or "
            "$Env['LLM_RUN_CALL_BUDGET'] -ne '2' -or "
            "$Env['LLM_MAX_RETRIES'] -ne '0' -or "
            "$Env['TELEGRAM_MODE'] -ne 'dry_run') { "
            "throw \"Unsafe base Job: $($Job.metadata.name)\" }",
            "  $ArgsList = @($Job.spec.template.spec.template.spec.containers[0].args)",
            "  if ($ArgsList -contains '--confirm-live-send') { "
            "throw \"Unsafe base Job args: $($Job.metadata.name)\" }",
            "}",
            "$SchedulersJson = gcloud scheduler jobs list --project $Project "
            "--location $Region --format=json",
            "$Schedulers = $SchedulersJson | ConvertFrom-Json",
            "if ($LASTEXITCODE -ne 0) { throw 'Scheduler inventory failed' }",
            "$BriefingSchedulers = @($Schedulers | Where-Object { "
            "$_.name -match 'scheduler-market-briefing-' })",
            "if ($BriefingSchedulers.Count -ne 9 -or "
            "@($BriefingSchedulers | Where-Object { $_.state -ne 'ENABLED' }).Count -ne 0) { "
            "throw 'Expected nine enabled briefing Schedulers' }",
            "Write-Output 'PASS: Phase 19 read-only precheck'",
            "",
        ]
    )
    return "\n".join(lines)


def _arm(context: Phase19ScriptContext) -> str:
    lines = [
        "param([switch]$ConfirmCore3Day)",
        *_header(context, "Phase 19 approved core-3 exact-date arm"),
        *_target_rows(context),
        "if (-not $ConfirmCore3Day) { throw 'Explicit -ConfirmCore3Day is required' }",
        f"$Deadline = [DateTimeOffset]::Parse('{context.date_kst.isoformat()}T10:30:00+09:00')",
        "if ([DateTimeOffset]::Now -ge $Deadline) { throw 'Refusing late Phase 19 arm' }",
        "& (Join-Path $PSScriptRoot 'gcloud_19_precheck.dry_run.ps1')",
        "if ($LASTEXITCODE -ne 0) { throw 'Phase 19 precheck failed' }",
        "try {",
        "  foreach ($Target in $Targets) {",
        "    gcloud scheduler jobs update http $Target.Scheduler --project $Project "
        "--location $Region --schedule $Target.ExactSchedule --time-zone Asia/Seoul --quiet",
        "    if ($LASTEXITCODE -ne 0) { throw \"Scheduler exact-date update failed: $($Target.Scheduler)\" }",
        "  }",
        "  foreach ($Target in $Targets) {",
        "    gcloud run jobs update $Target.Job --project $Project --region $Region "
        f'--args "{_scheduled_job_args("$($Target.Briefing)", confirm_live_send=True)}" '
        "--update-env-vars "
        "\"LLM_MODE=live,LLM_RUN_CALL_BUDGET=10,LLM_MAX_RETRIES=0,"
        "LLM_TIMEOUT_SECONDS=60,TELEGRAM_MODE=live\" --quiet",
        "    if ($LASTEXITCODE -ne 0) { throw \"Core-3 live profile failed: $($Target.Job)\" }",
        "  }",
        "} catch {",
        "  & (Join-Path $PSScriptRoot 'gcloud_19_restore_safe.operator_run.ps1') "
        "-ConfirmRestore",
        "  throw",
        "}",
        "Write-Output 'Phase 19 Day armed; no execution was started early'",
        "",
    ]
    return "\n".join(lines)


def _monitor(context: Phase19ScriptContext) -> str:
    lines = _header(context, "Phase 19 read-only execution monitoring")
    lines.extend(_target_rows(context))
    lines.extend(
        [
            "foreach ($Target in $Targets) {",
            "  Write-Output \"=== $($Target.Briefing) ===\"",
            "  gcloud run jobs executions list --job $Target.Job --project $Project "
            "--region $Region --limit 5 "
            "--format='table(name.basename(),createTime,completionTime,succeededCount,failedCount)'",
            "  if ($LASTEXITCODE -ne 0) { throw \"Execution lookup failed: $($Target.Job)\" }",
            "}",
            "Write-Output 'PASS: Phase 19 monitoring completed'",
            "",
        ]
    )
    return "\n".join(lines)


def _fetch(context: Phase19ScriptContext) -> str:
    lines = _header(context, "Phase 19 read-only manifest fetch")
    lines.extend(
        [
            "$Destination = Join-Path $PSScriptRoot 'downloaded_manifests'",
            "New-Item -ItemType Directory -Force -Path $Destination | Out-Null",
            "$Source = \"gs://$ArtifactBucket/scheduled_outputs/$DateKst\"",
            "gcloud storage cp --recursive $Source $Destination --project $Project",
            "if ($LASTEXITCODE -ne 0) { throw 'Phase 19 manifest fetch failed' }",
            "Write-Output 'PASS: Phase 19 manifests fetched'",
            "",
        ]
    )
    return "\n".join(lines)


def _restore(context: Phase19ScriptContext) -> str:
    lines = [
        "param([switch]$ConfirmRestore)",
        *_header(context, "Phase 19 safe base-profile restore"),
        *_target_rows(context),
        *_all_job_rows(),
        "if (-not $ConfirmRestore) { throw 'Explicit -ConfirmRestore is required' }",
        "foreach ($Job in $AllJobs) {",
        "  gcloud run jobs update $Job.Job --project $Project --region $Region "
        f'--args "{_scheduled_job_args("$($Job.Briefing)", confirm_live_send=False)}" '
        "--update-env-vars "
        "\"LLM_MODE=sample,LLM_RUN_CALL_BUDGET=2,LLM_MAX_RETRIES=0,"
        "LLM_TIMEOUT_SECONDS=60,TELEGRAM_MODE=dry_run\" --quiet",
        "  if ($LASTEXITCODE -ne 0) { throw \"Safe Job restore failed: $($Job.Job)\" }",
        "}",
        "foreach ($Target in $Targets) {",
        "  gcloud scheduler jobs update http $Target.Scheduler --project $Project "
        "--location $Region --schedule $Target.RegularSchedule "
        "--time-zone Asia/Seoul --quiet",
        "  if ($LASTEXITCODE -ne 0) { throw \"Scheduler restore failed: $($Target.Scheduler)\" }",
        "}",
        "& (Join-Path $PSScriptRoot 'gcloud_19_precheck.dry_run.ps1')",
        "if ($LASTEXITCODE -ne 0) { throw 'Safe runtime verification failed' }",
        "Write-Output 'PASS: Phase 19 runtime restored to safe defaults'",
        "",
    ]
    return "\n".join(lines)


def _closeout(context: Phase19ScriptContext) -> str:
    lines = [
        "param([switch]$ConfirmCloseout)",
        *_header(context, "Phase 19 strict verification and guaranteed restore"),
        "if (-not $ConfirmCloseout) { throw 'Explicit -ConfirmCloseout is required' }",
        f"$NotBefore = [DateTimeOffset]::Parse('{context.date_kst.isoformat()}T16:35:00+09:00')",
        "if ([DateTimeOffset]::Now -lt $NotBefore) { throw 'Refusing early Phase 19 closeout' }",
        "$VerifyExit = 0",
        "try {",
        "  & (Join-Path $PSScriptRoot 'gcloud_19_fetch_manifests.dry_run.ps1')",
        "  if ($LASTEXITCODE -ne 0) { $VerifyExit = $LASTEXITCODE }",
        "  if ($VerifyExit -eq 0) {",
        "    python -m market_briefing phase15ae-limited-live-rollout-verification "
        "--phase15ae-report (Join-Path $PSScriptRoot 'phase19_verification_input.json') "
        "--manifest-dir (Join-Path $PSScriptRoot 'downloaded_manifests') "
        "--output-dir (Split-Path $PSScriptRoot -Parent) --strict-after-rollout",
        "    if ($LASTEXITCODE -ne 0) { $VerifyExit = $LASTEXITCODE }",
        "  }",
        "} finally {",
        "  & (Join-Path $PSScriptRoot 'gcloud_19_restore_safe.operator_run.ps1') "
        "-ConfirmRestore",
        "  if ($LASTEXITCODE -ne 0) { throw 'Phase 19 guaranteed restore failed' }",
        "}",
        "if ($VerifyExit -ne 0) { throw 'Phase 19 strict verification failed' }",
        "Write-Output 'PASS: Phase 19 strict verification and restore completed'",
        "",
    ]
    return "\n".join(lines)
