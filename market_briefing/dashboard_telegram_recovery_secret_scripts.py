from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_receipt_scripts import (
    load_secret_receipt_lines,
    strict_receipt_support_lines,
)
from .dashboard_telegram_recovery_role_scripts import (
    require_exact_recovery_roles_lines,
    require_exact_secret_access_lines,
)
from .dashboard_telegram_recovery_script_support import (
    recovery_script_header,
    silent_gcloud_lines,
)


def build_recovery_secret_bindings_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    """Build cumulative, value-blind secret IAM and reference repair."""
    lines = [
        "param([switch]$ConfirmRecoverySecretBindings)",
        *recovery_script_header(
            "Telegram recovery existing-secret binding repair",
            context,
        ),
        "if (-not $ConfirmRecoverySecretBindings) { throw 'Explicit -ConfirmRecoverySecretBindings is required' }",
        *silent_gcloud_lines(),
        *strict_receipt_support_lines(),
        *load_secret_receipt_lines(context, required=True),
        "$ServiceProbe = Invoke-SilentGcloud { gcloud run services describe $Service --project $Project --region $Region --format=json }",
        "$ServiceState = Convert-ProbeJson $ServiceProbe 'Recovery service lookup failed'",
        "$Expected = [ordered]@{}",
        "foreach ($Spec in $RecoverySecretSpecs) { $Expected[$Spec.EnvName] = $Spec.SecretName }",
        "$Actual = @{}",
        "foreach ($Item in @($ServiceState.spec.template.spec.containers[0].env)) {",
        "  $From = $Item.PSObject.Properties['valueFrom']",
        "  if ($null -ne $From) {",
        "    $Ref = $From.Value.PSObject.Properties['secretKeyRef']",
        "    if ($null -ne $Ref) {",
        "      $Name = $Ref.Value.PSObject.Properties['name']",
        "      if ($null -eq $Name) { $Name = $Ref.Value.PSObject.Properties['secret'] }",
        "      if ($null -ne $Name) { $Actual[[string]$Item.name] = [string]$Name.Value }",
        "    }",
        "  }",
        "}",
        "$MissingRefs = @()",
        "foreach ($Name in $Expected.Keys) {",
        "  if ($Actual.ContainsKey($Name) -and $Actual[$Name] -cne $Expected[$Name]) { throw 'Altered Telegram secret reference requires review' }",
        "  if (-not $Actual.ContainsKey($Name)) { $MissingRefs += $Name }",
        "}",
        "foreach ($Spec in $RecoverySecretSpecs) {",
        "  $Secret = $Spec.SecretName",
        "  $SecretProbe = Invoke-SilentGcloud { gcloud secrets describe $Secret --project $Project --format='value(name)' }",
        "  if ($SecretProbe.ExitCode -ne 0) { throw 'Existing Telegram secret reference is missing' }",
        "  $IamProbe = Invoke-SilentGcloud { gcloud secrets get-iam-policy $Secret --project $Project --format=json }",
        "  $Iam = Convert-ProbeJson $IamProbe 'Telegram secret IAM lookup failed'",
        "  $RuntimeBindings = @($Iam.bindings | Where-Object { $RuntimeMember -in @($_.members) })",
        "  $Accessor = @($RuntimeBindings | Where-Object { $_.role -eq 'roles/secretmanager.secretAccessor' })",
        "  if ($RuntimeBindings.Count -gt $Accessor.Count -or $Accessor.Count -gt 1) { throw 'Altered Telegram secret IAM requires review' }",
        "  if ($Accessor.Count -eq 0) {",
        "    if ($Secret -notin @($SecretReceipt.accessors_added)) {",
        "      $SecretReceipt.accessors_added += $Secret",
        "      $SecretReceipt.preparation_attempted = $true",
        "      $SecretReceipt.preparation_completed = $false",
        "      $SecretReceipt.rollback_completed = $false",
        "      Write-AtomicReceipt $SecretReceiptPath $SecretReceipt",
        "    }",
        "    $AddProbe = Invoke-SilentGcloud { gcloud secrets add-iam-policy-binding $Secret --project $Project --member=$RuntimeMember --role=roles/secretmanager.secretAccessor --condition=None --quiet }",
        "    if ($AddProbe.ExitCode -ne 0) { throw 'Telegram secret accessor binding failed' }",
        "  }",
        "}",
        "if ($MissingRefs.Count -gt 0) {",
        *require_exact_recovery_roles_lines(),
        *require_exact_secret_access_lines(),
        "  foreach ($Name in $MissingRefs) {",
        "    if ($Name -notin @($SecretReceipt.service_refs_added)) { $SecretReceipt.service_refs_added += $Name }",
        "  }",
        "  $SecretReceipt.preparation_attempted = $true",
        "  $SecretReceipt.preparation_completed = $false",
        "  $SecretReceipt.rollback_completed = $false",
        "  Write-AtomicReceipt $SecretReceiptPath $SecretReceipt",
        "  $UpdateSecrets = @($MissingRefs | ForEach-Object { \"$_=$($Expected[$_]):latest\" }) -join ','",
        "  gcloud run services update $Service --project $Project --region $Region --update-secrets=$UpdateSecrets --quiet | Out-Null",
        "  if ($LASTEXITCODE -ne 0) { throw 'Recovery service secret binding update failed' }",
        "}",
        "if ($SecretReceipt.preparation_attempted) {",
        "  $SecretReceipt.preparation_completed = $true",
        "  Write-AtomicReceipt $SecretReceiptPath $SecretReceipt",
        "} elseif (-not (Test-Path -LiteralPath $SecretReceiptPath)) { Write-AtomicReceipt $SecretReceiptPath $SecretReceipt }",
        "Write-Output 'Existing Telegram secret references bound without value access'",
        "",
    ]
    return "\n".join(lines)
