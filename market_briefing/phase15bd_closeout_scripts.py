from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .phase15bb_closeout_scripts import PHASE15BB_CLOSEOUT_JOBS


@dataclass(frozen=True, slots=True)
class Phase15BDRuntimeSnapshotRequest:
    date_kst: str
    project_id: str
    region: str
    snapshot_path: Path


def build_phase15bd_runtime_snapshot_script(
    request: Phase15BDRuntimeSnapshotRequest,
) -> str:
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        "# Phase 15BD read-only final runtime snapshot",
        f"$DateKst = '{_ps_literal(request.date_kst)}'",
        f"$Project = '{_ps_literal(request.project_id)}'",
        f"$Region = '{_ps_literal(request.region)}'",
        f"$SnapshotPath = '{_ps_literal(str(request.snapshot_path.resolve()))}'",
        (
            "$SchedulerServiceAccount = "
            "\"market-briefing-scheduler@$Project.iam.gserviceaccount.com\""
        ),
        "$ExpectedResources = @(",
    ]
    for briefing_type, job_name in PHASE15BB_CLOSEOUT_JOBS:
        lines.append(
            "  @{ "
            f"BriefingType = '{briefing_type}'; "
            f"Job = '{job_name}'; Scheduler = 'scheduler-{job_name}' "
            "}"
        )
    lines.extend(
        [
            ")",
            "$JobStates = @()",
            "$SchedulerStates = @()",
            "$TemporaryBindingCount = 0",
            "$TemporaryMember = \"serviceAccount:$SchedulerServiceAccount\"",
            "foreach ($Expected in $ExpectedResources) {",
            (
                "  $SchedulerState = gcloud scheduler jobs describe "
                "$Expected.Scheduler --location $Region --project $Project "
                "--format='value(state)'"
            ),
            (
                "  if ($LASTEXITCODE -ne 0) { "
                "throw \"Scheduler describe failed: $($Expected.Scheduler)\" }"
            ),
            "  $SchedulerStates += [ordered]@{",
            "    briefing_type = $Expected.BriefingType",
            "    state = $SchedulerState.Trim()",
            "  }",
            (
                "  $Raw = gcloud run jobs describe $Expected.Job --region $Region "
                "--project $Project --format=json"
            ),
            (
                "  if ($LASTEXITCODE -ne 0) { "
                "throw \"Job describe failed: $($Expected.Job)\" }"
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
            (
                "  $Policy = gcloud run jobs get-iam-policy $Expected.Job "
                "--region $Region --project $Project --format=json | ConvertFrom-Json"
            ),
            (
                "  if ($LASTEXITCODE -ne 0) { "
                "throw \"Job IAM lookup failed: $($Expected.Job)\" }"
            ),
            "  foreach ($Binding in $Policy.bindings) {",
            (
                "    if ($Binding.role -eq 'roles/run.developer' -and "
                "$Binding.members -contains $TemporaryMember) { "
                "$TemporaryBindingCount += 1 }"
            ),
            "  }",
            "}",
            "$Snapshot = [ordered]@{",
            "  schema_version = 'phase15bd_runtime_state_snapshot.v1'",
            "  date_kst = $DateKst",
            "  project_id = $Project",
            "  region = $Region",
            (
                "  temporary_run_developer_binding_count = "
                "[int]$TemporaryBindingCount"
            ),
            "  gcp_mutation_performed = $false",
            "  telegram_api_execution = $false",
            "  jobs = $JobStates",
            "  schedulers = $SchedulerStates",
            "}",
            "$Parent = Split-Path -Parent $SnapshotPath",
            "New-Item -ItemType Directory -Path $Parent -Force | Out-Null",
            "$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)",
            "$SnapshotJson = $Snapshot | ConvertTo-Json -Depth 8",
            (
                "[System.IO.File]::WriteAllText("
                "$SnapshotPath, $SnapshotJson, $Utf8NoBom)"
            ),
            "Write-Output \"Phase 15BD runtime snapshot written: $SnapshotPath\"",
            "",
        ]
    )
    return "\n".join(lines)


def _ps_literal(value: str) -> str:
    return value.replace("'", "''")
