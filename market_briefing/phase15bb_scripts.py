from __future__ import annotations

from dataclasses import dataclass

from .phase15bb_task_scripts import (
    Phase15BBTaskScriptContext,
    build_phase15bb_task_scripts,
)


PHASE15BB_JOBS = (
    "market-briefing-morning-briefing",
    "market-briefing-morning-intraday-briefing",
    "market-briefing-afternoon-briefing",
    "market-briefing-afternoon-intraday-briefing",
    "market-briefing-closing-briefing",
    "market-briefing-weekend-news-briefing",
    "market-briefing-weekly-strategy-report",
    "market-briefing-monthly-strategy-report",
    "market-briefing-after-hours-briefing",
)


@dataclass(frozen=True, slots=True)
class Phase15BBScriptContext:
    date_kst: str
    project_id: str
    region: str
    durable_output_bucket: str
    expected_image: str
    service_account: str
    queue_name: str
    task_id: str
    live_budget: int
    safe_budget: int
    live_max_retries: int
    safe_max_retries: int


@dataclass(frozen=True, slots=True)
class Phase15BBScripts:
    current_state: str
    normalize_defaults: str
    post_normalization_precheck: str
    cloud_tasks_setup: str
    isolate_closing_scheduler: str
    schedule_one_shot: str
    status: str
    manifest_fetch: str
    verify: str
    iam_cleanup: str
    closeout_with_cleanup: str


def build_phase15bb_scripts(context: Phase15BBScriptContext) -> Phase15BBScripts:
    task_scripts = build_phase15bb_task_scripts(
        Phase15BBTaskScriptContext(
            date_kst=context.date_kst,
            project_id=context.project_id,
            region=context.region,
            service_account=context.service_account,
            queue_name=context.queue_name,
            task_id=context.task_id,
        )
    )
    return Phase15BBScripts(
        current_state=_current_state_script(context),
        normalize_defaults=_normalize_defaults_script(context),
        post_normalization_precheck=_post_normalization_precheck_script(context),
        cloud_tasks_setup=task_scripts.setup,
        isolate_closing_scheduler=task_scripts.isolate_scheduler,
        schedule_one_shot=task_scripts.schedule_one_shot,
        status=task_scripts.status,
        manifest_fetch=_manifest_fetch_script(context),
        verify=_verify_script(context),
        iam_cleanup=task_scripts.cleanup,
        closeout_with_cleanup=_closeout_with_cleanup_script(context),
    )


def _header(title: str, context: Phase15BBScriptContext) -> list[str]:
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"# {title}",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        "$JobName = 'market-briefing-closing-briefing'",
        "",
    ]


def _job_array() -> list[str]:
    lines = ["$Jobs = @("]
    lines.extend(f"  '{job}'" for job in PHASE15BB_JOBS)
    lines.extend([")", ""])
    return lines


def _container_helpers() -> list[str]:
    return [
        "function Get-Container([string]$Name) {",
        "  $Raw = gcloud run jobs describe $Name --region $Region --project $Project --format=json",
        "  if ($LASTEXITCODE -ne 0) { throw \"Job describe failed: $Name\" }",
        "  $Job = $Raw | ConvertFrom-Json",
        "  return $Job.spec.template.spec.template.spec.containers[0]",
        "}",
        "function Get-PlainEnv($Container) {",
        "  $EnvMap = @{}",
        "  foreach ($Item in $Container.env) {",
        "    $ValueProperty = $Item.PSObject.Properties['value']",
        "    if ($null -ne $ValueProperty) { $EnvMap[$Item.name] = [string]$ValueProperty.Value }",
        "  }",
        "  return $EnvMap",
        "}",
        "",
    ]


def _current_state_script(context: Phase15BBScriptContext) -> str:
    lines = _header("Phase 15BB read-only current-state inspection", context)
    lines.extend(_job_array())
    lines.extend(_container_helpers())
    lines.extend(
        [
            "$Rows = foreach ($Name in $Jobs) {",
            "  $Container = Get-Container $Name",
            "  $EnvMap = Get-PlainEnv $Container",
            "  [PSCustomObject]@{Job=$Name;Image=$Container.image;LlmMode=$EnvMap['LLM_MODE'];Budget=$EnvMap['LLM_RUN_CALL_BUDGET'];MaxRetries=$EnvMap['LLM_MAX_RETRIES'];TelegramMode=$EnvMap['TELEGRAM_MODE'];CollectorMode=$EnvMap['COLLECTOR_MODE']}",
            "}",
            "$Rows | Format-Table -AutoSize",
            "gcloud scheduler jobs describe 'scheduler-market-briefing-closing-briefing' --location $Region --project $Project --format='yaml(name,schedule,timeZone,state,lastAttemptTime)'",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler describe failed' }",
            "Write-Output 'Phase 15BB current-state inspection completed'",
            "",
        ]
    )
    return "\n".join(lines)


def _normalize_defaults_script(context: Phase15BBScriptContext) -> str:
    lines = _header("Phase 15BB operator-approved safe-default normalization", context)
    for job in PHASE15BB_JOBS:
        lines.extend(
            [
                f"$JobName = '{job}'",
                f'gcloud run jobs update $JobName --update-env-vars "LLM_MODE=sample,LLM_RUN_CALL_BUDGET={context.safe_budget},LLM_MAX_RETRIES={context.safe_max_retries},TELEGRAM_MODE=dry_run" --region $Region --project $Project --quiet',
                "if ($LASTEXITCODE -ne 0) { throw \"Safe-default normalization failed: $JobName\" }",
            ]
        )
    lines.extend(
        [
            "Write-Output 'Phase 15BB safe-default normalization completed: 9/9'",
            "Write-Output 'Run the separate post-normalization precheck before scheduling.'",
            "",
        ]
    )
    return "\n".join(lines)


def _post_normalization_precheck_script(context: Phase15BBScriptContext) -> str:
    lines = _header("Phase 15BB read-only post-normalization precheck", context)
    lines.extend(_job_array())
    lines.extend(_container_helpers())
    lines.extend(
        [
            f"$ExpectedImage = '{context.expected_image}'",
            "foreach ($Name in $Jobs) {",
            "  $Container = Get-Container $Name",
            "  $EnvMap = Get-PlainEnv $Container",
            "  if ($Container.image -ne $ExpectedImage) { throw \"Unexpected image: $Name\" }",
            "  if ($EnvMap['LLM_MODE'] -ne 'sample') { throw \"LLM_MODE must be sample: $Name\" }",
            f"  if ($EnvMap['LLM_RUN_CALL_BUDGET'] -ne '{context.safe_budget}') {{ throw \"Budget must be {context.safe_budget}: $Name\" }}",
            f"  if ($EnvMap['LLM_MAX_RETRIES'] -ne '{context.safe_max_retries}') {{ throw \"Max retries must be {context.safe_max_retries}: $Name\" }}",
            "  if ($EnvMap['TELEGRAM_MODE'] -ne 'dry_run') { throw \"Telegram must be dry_run: $Name\" }",
            "  if ($EnvMap['COLLECTOR_MODE'] -ne 'live') { throw \"Collector must be live: $Name\" }",
            "  if ($Container.args -notcontains '--due-only') { throw \"--due-only missing: $Name\" }",
            "}",
            "$Scheduler = (gcloud scheduler jobs describe 'scheduler-market-briefing-closing-briefing' --location $Region --project $Project --format=json | ConvertFrom-Json)",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler describe failed' }",
            "if ($Scheduler.state -ne 'ENABLED' -or $Scheduler.schedule -ne '20 16 * * 1-5' -or $Scheduler.timeZone -ne 'Asia/Seoul') { throw 'Closing Scheduler guard failed' }",
            "Write-Output 'Phase 15BB post-normalization precheck PASS: 9/9'",
            "",
        ]
    )
    return "\n".join(lines)


def _manifest_fetch_script(context: Phase15BBScriptContext) -> str:
    lines = _header("Phase 15BB read-only manifest fetch", context)
    lines.extend(
        [
            f"$Prefix = 'gs://{context.durable_output_bucket}/scheduled_outputs/{context.date_kst}/closing_briefing'",
            "$Destination = Join-Path $PSScriptRoot 'downloaded_manifests'",
            "New-Item -ItemType Directory -Force -Path $Destination | Out-Null",
            "$Found = gcloud storage ls \"$Prefix/**/scheduled_job_run_manifest.json\"",
            "if ($LASTEXITCODE -ne 0 -or -not $Found) { throw 'No Phase 15BB closing manifest found' }",
            "gcloud storage rsync -r $Prefix $Destination --quiet",
            "if ($LASTEXITCODE -ne 0) { throw 'Phase 15BB manifest fetch failed' }",
            "Write-Output 'Phase 15BB manifest fetch completed'",
            "",
        ]
    )
    return "\n".join(lines)


def _verify_script(context: Phase15BBScriptContext) -> str:
    lines = _header("Phase 15BB read-only strict verification", context)
    lines.extend(
        [
            "$PhaseDir = $PSScriptRoot",
            "$PlanPath = Join-Path $PhaseDir 'phase15bb_cloud_task_plan.json'",
            "$ManifestDir = Join-Path $PhaseDir 'downloaded_manifests'",
            "$OutputDir = Split-Path $PhaseDir -Parent",
            "if (-not (Test-Path -LiteralPath $PlanPath)) { throw 'Phase 15BB plan is missing' }",
            "if (-not (Test-Path -LiteralPath $ManifestDir)) { throw 'Downloaded manifests are missing' }",
            "python -m market_briefing phase15ba-scheduled-closing-verification --phase15ba-report $PlanPath --manifest-dir $ManifestDir --output-dir $OutputDir --strict-after-window",
            "$VerifyExit = $LASTEXITCODE",
            "if ($VerifyExit -ne 0) { throw \"Phase 15BB strict verification failed with exit code $VerifyExit\" }",
            "Write-Output 'Phase 15BB strict verification PASS'",
            "",
        ]
    )
    return "\n".join(lines)


def _closeout_with_cleanup_script(context: Phase15BBScriptContext) -> str:
    lines = _header(
        "Phase 15BB operator-approved strict closeout with guaranteed cleanup",
        context,
    )
    lines.extend(
        [
            f"$NotBefore = [DateTimeOffset]::Parse('{context.date_kst}T16:45:00+09:00')",
            "if ([DateTimeOffset]::Now -lt $NotBefore) { throw 'Refusing Phase 15BB closeout before the strict window' }",
            "$PhaseDir = $PSScriptRoot",
            "$PrimaryFailure = $null",
            "$CleanupFailures = @()",
            "$CloseoutFailure = $null",
            "function Invoke-CheckedScript([string]$Name) {",
            "  $Path = Join-Path $PhaseDir $Name",
            "  if (-not (Test-Path -LiteralPath $Path)) { throw \"Missing Phase 15BB script: $Name\" }",
            "  powershell -NoProfile -ExecutionPolicy Bypass -File $Path",
            "  if ($LASTEXITCODE -ne 0) { throw \"Phase 15BB script failed: $Name\" }",
            "}",
            "try {",
            "  Invoke-CheckedScript 'gcloud_15bb_manifest_fetch.dry_run.ps1'",
            "  Invoke-CheckedScript 'gcloud_15bb_verify.dry_run.ps1'",
            "} catch {",
            "  $PrimaryFailure = $_.Exception.Message",
            "} finally {",
            "  foreach ($CleanupScript in @(",
            "    'gcloud_15bb_normalize_defaults.operator_run.ps1',",
            "    'gcloud_15bb_iam_cleanup.operator_run.ps1',",
            "    'gcloud_15bb_post_normalization_precheck.dry_run.ps1'",
            "  )) {",
            "    try { Invoke-CheckedScript $CleanupScript }",
            "    catch { $CleanupFailures += $_.Exception.Message }",
            "  }",
            "}",
            "try {",
            "  Invoke-CheckedScript 'phase15bb_closeout_verify.dry_run.ps1'",
            "} catch {",
            "  $CloseoutFailure = $_.Exception.Message",
            "}",
            "$Failures = @()",
            "if ($null -ne $PrimaryFailure) { $Failures += $PrimaryFailure }",
            "if ($CleanupFailures.Count -gt 0) { $Failures += $CleanupFailures }",
            "if ($null -ne $CloseoutFailure) { $Failures += $CloseoutFailure }",
            "if ($Failures.Count -gt 0) { throw ('Phase 15BB closeout completed with failures: ' + ($Failures -join '; ')) }",
            "Write-Output 'Phase 15BB strict verification, restoration, and closeout PASS'",
            "",
        ]
    )
    return "\n".join(lines)
