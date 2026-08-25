from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_receipt_scripts import recovery_environment_names


def rollback_environment_inventory_support_lines(
    context: TelegramRecoveryDeploymentContext,
) -> list[str]:
    """Render strict ordered Cloud Run environment inventory parsing."""
    allowed = (
        *recovery_environment_names(context),
        *(name for name, _ in context.secret_references),
    )
    return [
        "$RecoveryEnvironmentAllowlist = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::Ordinal)",
        *[f"[void]$RecoveryEnvironmentAllowlist.Add('{name}')" for name in allowed],
        "function Convert-StrictRecoveryEnvironmentInventory {",
        "  param($ServiceState)",
        "  $ExactNames = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::Ordinal)",
        "  $FoldedNames = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)",
        "  $Plain = [System.Collections.Generic.Dictionary[string,string]]::new([System.StringComparer]::Ordinal)",
        "  $Secrets = [System.Collections.Generic.Dictionary[string,string]]::new([System.StringComparer]::Ordinal)",
        "  foreach ($Item in @($ServiceState.spec.template.spec.containers[0].env)) {",
        "    $NameProperty = $Item.PSObject.Properties['name']",
        "    if ($null -eq $NameProperty) { throw 'Recovery environment name is missing' }",
        "    $Name = [string]$NameProperty.Value",
        "    if ($Name -cnotmatch '^[A-Za-z_][A-Za-z0-9_]*$') { throw 'Recovery environment name is not exact ASCII' }",
        "    if (-not $ExactNames.Add($Name) -or -not $FoldedNames.Add($Name)) { throw 'Duplicate recovery environment name' }",
        "    $IsRecoveryPrefix = $Name.StartsWith('TELEGRAM_PARTIAL_RECOVERY_',[System.StringComparison]::OrdinalIgnoreCase)",
        "    if ($IsRecoveryPrefix -and -not $RecoveryEnvironmentAllowlist.Contains($Name)) { throw 'Unknown recovery environment name' }",
        "    $ValueProperty = $Item.PSObject.Properties['value']",
        "    $FromProperty = $Item.PSObject.Properties['valueFrom']",
        "    if (($null -eq $ValueProperty) -eq ($null -eq $FromProperty)) { throw 'Recovery environment representation is ambiguous' }",
        "    if ($null -ne $ValueProperty) {",
        "      $Plain.Add($Name,[string]$ValueProperty.Value)",
        "    } else {",
        "      $ReferenceProperty = $FromProperty.Value.PSObject.Properties['secretKeyRef']",
        "      if ($null -eq $ReferenceProperty) { throw 'Recovery secret environment reference is missing' }",
        "      $SecretNameProperty = $ReferenceProperty.Value.PSObject.Properties['name']",
        "      if ($null -eq $SecretNameProperty) { $SecretNameProperty = $ReferenceProperty.Value.PSObject.Properties['secret'] }",
        "      if ($null -eq $SecretNameProperty) { throw 'Recovery secret name is missing' }",
        "      $Secrets.Add($Name,[string]$SecretNameProperty.Value)",
        "    }",
        "  }",
        "  [pscustomobject]@{ PlainEnv = $Plain; SecretRefs = $Secrets; OrderedNames = @($ExactNames) }",
        "}",
        "function Read-StrictRecoveryEnvironmentInventory {",
        "  $Probe = Invoke-SilentGcloud { gcloud run services describe $Service --project $Project --region $Region --format=json }",
        "  $State = Convert-ProbeJson $Probe 'Recovery service environment lookup failed'",
        "  Convert-StrictRecoveryEnvironmentInventory $State",
        "}",
    ]
