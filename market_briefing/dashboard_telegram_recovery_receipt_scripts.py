from __future__ import annotations

import hashlib
import json

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_policy import build_recovery_storage_policy


def recovery_plan_fingerprint(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    """Hash the exact generated resource and permission identity."""
    payload = {
        "project_id": context.project_id,
        "region": context.region,
        "service_name": context.service_name,
        "runtime_member": f"serviceAccount:{context.runtime_service_account_email}",
        "artifact_bucket": context.artifact_bucket,
        "storage_policy": build_recovery_storage_policy(context),
        "secret_references": context.secret_references,
        "environment_keys": recovery_environment_names(context),
    }
    canonical = json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    return hashlib.sha256(canonical).hexdigest()


def recovery_environment_names(
    context: TelegramRecoveryDeploymentContext,
) -> tuple[str, ...]:
    names = (
        "TELEGRAM_PARTIAL_RECOVERY_ENABLED",
        "TELEGRAM_PARTIAL_RECOVERY_GCS_BUCKET",
        "TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX",
        "TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE",
        "TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE",
        "TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE",
        "TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SECONDS",
    )
    if context.thread_id_secret is None:
        return names
    return (*names, "TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE")


def strict_receipt_support_lines() -> list[str]:
    """Return strict JSON parsing and atomic receipt persistence functions."""
    return [
        "function Read-StrictReceipt {",
        "  param([string]$Path,[hashtable]$ExpectedStrings,[hashtable]$AllowedArrays,[string[]]$BooleanFields)",
        "  $Text = [System.IO.File]::ReadAllText($Path,[System.Text.Encoding]::UTF8)",
        "  $Document = [System.Text.Json.JsonDocument]::Parse($Text)",
        "  try {",
        "    $Root = $Document.RootElement",
        "    if ($Root.ValueKind -ne [System.Text.Json.JsonValueKind]::Object) { throw 'Receipt root must be an object' }",
        "    $ExpectedNames = @($ExpectedStrings.Keys) + @($AllowedArrays.Keys) + @($BooleanFields)",
        "    $Seen = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::Ordinal)",
        "    foreach ($Property in $Root.EnumerateObject()) {",
        "      if (-not $Seen.Add($Property.Name)) { throw 'Duplicate receipt field' }",
        "    }",
        "    if ($Seen.Count -ne $ExpectedNames.Count) { throw 'Unknown or missing receipt field' }",
        "    foreach ($Name in $ExpectedNames) {",
        "      if (-not $Seen.Contains($Name)) { throw 'Unknown or missing receipt field' }",
        "    }",
        "    foreach ($Name in $ExpectedStrings.Keys) {",
        "      $Element = $Root.GetProperty($Name)",
        "      if ($Element.ValueKind -ne [System.Text.Json.JsonValueKind]::String -or $Element.GetString() -cne $ExpectedStrings[$Name]) { throw 'Receipt identity mismatch' }",
        "    }",
        "    foreach ($Name in $AllowedArrays.Keys) {",
        "      $Element = $Root.GetProperty($Name)",
        "      if ($Element.ValueKind -ne [System.Text.Json.JsonValueKind]::Array) { throw 'Receipt array invalid' }",
        "      $Allowed = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::Ordinal)",
        "      foreach ($Value in @($AllowedArrays[$Name])) { [void]$Allowed.Add([string]$Value) }",
        "      $Values = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::Ordinal)",
        "      foreach ($Item in $Element.EnumerateArray()) {",
        "        if ($Item.ValueKind -ne [System.Text.Json.JsonValueKind]::String) { throw 'Receipt array item invalid' }",
        "        $Value = $Item.GetString()",
        "        if (-not $Allowed.Contains($Value) -or -not $Values.Add($Value)) { throw 'Receipt array value invalid' }",
        "      }",
        "    }",
        "    foreach ($Name in $BooleanFields) {",
        "      $Kind = $Root.GetProperty($Name).ValueKind",
        "      if ($Kind -notin @([System.Text.Json.JsonValueKind]::True,[System.Text.Json.JsonValueKind]::False)) { throw 'Receipt boolean invalid' }",
        "    }",
        "  } finally { $Document.Dispose() }",
        "  return $Text | ConvertFrom-Json",
        "}",
        "$ReceiptFailureStage = [string]$env:MARKET_BRIEFING_TEST_RECEIPT_FAILURE",
        "$SupportedReceiptFailures = @('temp_create','post_write','post_flush','close','post_replace','cleanup','temp_write','durable_flush','atomic_replace')",
        "if ($ReceiptFailureStage.Length -gt 0 -and $ReceiptFailureStage -cnotin $SupportedReceiptFailures) { throw 'unsupported_receipt_failure_label' }",
        "$ReceiptTempToken = [string]$env:MARKET_BRIEFING_TEST_RECEIPT_TEMP_TOKEN",
        "if ($ReceiptTempToken.Length -gt 0 -and $ReceiptTempToken -notmatch '^[A-Za-z0-9-]+$') { throw 'invalid_receipt_temp_token' }",
        "function Throw-InjectedReceiptFailure {",
        "  param([string]$Stage)",
        '  throw "failure_injected=true stage=$Stage"',
        "}",
        "function Write-AtomicReceipt {",
        "  param([string]$Path,$Receipt)",
        "  $Json = ($Receipt | ConvertTo-Json -Depth 5 -Compress) + [Environment]::NewLine",
        "  $Bytes = [System.Text.UTF8Encoding]::new($false).GetBytes($Json)",
        "  $Directory = [System.IO.Path]::GetDirectoryName($Path)",
        "  $Filename = [System.IO.Path]::GetFileName($Path)",
        "  if ($ReceiptTempToken.Length -gt 0) {",
        '    $TempPath = Join-Path $Directory ".$Filename.test.$ReceiptTempToken.tmp"',
        "  } else {",
        "    $TempPath = Join-Path $Directory \".$Filename.$PID.$([System.Guid]::NewGuid().ToString('N')).tmp\"",
        "  }",
        "  $Stream = $null",
        "  $OwnsTemp = $false",
        "  try {",
        "    if ($ReceiptFailureStage -ceq 'temp_create') { Throw-InjectedReceiptFailure 'temp_create' }",
        "    try {",
        "      $Stream = [System.IO.FileStream]::new($TempPath,[System.IO.FileMode]::CreateNew,[System.IO.FileAccess]::Write,[System.IO.FileShare]::None)",
        "      $OwnsTemp = $true",
        "    } catch [System.IO.IOException] {",
        "      if ($ReceiptTempToken.Length -gt 0 -and [System.IO.File]::Exists($TempPath)) { Throw-InjectedReceiptFailure 'temp_collision' }",
        "      throw",
        "    }",
        "    if ($ReceiptFailureStage -ceq 'temp_write') { Throw-InjectedReceiptFailure 'temp_write' }",
        "    $Stream.Write($Bytes,0,$Bytes.Length)",
        "    if ($ReceiptFailureStage -ceq 'post_write') { Throw-InjectedReceiptFailure 'post_write' }",
        "    if ($ReceiptFailureStage -ceq 'durable_flush') { Throw-InjectedReceiptFailure 'durable_flush' }",
        "    $Stream.Flush($true)",
        "    if ($ReceiptFailureStage -ceq 'post_flush') { Throw-InjectedReceiptFailure 'post_flush' }",
        "    $Stream.Dispose()",
        "    $Stream = $null",
        "    if ($ReceiptFailureStage -ceq 'close') { Throw-InjectedReceiptFailure 'close' }",
        "    if ($ReceiptFailureStage -ceq 'cleanup') { Throw-InjectedReceiptFailure 'cleanup' }",
        "    if ($ReceiptFailureStage -ceq 'atomic_replace') { Throw-InjectedReceiptFailure 'atomic_replace' }",
        "    [System.IO.File]::Move($TempPath,$Path,$true)",
        "    $OwnsTemp = $false",
        "    if ($ReceiptFailureStage -ceq 'post_replace') { Throw-InjectedReceiptFailure 'post_replace' }",
        "  } finally {",
        "    if ($null -ne $Stream) { $Stream.Dispose() }",
        "    if ($OwnsTemp -and [System.IO.File]::Exists($TempPath)) {",
        "      try {",
        "        if ($ReceiptFailureStage -ceq 'cleanup') { throw [System.IO.IOException]::new('Injected receipt cleanup failure') }",
        "        [System.IO.File]::Delete($TempPath)",
        "      } catch [System.IO.IOException] { [System.IO.File]::Delete($TempPath) }",
        "    }",
        "  }",
        "}",
        "",
    ]


def load_iam_receipt_lines(
    context: TelegramRecoveryDeploymentContext,
    *,
    required: bool,
) -> list[str]:
    fingerprint = recovery_plan_fingerprint(context)
    missing = (
        "$IamReceipt = [ordered]@{ schema_version = 'dashboard_telegram_recovery_iam_receipt.v2'; plan_fingerprint = $PlanFingerprint; project_id = $Project; artifact_bucket = $ArtifactBucket; runtime_member = $RuntimeMember; bindings_added = @(); roles_created = @() }"
        if required
        else "$IamReceipt = $null"
    )
    return [
        f"$PlanFingerprint = '{fingerprint}'",
        "$IamReceiptPath = Join-Path $PSScriptRoot 'telegram_recovery_iam_receipt.json'",
        "$IamExpectedStrings = [ordered]@{ schema_version = 'dashboard_telegram_recovery_iam_receipt.v2'; plan_fingerprint = $PlanFingerprint; project_id = $Project; artifact_bucket = $ArtifactBucket; runtime_member = $RuntimeMember }",
        "$IamAllowedArrays = [ordered]@{ bindings_added = @('telegram-recovery-state-exact-prefix','telegram-recovery-audit-create-prefixes','telegram-recovery-audit-point-reads','telegram-recovery-evidence-exact-prefix','telegram-audit-repair-exact-prefixes'); roles_created = @('marketBriefing.telegramRecoveryState','marketBriefing.telegramRecoveryAuditCreate','marketBriefing.telegramRecoveryAuditRead','marketBriefing.telegramRecoveryEvidence','marketBriefing.telegramAuditRepair') }",
        "if (Test-Path -LiteralPath $IamReceiptPath) {",
        "  $IamReceipt = Read-StrictReceipt $IamReceiptPath $IamExpectedStrings $IamAllowedArrays @()",
        f"}} else {{ {missing} }}",
    ]


def load_secret_receipt_lines(
    context: TelegramRecoveryDeploymentContext,
    *,
    required: bool,
) -> list[str]:
    fingerprint = recovery_plan_fingerprint(context)
    secrets = ",".join(f"'{secret}'" for _, secret in context.secret_references)
    env_names = ",".join(f"'{name}'" for name, _ in context.secret_references)
    missing = (
        "$SecretReceipt = [ordered]@{ schema_version = 'dashboard_telegram_recovery_secret_receipt.v3'; plan_fingerprint = $PlanFingerprint; project_id = $Project; region = $Region; service_name = $Service; runtime_member = $RuntimeMember; accessors_added = @(); service_refs_added = @(); preparation_attempted = $false; preparation_completed = $false; rollback_completed = $false }"
        if required
        else "$SecretReceipt = $null"
    )
    return [
        f"$PlanFingerprint = '{fingerprint}'",
        "$SecretReceiptPath = Join-Path $PSScriptRoot 'telegram_recovery_secret_binding_receipt.json'",
        "$SecretExpectedStrings = [ordered]@{ schema_version = 'dashboard_telegram_recovery_secret_receipt.v3'; plan_fingerprint = $PlanFingerprint; project_id = $Project; region = $Region; service_name = $Service; runtime_member = $RuntimeMember }",
        f"$SecretAllowedArrays = [ordered]@{{ accessors_added = @({secrets}); service_refs_added = @({env_names}) }}",
        "if (Test-Path -LiteralPath $SecretReceiptPath) {",
        "  $SecretReceipt = Read-StrictReceipt $SecretReceiptPath $SecretExpectedStrings $SecretAllowedArrays @('preparation_attempted','preparation_completed','rollback_completed')",
        f"}} else {{ {missing} }}",
    ]
