from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)


def runtime_identity_guard_lines() -> list[str]:
    return [
        '$RuntimeMember = "serviceAccount:$RuntimeServiceAccountEmail"',
        (
            "$RuntimeProjectRoles = @(gcloud projects get-iam-policy $Project "
            "--flatten='bindings[].members' "
            '--filter="bindings.members=$RuntimeMember" '
            "--format='value(bindings.role)')"
        ),
        (
            "if ($LASTEXITCODE -ne 0) { "
            "throw 'Dashboard runtime project-role lookup failed' }"
        ),
        (
            "if ($RuntimeProjectRoles.Count -gt 0) { "
            "throw 'Unexpected project role on Dashboard runtime identity' }"
        ),
        (
            "$UserManagedKeys = @(gcloud iam service-accounts keys list "
            "--iam-account $RuntimeServiceAccountEmail --project $Project "
            "--managed-by=user --format='value(name)')"
        ),
        (
            "if ($LASTEXITCODE -ne 0) { "
            "throw 'Dashboard service account key lookup failed' }"
        ),
        (
            "if ($UserManagedKeys.Count -gt 0) { "
            "throw 'Dashboard service account has a user-managed key' }"
        ),
    ]


def telegram_recovery_secret_reference_lines(
    context: TelegramRecoveryDeploymentContext,
) -> list[str]:
    """Return value-blind checks for the configured Cloud Run secret refs."""
    expected = context.secret_references
    return [
        "$ExpectedRecoverySecretRefs = @(",
        *[f"  '{env_name}={secret_name}'" for env_name, secret_name in expected],
        ")",
        "$ActualRecoverySecretRefs = @($ServiceState.spec.template.spec.containers[0].env | ForEach-Object {",
        "  $Reference = $_.PSObject.Properties['valueFrom']",
        "  if ($null -ne $Reference) {",
        "    $SecretReference = $Reference.Value.PSObject.Properties['secretKeyRef']",
        "    if ($null -ne $SecretReference) {",
        "      $Name = $SecretReference.Value.PSObject.Properties['name']",
        "      if ($null -eq $Name) { $Name = $SecretReference.Value.PSObject.Properties['secret'] }",
        '      if ($null -ne $Name) { "$($_.name)=$($Name.Value)" }',
        "    }",
        "  }",
        "} | Sort-Object -Unique)",
        "$RecoverySecretRefsExact = (",
        f"  $ActualRecoverySecretRefs.Count -eq {len(expected)} -and",
        "  @($ExpectedRecoverySecretRefs | Where-Object { $_ -notin $ActualRecoverySecretRefs }).Count -eq 0",
        ")",
    ]
