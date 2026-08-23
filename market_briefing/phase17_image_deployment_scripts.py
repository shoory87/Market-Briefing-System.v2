from __future__ import annotations

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class Phase17DeploymentJob:
    briefing_type: str
    job_name: str


@dataclass(frozen=True, slots=True)
class Phase17DeploymentScriptContext:
    project_id: str
    region: str
    current_image: str
    target_image: str


@dataclass(frozen=True, slots=True)
class Phase17DeploymentScripts:
    precheck: str
    build: str
    update_images: str
    verify: str
    rollback_images: str


PHASE17_DEPLOYMENT_JOBS: Final = (
    Phase17DeploymentJob("morning_briefing", "market-briefing-morning-briefing"),
    Phase17DeploymentJob(
        "morning_intraday_briefing",
        "market-briefing-morning-intraday-briefing",
    ),
    Phase17DeploymentJob("afternoon_briefing", "market-briefing-afternoon-briefing"),
    Phase17DeploymentJob(
        "afternoon_intraday_briefing",
        "market-briefing-afternoon-intraday-briefing",
    ),
    Phase17DeploymentJob("closing_briefing", "market-briefing-closing-briefing"),
    Phase17DeploymentJob(
        "weekend_news_briefing",
        "market-briefing-weekend-news-briefing",
    ),
    Phase17DeploymentJob(
        "weekly_strategy_report",
        "market-briefing-weekly-strategy-report",
    ),
    Phase17DeploymentJob(
        "monthly_strategy_report",
        "market-briefing-monthly-strategy-report",
    ),
    Phase17DeploymentJob(
        "after_hours_briefing",
        "market-briefing-after-hours-briefing",
    ),
)


def build_phase17_deployment_scripts(
    context: Phase17DeploymentScriptContext,
) -> Phase17DeploymentScripts:
    from .phase17_image_deployment_actions import (
        build_image_script,
        build_image_update_script,
        build_rollback_script,
    )

    return Phase17DeploymentScripts(
        precheck=_runtime_guard_script(context, expected_image=context.current_image),
        build=build_image_script(context),
        update_images=build_image_update_script(context),
        verify=_runtime_guard_script(context, expected_image=context.target_image),
        rollback_images=build_rollback_script(context),
    )


def deployment_header(
    title: str,
    context: Phase17DeploymentScriptContext,
) -> list[str]:
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"# {title}",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        "$ClosingJob = 'market-briefing-closing-briefing'",
        "$ClosingScheduler = 'scheduler-market-briefing-closing-briefing'",
        (
            "$SchedulerServiceAccount = "
            "\"market-briefing-scheduler@$Project.iam.gserviceaccount.com\""
        ),
        "",
    ]


def _job_table_lines() -> list[str]:
    lines = ["$Jobs = @("]
    for job in PHASE17_DEPLOYMENT_JOBS:
        lines.append(
            "  @{ "
            f"Name = '{job.job_name}'; BriefingType = '{job.briefing_type}' "
            "}"
        )
    lines.append(")")
    return lines


def _closeout_guard_lines() -> list[str]:
    return [
        (
            "$SchedulerState = gcloud scheduler jobs describe $ClosingScheduler "
            "--location $Region --project $Project --format='value(state)'"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Closing Scheduler describe failed' }",
        (
            "if ($SchedulerState.Trim() -ne 'ENABLED') { "
            "throw 'Phase 15BB closeout incomplete: closing Scheduler is not ENABLED' }"
        ),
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
        (
            "if ($TemporaryBindingPresent) { "
            "throw 'Phase 15BB closeout incomplete: temporary roles/run.developer remains' }"
        ),
    ]


def runtime_guard_lines(expected_images: tuple[str, ...]) -> list[str]:
    lines = ["$AllowedImages = @("]
    lines.extend(f"  '{image}'" for image in expected_images)
    lines.extend([")", *_job_table_lines()])
    lines.extend(_closeout_guard_lines())
    lines.extend(
        [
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
            (
                "  if ($AllowedImages -notcontains $Container.image) { "
                "throw \"Unexpected image: $($Expected.Name)\" }"
            ),
            "  $Env = @{}",
            "  foreach ($Item in $Container.env) {",
            "    $ValueProperty = $Item.PSObject.Properties['value']",
            (
                "    if ($null -ne $ValueProperty) { "
                "$Env[$Item.name] = [string]$ValueProperty.Value }"
            ),
            "  }",
            (
                "  if ($Env['LLM_MODE'] -ne 'sample') { "
                "throw \"LLM_MODE guard failed: $($Expected.Name)\" }"
            ),
            (
                "  if ($Env['LLM_RUN_CALL_BUDGET'] -ne '2') { "
                "throw \"LLM_RUN_CALL_BUDGET guard failed: $($Expected.Name)\" }"
            ),
            (
                "  if ($Env['TELEGRAM_MODE'] -ne 'dry_run') { "
                "throw \"TELEGRAM_MODE guard failed: $($Expected.Name)\" }"
            ),
            (
                "  if ($Env['COLLECTOR_MODE'] -ne 'live') { "
                "throw \"COLLECTOR_MODE guard failed: $($Expected.Name)\" }"
            ),
            (
                "  if ($Container.args -notcontains '--due-only') { "
                "throw \"--due-only guard failed: $($Expected.Name)\" }"
            ),
            "  Write-Output \"PASS $($Expected.BriefingType): safe runtime guard\"",
            "}",
        ]
    )
    return lines


def _runtime_guard_script(
    context: Phase17DeploymentScriptContext,
    *,
    expected_image: str,
) -> str:
    lines = deployment_header("Phase 17 read-only image deployment guard", context)
    lines.extend(runtime_guard_lines((expected_image,)))
    lines.extend(["Write-Output 'Phase 17 runtime guard PASS: 9/9'", ""])
    return "\n".join(lines)
