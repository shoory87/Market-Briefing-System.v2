from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)


def recovery_script_header(
    title: str,
    context: TelegramRecoveryDeploymentContext,
) -> list[str]:
    """Build validated literal variables shared by recovery scripts."""
    secret_variables = [
        f"$BotTokenSecret = '{context.bot_token_secret}'",
        f"$ChatIdSecret = '{context.chat_id_secret}'",
    ]
    if context.thread_id_secret is not None:
        secret_variables.append(f"$ThreadIdSecret = '{context.thread_id_secret}'")
    secret_specs = [
        f"  [pscustomobject]@{{ EnvName = '{env_name}'; "
        + f"SecretName = '{secret_name}' }}"
        for env_name, secret_name in context.secret_references
    ]
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"# {title}",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        f"$Service = '{context.service_name}'",
        f"$ArtifactBucket = '{context.artifact_bucket}'",
        f"$RuntimeServiceAccountEmail = '{context.runtime_service_account_email}'",
        f"$RecoveryPrefix = '{context.recovery_prefix}'",
        f"$AuditPrefix = '{context.audit_prefix}'",
        f"$AuditRecoveryPrefix = '{context.audit_recovery_prefix}'",
        "$TransportEvidencePrefix = 'telegram_recovery_transport_evidence/v1/cases/'",
        *secret_variables,
        "$RecoverySecretSpecs = @(",
        *secret_specs,
        ")",
        '$RuntimeMember = "serviceAccount:$RuntimeServiceAccountEmail"',
        "",
    ]


def silent_gcloud_lines() -> list[str]:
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
        "  [pscustomobject]@{ Output = $CommandOutput; ExitCode = $CommandExitCode }",
        "}",
        "function Convert-ProbeJson {",
        "  param($Probe, [string]$SafeError)",
        "  if ($Probe.ExitCode -ne 0) { throw $SafeError }",
        '  ($Probe.Output -join "`n") | ConvertFrom-Json',
        "}",
        "",
    ]


def exact_storage_conditions(
    context: TelegramRecoveryDeploymentContext,
) -> tuple[str, str, str]:
    state = (
        "resource.name.startsWith('projects/_/buckets/"
        f"{context.artifact_bucket}/objects/{context.recovery_prefix}')"
    )
    audit = " || ".join(
        (
            (
                "resource.name.startsWith('projects/_/buckets/"
                f"{context.artifact_bucket}/objects/{context.audit_prefix}')"
            ),
            (
                "resource.name.startsWith('projects/_/buckets/"
                f"{context.artifact_bucket}/objects/"
                f"{context.audit_recovery_prefix}')"
            ),
        )
    )
    evidence = (
        "resource.name.startsWith('projects/_/buckets/"
        f"{context.artifact_bucket}/objects/"
        "telegram_recovery_transport_evidence/v1/cases/')"
    )
    return state, audit, evidence


def audit_repair_storage_condition(context: TelegramRecoveryDeploymentContext) -> str:
    """Scope create/get authority to repair intents, claims, and receipts."""
    prefixes = (
        "telegram_recovery_audit_repairs/v1/intents/",
        "telegram_recovery_audit_repairs/v1/claims/",
        "telegram_recovery_audit_repair_receipts/v1/receipts/",
    )
    return " || ".join(
        f"resource.name.startsWith('projects/_/buckets/{context.artifact_bucket}/objects/{prefix}')"
        for prefix in prefixes
    )
