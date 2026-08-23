from __future__ import annotations

from pathlib import Path


def build_alert_policy_operator_script(*, project_id: str) -> str:
    lines = [
        "param(",
        "  [Parameter(Mandatory=$true)]",
        "  [string]$NotificationChannelResource,",
        "  [switch]$ConfirmAlertPolicies",
        ")",
        "$ErrorActionPreference = 'Stop'",
        f"$ProjectId = '{project_id}'",
        "if (-not $ConfirmAlertPolicies) {",
        "  throw 'Explicit -ConfirmAlertPolicies approval is required.'",
        "}",
        "$ExpectedPrefix = \"projects/$ProjectId/notificationChannels/\"",
        "if (-not $NotificationChannelResource.StartsWith($ExpectedPrefix)) {",
        "  throw 'Notification channel must belong to the configured project.'",
        "}",
        "$ConfigDir = Join-Path $PSScriptRoot 'alert_policies.recommended'",
        "$Configs = Get-ChildItem -LiteralPath $ConfigDir -Filter '*.json'",
        "if ($Configs.Count -ne 5) { throw 'Expected five alert policy configs.' }",
        "foreach ($Config in $Configs) {",
        "  $Policy = Get-Content -LiteralPath $Config.FullName -Raw | ConvertFrom-Json",
        (
            "  $Existing = & gcloud monitoring policies list --project $ProjectId "
            "--filter=\"displayName='$($Policy.displayName)'\" --format='value(name)'"
        ),
        "  if ($LASTEXITCODE -ne 0) { throw 'Cannot precheck alert policy.' }",
        "  if ($Existing) { throw \"Alert policy already exists: $($Policy.displayName)\" }",
        "}",
        "foreach ($Config in $Configs) {",
        "  $Policy = Get-Content -LiteralPath $Config.FullName -Raw | ConvertFrom-Json",
        "  $Policy.notificationChannels = @($NotificationChannelResource)",
        "  $TempPath = [System.IO.Path]::GetTempFileName()",
        "  try {",
        "    $PolicyJson = $Policy | ConvertTo-Json -Depth 20",
        (
            "    [System.IO.File]::WriteAllText("
            "$TempPath, $PolicyJson, [System.Text.UTF8Encoding]::new($false))"
        ),
        (
            "    & gcloud monitoring policies create --project $ProjectId "
            "--policy-from-file=$TempPath"
        ),
        "    if ($LASTEXITCODE -ne 0) { throw \"Alert policy creation failed: $($Policy.displayName)\" }",
        "  } finally {",
        "    Remove-Item -LiteralPath $TempPath -Force -ErrorAction SilentlyContinue",
        "  }",
        "}",
        "Write-Host 'Five alert policies created. No notification channel was created.'",
    ]
    return "\n".join(lines) + "\n"


def build_lifecycle_operator_script(
    *,
    project_id: str,
    bucket_name: str,
) -> str:
    lines = [
        "param([switch]$ConfirmLifecyclePolicy)",
        "$ErrorActionPreference = 'Stop'",
        f"$ProjectId = '{project_id}'",
        f"$Bucket = 'gs://{bucket_name}'",
        "if (-not $ConfirmLifecyclePolicy) {",
        "  throw 'Explicit -ConfirmLifecyclePolicy approval is required.'",
        "}",
        "$LifecyclePath = Join-Path $PSScriptRoot 'gcs_lifecycle.recommended.json'",
        "$CurrentJson = & gcloud storage buckets describe $Bucket --project $ProjectId --format=json",
        "if ($LASTEXITCODE -ne 0) { throw 'Cannot read current bucket lifecycle.' }",
        "$Current = $CurrentJson | ConvertFrom-Json",
        "$Existing = $Current.lifecycle_config",
        "if ($null -eq $Existing) { $Existing = $Current.lifecycleConfig }",
        "if ($null -ne $Existing -and $Existing.rule.Count -gt 0) {",
        "  throw 'Bucket lifecycle already exists; manual review is required.'",
        "}",
        (
            "& gcloud storage buckets update $Bucket --project $ProjectId "
            "--lifecycle-file=$LifecyclePath"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Bucket lifecycle update failed.' }",
        "Write-Host 'Recommended lifecycle applied. Retention lock was not changed.'",
    ]
    return "\n".join(lines) + "\n"


def build_runtime_snapshot_script(
    *,
    project_id: str,
    bucket_name: str,
    output_path: Path,
) -> str:
    normalized_output = str(output_path.resolve()).replace("'", "''")
    lines = [
        "$ErrorActionPreference = 'Stop'",
        f"$ProjectId = '{project_id}'",
        f"$BucketName = '{bucket_name}'",
        f"$OutputPath = '{normalized_output}'",
        "$MetricsJson = & gcloud logging metrics list --project $ProjectId --format=json",
        "if ($LASTEXITCODE -ne 0) { throw 'Cannot list log metrics.' }",
        "$PoliciesJson = & gcloud monitoring policies list --project $ProjectId --format=json",
        "if ($LASTEXITCODE -ne 0) { throw 'Cannot list alert policies.' }",
        (
            "$BucketJson = & gcloud storage buckets describe "
            "\"gs://$BucketName\" --project $ProjectId --format=json"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Cannot describe artifact bucket.' }",
        "$Metrics = $MetricsJson | ConvertFrom-Json",
        "$Policies = $PoliciesJson | ConvertFrom-Json",
        "$Bucket = $BucketJson | ConvertFrom-Json",
        "$Lifecycle = $Bucket.lifecycle_config",
        "if ($null -eq $Lifecycle) { $Lifecycle = $Bucket.lifecycleConfig }",
        "$Snapshot = [ordered]@{",
        "  schema_version = 'phase17_runtime_snapshot.v1'",
        "  project_id = $ProjectId",
        "  bucket_name = $BucketName",
        "  observed_at_utc = [DateTime]::UtcNow.ToString('o')",
        "  log_metric_names = @($Metrics | ForEach-Object { $_.name })",
        "  alert_policies = @($Policies | ForEach-Object {",
        "    [ordered]@{",
        "      display_name = $_.displayName",
        "      enabled = [bool]$_.enabled",
        "      notification_channel_count = @($_.notificationChannels).Count",
        "    }",
        "  })",
        "  lifecycle = $Lifecycle",
        "  gcp_mutation_performed = $false",
        "  telegram_api_call_performed = $false",
        "}",
        "$Parent = Split-Path -Parent $OutputPath",
        "New-Item -ItemType Directory -Path $Parent -Force | Out-Null",
        "$SnapshotJson = $Snapshot | ConvertTo-Json -Depth 20",
        (
            "[System.IO.File]::WriteAllText("
            "$OutputPath, $SnapshotJson, [System.Text.UTF8Encoding]::new($false))"
        ),
        "Write-Host \"runtime_snapshot: $OutputPath\"",
    ]
    return "\n".join(lines) + "\n"


def build_closeout_read_only_script(
    *,
    project_id: str,
    bucket_name: str,
    date_kst: str,
) -> str:
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "$SnapshotScript = Join-Path $PSScriptRoot 'gcloud_17_runtime_snapshot.dry_run.ps1'",
        "$SnapshotPath = Join-Path $PSScriptRoot 'phase17_runtime_snapshot.json'",
        "$OutputRoot = Split-Path -Parent $PSScriptRoot",
        "& powershell -NoProfile -ExecutionPolicy Bypass -File $SnapshotScript",
        "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }",
        "& python -m market_briefing phase17-observability-closeout `",
        "  --snapshot $SnapshotPath `",
        f"  --project-id '{project_id}' `",
        f"  --bucket-name '{bucket_name}' `",
        f"  --date-kst '{date_kst}' `",
        "  --output-dir $OutputRoot",
        "exit $LASTEXITCODE",
    ]
    return "\n".join(lines) + "\n"
