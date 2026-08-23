from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal, assert_never

from .llm_budget import REGULAR_BRIEFING_REPAIR_CALL_BUDGET


Phase15AZRuntimeProfile = Literal["legacy_mixed", "all_sample"]
PHASE15AZ_SAFE_MAX_RETRIES: Final = 0
PHASE15AZ_SMOKE_MAX_RETRIES: Final = 1


@dataclass(frozen=True, slots=True)
class Phase15AZJob:
    briefing_type: str
    job_name: str
    llm_mode: str


@dataclass(frozen=True, slots=True)
class Phase15AZScriptContext:
    date_kst: str
    project_id: str
    region: str
    current_image: str
    target_image: str
    runtime_profile: Phase15AZRuntimeProfile = "legacy_mixed"
    closing_smoke_budget: int = REGULAR_BRIEFING_REPAIR_CALL_BUDGET


@dataclass(frozen=True, slots=True)
class Phase15AZScripts:
    precheck: str
    build: str
    update_image: str
    verify: str
    closing_provider_smoke: str
    restore_closing: str


PHASE15AZ_JOBS = (
    Phase15AZJob("morning_briefing", "market-briefing-morning-briefing", "live"),
    Phase15AZJob(
        "morning_intraday_briefing",
        "market-briefing-morning-intraday-briefing",
        "live",
    ),
    Phase15AZJob("afternoon_briefing", "market-briefing-afternoon-briefing", "live"),
    Phase15AZJob(
        "afternoon_intraday_briefing",
        "market-briefing-afternoon-intraday-briefing",
        "live",
    ),
    Phase15AZJob("closing_briefing", "market-briefing-closing-briefing", "sample"),
    Phase15AZJob(
        "weekend_news_briefing",
        "market-briefing-weekend-news-briefing",
        "live",
    ),
    Phase15AZJob(
        "weekly_strategy_report",
        "market-briefing-weekly-strategy-report",
        "live",
    ),
    Phase15AZJob(
        "monthly_strategy_report",
        "market-briefing-monthly-strategy-report",
        "live",
    ),
    Phase15AZJob("after_hours_briefing", "market-briefing-after-hours-briefing", "live"),
)


def phase15az_jobs_for_profile(
    profile: Phase15AZRuntimeProfile,
) -> tuple[Phase15AZJob, ...]:
    match profile:
        case "legacy_mixed":
            return PHASE15AZ_JOBS
        case "all_sample":
            return tuple(
                Phase15AZJob(job.briefing_type, job.job_name, "sample")
                for job in PHASE15AZ_JOBS
            )
        case unreachable:
            assert_never(unreachable)


def build_phase15az_scripts(context: Phase15AZScriptContext) -> Phase15AZScripts:
    return Phase15AZScripts(
        precheck=_runtime_guard_script(context, expected_image=context.current_image),
        build=_build_script(context),
        update_image=_image_update_script(context),
        verify=_runtime_guard_script(context, expected_image=context.target_image),
        closing_provider_smoke=_closing_provider_smoke_script(context),
        restore_closing=_closing_restore_script(context),
    )


def _header(title: str, context: Phase15AZScriptContext) -> list[str]:
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"# {title}",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        "",
    ]


def _runtime_guard_script(context: Phase15AZScriptContext, *, expected_image: str) -> str:
    lines = _header("Phase 15AZ read-only runtime guard", context)
    lines.extend(
        [
            f"$ExpectedImage = '{expected_image}'",
            "$Jobs = @(",
        ]
    )
    for job in phase15az_jobs_for_profile(context.runtime_profile):
        lines.append(
            "  @{ "
            f"Name = '{job.job_name}'; BriefingType = '{job.briefing_type}'; "
            f"ExpectedLlmMode = '{job.llm_mode}' "
            "}"
        )
    lines.extend(
        [
            ")",
            "foreach ($Expected in $Jobs) {",
            "  $Raw = gcloud run jobs describe $Expected.Name --region $Region --project $Project --format=json",
            "  if ($LASTEXITCODE -ne 0) { throw \"Job describe failed: $($Expected.Name)\" }",
            "  $Job = $Raw | ConvertFrom-Json",
            "  $Container = $Job.spec.template.spec.template.spec.containers[0]",
            "  if ($Container.image -ne $ExpectedImage) { throw \"Unexpected image: $($Expected.Name)\" }",
            "  $Env = @{}",
            "  foreach ($Item in $Container.env) { $ValueProperty = $Item.PSObject.Properties['value']; if ($null -ne $ValueProperty) { $Env[$Item.name] = [string]$ValueProperty.Value } }",
            "  if ($Env['TELEGRAM_MODE'] -ne 'dry_run') { throw \"TELEGRAM_MODE guard failed: $($Expected.Name)\" }",
            "  if ($Env['LLM_RUN_CALL_BUDGET'] -ne '2') { throw \"LLM_RUN_CALL_BUDGET guard failed: $($Expected.Name)\" }",
            f"  if ($Env['LLM_MAX_RETRIES'] -ne '{PHASE15AZ_SAFE_MAX_RETRIES}') {{ throw \"LLM_MAX_RETRIES guard failed: $($Expected.Name)\" }}",
            "  if ($Env['COLLECTOR_MODE'] -ne 'live') { throw \"COLLECTOR_MODE guard failed: $($Expected.Name)\" }",
            "  if ($Env['LLM_MODE'] -ne $Expected.ExpectedLlmMode) { throw \"LLM_MODE guard failed: $($Expected.Name)\" }",
            "  if ($Container.args -notcontains '--due-only') { throw \"--due-only guard failed: $($Expected.Name)\" }",
            "  Write-Output \"PASS $($Expected.BriefingType): image/runtime guards\"",
            "}",
            "Write-Output 'Phase 15AZ runtime guard PASS: 9/9'",
            "",
        ]
    )
    return "\n".join(lines)


def _build_script(context: Phase15AZScriptContext) -> str:
    lines = _header("Phase 15AZ operator-approved image build", context)
    lines.extend(
        [
            f"$TargetImage = '{context.target_image}'",
            "gcloud builds submit --tag $TargetImage --project $Project .",
            "if ($LASTEXITCODE -ne 0) { throw 'Phase 15AZ image build failed' }",
            "Write-Output \"Built image: $TargetImage\"",
            "",
        ]
    )
    return "\n".join(lines)


def _image_update_script(context: Phase15AZScriptContext) -> str:
    lines = _header("Phase 15AZ operator-approved image-only update", context)
    lines.append(f"$TargetImage = '{context.target_image}'")
    for job in PHASE15AZ_JOBS:
        lines.extend(
            [
                f'gcloud run jobs update "{job.job_name}" --image "$TargetImage" --region "$Region" --project "$Project" --quiet',
                f"if ($LASTEXITCODE -ne 0) {{ throw 'Image update failed: {job.job_name}' }}",
            ]
        )
    lines.extend(["Write-Output 'Phase 15AZ image-only update completed: 9/9'", ""])
    return "\n".join(lines)


def _closing_provider_smoke_script(context: Phase15AZScriptContext) -> str:
    lines = _header("Phase 15AZ operator-approved closing provider smoke", context)
    lines.extend(
        [
            "$JobName = 'market-briefing-closing-briefing'",
            f"$TargetDate = '{context.date_kst}'",
            "$NowKst = [System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTimeOffset]::UtcNow, 'Korea Standard Time')",
            "if ($NowKst.ToString('yyyy-MM-dd') -ne $TargetDate -or $NowKst.TimeOfDay -lt [TimeSpan]::Parse('16:10')) { throw 'Closing smoke is allowed only on the target date after 16:10 KST' }",
            "try {",
            f"  gcloud run jobs update $JobName --update-env-vars \"LLM_MODE=live,LLM_RUN_CALL_BUDGET={context.closing_smoke_budget},LLM_MAX_RETRIES={PHASE15AZ_SMOKE_MAX_RETRIES},TELEGRAM_MODE=dry_run\" --region $Region --project $Project --quiet",
            "  if ($LASTEXITCODE -ne 0) { throw 'Closing smoke mode update failed' }",
            "  gcloud run jobs execute $JobName --region $Region --project $Project --wait",
            "  if ($LASTEXITCODE -ne 0) { throw 'Closing provider smoke execution failed' }",
            "} finally {",
            f"  gcloud run jobs update $JobName --update-env-vars \"LLM_MODE=sample,LLM_RUN_CALL_BUDGET=2,LLM_MAX_RETRIES={PHASE15AZ_SAFE_MAX_RETRIES},TELEGRAM_MODE=dry_run\" --region $Region --project $Project --quiet",
            "  if ($LASTEXITCODE -ne 0) { throw 'Closing smoke restore failed' }",
            "}",
            "Write-Output 'Closing provider smoke completed and safe defaults restored'",
            "",
        ]
    )
    return "\n".join(lines)


def _closing_restore_script(context: Phase15AZScriptContext) -> str:
    lines = _header("Phase 15AZ closing safe-default restore", context)
    lines.extend(
        [
            "$JobName = 'market-briefing-closing-briefing'",
            f"gcloud run jobs update $JobName --update-env-vars \"LLM_MODE=sample,LLM_RUN_CALL_BUDGET=2,LLM_MAX_RETRIES={PHASE15AZ_SAFE_MAX_RETRIES},TELEGRAM_MODE=dry_run\" --region $Region --project $Project --quiet",
            "if ($LASTEXITCODE -ne 0) { throw 'Closing safe-default restore failed' }",
            "Write-Output 'Closing safe defaults restored'",
            "",
        ]
    )
    return "\n".join(lines)
