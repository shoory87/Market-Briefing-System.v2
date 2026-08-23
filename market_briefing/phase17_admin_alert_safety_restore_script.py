from __future__ import annotations

from typing import Protocol

from .phase17_admin_alert_binding_restore_lines import (
    bucket_restore_lines,
    push_account_restore_lines,
    run_restore_lines,
    secret_restore_lines,
    topic_restore_lines,
)


class AdminAlertSafetyContext(Protocol):
    project_id: str
    region: str
    bucket_name: str
    service_name: str
    topic_name: str


def wrap_deploy_with_safety_restore(script: str) -> str:
    lines = script.rstrip().splitlines()
    parameter_line, body = lines[0], lines[1:]
    wrapped = [
        parameter_line,
        "$MutationStarted = $false",
        "try {",
        *[f"  {line}" for line in body],
        "} catch {",
        "  $OriginalError = $_",
        "  if ($MutationStarted) {",
        (
            "    $RestorePath = Join-Path $PSScriptRoot "
            "'gcloud_17a_safety_restore.operator_run.ps1'"
        ),
        "    $RestoreSucceeded = $true",
        "    try {",
        "      & $RestorePath -ConfirmIamSafetyRestore",
        "    } catch {",
        "      $RestoreSucceeded = $false",
        "    }",
        "    if (-not $RestoreSucceeded) {",
        (
            "      throw 'Phase 17A deployment failed and safety restore "
            "was incomplete.'"
        ),
        "    }",
        "  }",
        "  throw $OriginalError",
        "}",
    ]
    return "\n".join(wrapped) + "\n"


def build_admin_alert_safety_restore(
    context: AdminAlertSafetyContext,
) -> str:
    lines = [
        "param([switch]$ConfirmIamSafetyRestore)",
        "$ErrorActionPreference = 'Stop'",
        *_probe_helpers(),
        f"$ProjectId = '{context.project_id}'",
        f"$Region = '{context.region}'",
        f"$BucketName = '{context.bucket_name}'",
        f"$Service = '{context.service_name}'",
        f"$Topic = '{context.topic_name}'",
        "$RelayAccount = \"market-briefing-alert-relay@$ProjectId.iam.gserviceaccount.com\"",
        "$PushAccount = \"market-briefing-alert-push@$ProjectId.iam.gserviceaccount.com\"",
        (
            "if (-not $ConfirmIamSafetyRestore) "
            "{ throw 'Explicit IAM safety restore approval is required.' }"
        ),
        "$Failures = [System.Collections.Generic.List[string]]::new()",
        *_project_agent_lines(),
        *_policy_disable_lines(),
        *secret_restore_lines(),
        *bucket_restore_lines(),
        *run_restore_lines(),
        *push_account_restore_lines(),
        *topic_restore_lines(),
        "if ($Failures.Count -gt 0) {",
        (
            "  throw \"Phase 17A safety restore incomplete: "
            "$($Failures.Count) action(s)\""
        ),
        "}",
        (
            "Write-Output 'Phase 17A safety restore completed; "
            "no resource was deleted and no Telegram message was sent.'"
        ),
    ]
    return "\n".join(lines) + "\n"


def _probe_helpers() -> list[str]:
    return [
        "function Invoke-SilentGcloud {",
        "  param([scriptblock]$Command)",
        "  $PreviousPreference = $ErrorActionPreference",
        "  $ErrorActionPreference = 'SilentlyContinue'",
        "  try {",
        "    $CommandOutput = @(& $Command 2>$null)",
        "    $CommandExitCode = $LASTEXITCODE",
        "  } finally {",
        "    $ErrorActionPreference = $PreviousPreference",
        "  }",
        (
            "  [pscustomobject]@{ Output = $CommandOutput; "
            "ExitCode = $CommandExitCode }"
        ),
        "}",
        "function Test-IamBinding {",
        "  param($Policy,[string]$Role,[string]$Member,[string]$Title = '')",
        "  foreach ($Binding in @($Policy.bindings)) {",
        (
            "    if ($Binding.role -ne $Role -or "
            "$Member -notin @($Binding.members)) { continue }"
        ),
        "    if (-not $Title) { return $true }",
        (
            "    $Condition = $Binding.PSObject.Properties['condition']; "
            "if ($null -ne $Condition -and "
            "$Condition.Value.title -eq $Title) { return $true }"
        ),
        "  }",
        "  return $false",
        "}",
        "function Convert-Policy {",
        "  param($Probe,[string]$FailureCode)",
        "  if ($Probe.ExitCode -ne 0) {",
        "    $script:Failures.Add($FailureCode)",
        "    return $null",
        "  }",
        "  return (($Probe.Output -join \"`n\") | ConvertFrom-Json)",
        "}",
    ]


def _project_agent_lines() -> list[str]:
    return [
        (
            "$ProjectProbe = Invoke-SilentGcloud { gcloud projects describe "
            "$ProjectId --format='value(projectNumber)' }"
        ),
        "$ProjectNumber = @($ProjectProbe.Output)[0]",
        "if ($ProjectProbe.ExitCode -ne 0 -or -not $ProjectNumber) {",
        "  $Failures.Add('project_number_lookup_failed')",
        "}",
        (
            "$MonitoringAgent = "
            "\"service-$ProjectNumber@gcp-sa-monitoring-notification."
            "iam.gserviceaccount.com\""
        ),
        (
            "$PubSubAgent = "
            "\"service-$ProjectNumber@gcp-sa-pubsub.iam.gserviceaccount.com\""
        ),
    ]


def _policy_disable_lines() -> list[str]:
    return [
        (
            "$PoliciesProbe = Invoke-SilentGcloud { gcloud monitoring policies "
            "list --project $ProjectId --filter=\"userLabels.phase='phase17'\" "
            "--format=json }"
        ),
        "$Policies = Convert-Policy $PoliciesProbe 'policy_lookup_failed'",
        "foreach ($Policy in @($Policies)) {",
        "  if ($Policy.enabled -ne $true) { continue }",
        (
            "  $DisableProbe = Invoke-SilentGcloud { gcloud monitoring "
            "policies update $Policy.name --project $ProjectId "
            "--no-enabled --quiet }"
        ),
        (
            "  if ($DisableProbe.ExitCode -ne 0) "
            "{ $Failures.Add('policy_disable_failed') }"
        ),
        "}",
    ]
