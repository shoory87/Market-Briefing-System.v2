from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Phase15BAScriptContext:
    date_kst: str
    project_id: str
    region: str
    durable_output_bucket: str
    expected_image: str
    live_budget: int
    restore_budget: int


@dataclass(frozen=True, slots=True)
class Phase15BACloudScripts:
    precheck: str
    prepare: str
    restore: str
    manifest_fetch: str


def build_phase15ba_cloud_scripts(
    context: Phase15BAScriptContext,
) -> Phase15BACloudScripts:
    return Phase15BACloudScripts(
        precheck=_precheck_script(context),
        prepare=_prepare_script(context),
        restore=_restore_script(context),
        manifest_fetch=_manifest_fetch_script(context),
    )


def _header(title: str, context: Phase15BAScriptContext) -> list[str]:
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"# {title}",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        "$JobName = 'market-briefing-closing-briefing'",
        "",
    ]


def _runtime_helpers() -> list[str]:
    return [
        "function Get-ClosingContainer {",
        "  $Raw = gcloud run jobs describe $JobName --region $Region --project $Project --format=json",
        "  if ($LASTEXITCODE -ne 0) { throw 'Closing Job describe failed' }",
        "  $Job = $Raw | ConvertFrom-Json",
        "  return $Job.spec.template.spec.template.spec.containers[0]",
        "}",
        "function Get-PlainEnv {",
        "  param($Container)",
        "  $EnvMap = @{}",
        "  foreach ($Item in $Container.env) {",
        "    $ValueProperty = $Item.PSObject.Properties['value']",
        "    if ($null -ne $ValueProperty) { $EnvMap[$Item.name] = [string]$ValueProperty.Value }",
        "  }",
        "  return $EnvMap",
        "}",
        "",
    ]


def _precheck_script(context: Phase15BAScriptContext) -> str:
    lines = _header("Phase 15BA read-only precheck", context)
    lines.extend(_runtime_helpers())
    lines.extend(
        [
            f"$ExpectedImage = '{context.expected_image}'",
            "$Container = Get-ClosingContainer",
            "$EnvMap = Get-PlainEnv -Container $Container",
            "if ($Container.image -ne $ExpectedImage) { throw 'Unexpected closing image' }",
            "if ($EnvMap['LLM_MODE'] -ne 'sample') { throw 'Closing LLM_MODE must be sample before prepare' }",
            f"if ($EnvMap['LLM_RUN_CALL_BUDGET'] -ne '{context.restore_budget}') {{ throw 'Closing budget must be {context.restore_budget} before prepare' }}",
            "if ($EnvMap['TELEGRAM_MODE'] -ne 'dry_run') { throw 'Closing TELEGRAM_MODE must be dry_run' }",
            "if ($EnvMap['COLLECTOR_MODE'] -ne 'live') { throw 'Closing COLLECTOR_MODE must be live' }",
            "if ($Container.args -notcontains '--due-only') { throw 'Closing args must include --due-only' }",
            "$RawScheduler = gcloud scheduler jobs describe 'scheduler-market-briefing-closing-briefing' --location $Region --project $Project --format=json",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler describe failed' }",
            "$Scheduler = $RawScheduler | ConvertFrom-Json",
            "if ($Scheduler.state -ne 'ENABLED') { throw 'Closing Scheduler must be ENABLED' }",
            "if ($Scheduler.schedule -ne '20 16 * * 1-5') { throw 'Unexpected closing Scheduler cron' }",
            "if ($Scheduler.timeZone -ne 'Asia/Seoul') { throw 'Unexpected closing Scheduler timezone' }",
            "Write-Output 'Phase 15BA precheck PASS'",
            "",
        ]
    )
    return "\n".join(lines)


def _prepare_script(context: Phase15BAScriptContext) -> str:
    lines = _header("Phase 15BA prepare closing live LLM", context)
    lines.extend(_runtime_helpers())
    lines.extend(
        [
            f"$NotBefore = [datetime]'{context.date_kst} 16:05:00'",
            f"$NotAfter = [datetime]'{context.date_kst} 16:18:59'",
            "$Now = Get-Date",
            "if ($Now -lt $NotBefore -or $Now -gt $NotAfter) { throw \"Refusing early or late Phase 15BA prepare: $($Now.ToString('o'))\" }",
            f"gcloud run jobs update $JobName --update-env-vars \"LLM_MODE=live,LLM_RUN_CALL_BUDGET={context.live_budget},TELEGRAM_MODE=dry_run\" --region $Region --project $Project --quiet",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing live LLM prepare failed' }",
            "$Container = Get-ClosingContainer",
            "$EnvMap = Get-PlainEnv -Container $Container",
            "if ($EnvMap['LLM_MODE'] -ne 'live') { throw 'Closing live LLM prepare verification failed' }",
            f"if ($EnvMap['LLM_RUN_CALL_BUDGET'] -ne '{context.live_budget}') {{ throw 'Closing live budget verification failed' }}",
            "if ($EnvMap['TELEGRAM_MODE'] -ne 'dry_run') { throw 'Closing Telegram dry-run guard failed' }",
            "Write-Output 'Phase 15BA closing live LLM prepared'",
            "",
        ]
    )
    return "\n".join(lines)


def _restore_script(context: Phase15BAScriptContext) -> str:
    lines = _header("Phase 15BA restore closing safe defaults", context)
    lines.extend(_runtime_helpers())
    lines.extend(
        [
            f"gcloud run jobs update $JobName --update-env-vars \"LLM_MODE=sample,LLM_RUN_CALL_BUDGET={context.restore_budget},TELEGRAM_MODE=dry_run\" --region $Region --project $Project --quiet",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing safe-default restore failed' }",
            "$Container = Get-ClosingContainer",
            "$EnvMap = Get-PlainEnv -Container $Container",
            "if ($EnvMap['LLM_MODE'] -ne 'sample') { throw 'Closing sample restore verification failed' }",
            f"if ($EnvMap['LLM_RUN_CALL_BUDGET'] -ne '{context.restore_budget}') {{ throw 'Closing budget restore verification failed' }}",
            "if ($EnvMap['TELEGRAM_MODE'] -ne 'dry_run') { throw 'Closing Telegram restore verification failed' }",
            "Write-Output 'Phase 15BA closing safe defaults restored'",
            "",
        ]
    )
    return "\n".join(lines)


def _manifest_fetch_script(context: Phase15BAScriptContext) -> str:
    lines = _header("Phase 15BA read-only manifest fetch", context)
    lines.extend(
        [
            f"$Prefix = 'gs://{context.durable_output_bucket}/scheduled_outputs/{context.date_kst}/closing_briefing'",
            "$Destination = Join-Path $PSScriptRoot 'downloaded_manifests'",
            "New-Item -ItemType Directory -Force -Path $Destination | Out-Null",
            "$Found = gcloud storage ls \"$Prefix/**/scheduled_job_run_manifest.json\"",
            "if ($LASTEXITCODE -ne 0 -or -not $Found) { throw 'No Phase 15BA scheduled manifest found' }",
            "gcloud storage rsync -r $Prefix $Destination --quiet",
            "if ($LASTEXITCODE -ne 0) { throw 'Phase 15BA manifest fetch failed' }",
            "Write-Output 'Phase 15BA manifest fetch completed'",
            "",
        ]
    )
    return "\n".join(lines)
