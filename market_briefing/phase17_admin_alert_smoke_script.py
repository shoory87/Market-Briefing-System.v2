from __future__ import annotations

from .phase17_admin_alert_scripts import AdminAlertScriptContext


def build_private_admin_alert_smoke(
    context: AdminAlertScriptContext,
    date_kst: str,
) -> str:
    lines = [
        "param([switch]$ConfirmPrivateAdminAlertSmoke)",
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"$ProjectId = '{context.project_id}'",
        f"$Region = '{context.region}'",
        f"$Service = '{context.service_name}'",
        f"$Topic = '{context.topic_name}'",
        f"$DateKst = '{date_kst}'",
        (
            "$VerificationPath = Join-Path $PSScriptRoot "
            "'phase17_admin_alert_verification.json'"
        ),
        (
            "$OutputPath = Join-Path $PSScriptRoot "
            "'phase17_admin_alert_smoke_report.json'"
        ),
        "if (-not $ConfirmPrivateAdminAlertSmoke) {",
        "  throw 'Explicit private administrator alert smoke approval is required.'",
        "}",
        "if (-not (Test-Path -LiteralPath $VerificationPath)) {",
        "  throw 'Strict Phase 17A verification evidence is missing.'",
        "}",
        "$Verification = Get-Content -LiteralPath $VerificationPath -Raw | ConvertFrom-Json",
        "if ($Verification.status -ne 'PASS') {",
        "  throw 'Strict Phase 17A verification must pass before smoke.'",
        "}",
        "$IncidentId = \"phase17a-smoke-$DateKst-$([guid]::NewGuid().ToString('N'))\"",
        "$IncidentState = 'open'",
        "$DigestInput = \"admin-alert:${IncidentId}:$IncidentState\"",
        "$Sha = [System.Security.Cryptography.SHA256]::Create()",
        "try {",
        "  $DigestBytes = $Sha.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($DigestInput))",
        "} finally {",
        "  $Sha.Dispose()",
        "}",
        "$Digest = -join ($DigestBytes | ForEach-Object { $_.ToString('x2') })",
        "$StartedAt = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()",
        "$Notification = [ordered]@{",
        "  version = '1.2'",
        "  incident = [ordered]@{",
        "    incident_id = $IncidentId",
        "    state = $IncidentState",
        "    summary = 'Phase17A-private-admin-alert-path-verification'",
        "    policy_name = 'MarketSignalNote-Private-Admin-Alert-Smoke'",
        "    started_at = $StartedAt",
        "    resource = [ordered]@{",
        "      type = 'cloud_run_revision'",
        "      labels = [ordered]@{",
        "        service_name = $Service",
        "        location = $Region",
        "        project_id = $ProjectId",
        "      }",
        "    }",
        "  }",
        "}",
        "$Message = $Notification | ConvertTo-Json -Depth 10 -Compress",
        "if ($Message.Contains(' ')) {",
        "  throw 'Smoke payload must not contain spaces on Windows PowerShell.'",
        "}",
        "$EscapedMessage = $Message.Replace('\"', '\\\"')",
        "$ObservedAfter = [DateTimeOffset]::UtcNow.ToString('o')",
        (
            "& gcloud pubsub topics publish $Topic --project $ProjectId "
            "\"--message=$EscapedMessage\" --format='value(messageIds)' | Out-Null"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'First smoke publish failed.' }",
        (
            "& gcloud pubsub topics publish $Topic --project $ProjectId "
            "\"--message=$EscapedMessage\" --format='value(messageIds)' | Out-Null"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Duplicate smoke publish failed.' }",
        "$Deadline = [DateTimeOffset]::UtcNow.AddMinutes(3)",
        "$Events = @()",
        "do {",
        "  $Filter = 'resource.type=\"cloud_run_revision\" AND ' +",
        "    'resource.labels.service_name=\"' + $Service + '\" AND ' +",
        "    'jsonPayload.event_type=\"admin_alert_delivery\" AND ' +",
        "    'jsonPayload.notification_key_digest=\"' + $Digest + '\"'",
        (
            "  $LogJson = & gcloud logging read $Filter --project $ProjectId "
            "--freshness=10m --format=json"
        ),
        "  if ($LASTEXITCODE -ne 0) { throw 'Smoke log lookup failed.' }",
        "  if ($LogJson) {",
        "    $ParsedEvents = ($LogJson -join \"`n\") | ConvertFrom-Json",
        "    $Events = @($ParsedEvents | Where-Object {",
        "      $null -ne $_ -and",
        "      $null -ne $_.PSObject.Properties['jsonPayload']",
        "    })",
        "  } else {",
        "    $Events = @()",
        "  }",
        "  $SentCount = @($Events | Where-Object {",
        "    $_.jsonPayload.status -eq 'sent' -and",
        "    $_.jsonPayload.api_call_performed -eq $true",
        "  }).Count",
        "  $DuplicateCount = @($Events | Where-Object {",
        "    $_.jsonPayload.status -eq 'duplicate' -and",
        "    $_.jsonPayload.api_call_performed -eq $false",
        "  }).Count",
        "  $ApiCallCount = @($Events | Where-Object {",
        "    $_.jsonPayload.api_call_performed -eq $true",
        "  }).Count",
        "  if ($SentCount -eq 1 -and $DuplicateCount -ge 1 -and $ApiCallCount -eq 1) { break }",
        "  Start-Sleep -Seconds 5",
        "} while ([DateTimeOffset]::UtcNow -lt $Deadline)",
        "$Passed = $SentCount -eq 1 -and $DuplicateCount -ge 1 -and $ApiCallCount -eq 1",
        "$Report = [ordered]@{",
        "  schema_version = 'phase17_admin_alert_smoke_report.v1'",
        "  status = if ($Passed) { 'PASS' } else { 'FAIL' }",
        "  date_kst = $DateKst",
        "  notification_key_digest = $Digest",
        "  private_admin_alert_sent = ($SentCount -eq 1)",
        "  sent_event_count = $SentCount",
        "  duplicate_alert_blocked = ($DuplicateCount -ge 1)",
        "  duplicate_event_count = $DuplicateCount",
        "  telegram_api_call_count = $ApiCallCount",
        "  raw_payload_persisted = $false",
        "  secret_value_access_performed = $false",
        "}",
        "$Json = $Report | ConvertTo-Json -Depth 6",
        (
            "[System.IO.File]::WriteAllText($OutputPath, $Json, "
            "[System.Text.UTF8Encoding]::new($false))"
        ),
        "Write-Host \"smoke_report: $OutputPath\"",
        "Write-Host \"status: $($Report.status)\"",
        "if (-not $Passed) { exit 2 }",
        "",
    ]
    return "\n".join(lines)
