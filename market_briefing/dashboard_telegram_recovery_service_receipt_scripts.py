from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_receipt_scripts import (
    recovery_environment_names,
    recovery_plan_fingerprint,
)


def load_activation_receipt_lines(
    context: TelegramRecoveryDeploymentContext,
    *,
    required: bool,
) -> list[str]:
    """Load strict activation ownership or initialize an empty receipt."""
    fingerprint = recovery_plan_fingerprint(context)
    missing = (
        "$ActivationReceipt = [ordered]@{ schema_version = 'dashboard_telegram_recovery_activation_receipt.v2'; plan_fingerprint = $PlanFingerprint; project_id = $Project; region = $Region; service_name = $Service; enabled_baseline = 'false'; pre_enable_false_verified = $false; activation_attempted = $false; activation_completed = $false; rollback_completed = $false }"
        if required
        else "$ActivationReceipt = $null"
    )
    return [
        f"$PlanFingerprint = '{fingerprint}'",
        "$ActivationReceiptPath = Join-Path $PSScriptRoot 'telegram_recovery_activation_receipt.json'",
        "$ActivationExpectedStrings = [ordered]@{ schema_version = 'dashboard_telegram_recovery_activation_receipt.v2'; plan_fingerprint = $PlanFingerprint; project_id = $Project; region = $Region; service_name = $Service; enabled_baseline = 'false' }",
        "if (Test-Path -LiteralPath $ActivationReceiptPath) {",
        "  $ActivationReceipt = Read-StrictReceipt $ActivationReceiptPath $ActivationExpectedStrings @{} @('pre_enable_false_verified','activation_attempted','activation_completed','rollback_completed')",
        f"}} else {{ {missing} }}",
    ]


def load_deployment_receipt_lines(
    context: TelegramRecoveryDeploymentContext,
    *,
    required: bool,
) -> list[str]:
    """Load strict per-environment preparation ownership."""
    fingerprint = recovery_plan_fingerprint(context)
    names = ",".join(f"'{name}'" for name in recovery_environment_names(context))
    missing = (
        "$DeploymentReceipt = [ordered]@{ schema_version = 'dashboard_telegram_recovery_deployment_receipt.v3'; plan_fingerprint = $PlanFingerprint; project_id = $Project; region = $Region; service_name = $Service; environment_added = @(); preparation_attempted = $false; preparation_completed = $false; rollback_completed = $false; deployment_added = $false }"
        if required
        else "$DeploymentReceipt = $null"
    )
    return [
        f"$PlanFingerprint = '{fingerprint}'",
        "$DeploymentReceiptPath = Join-Path $PSScriptRoot 'telegram_recovery_deployment_receipt.json'",
        "$DeploymentExpectedStrings = [ordered]@{ schema_version = 'dashboard_telegram_recovery_deployment_receipt.v3'; plan_fingerprint = $PlanFingerprint; project_id = $Project; region = $Region; service_name = $Service }",
        f"$DeploymentAllowedArrays = [ordered]@{{ environment_added = @({names}) }}",
        "if (Test-Path -LiteralPath $DeploymentReceiptPath) {",
        "  $DeploymentReceipt = Read-StrictReceipt $DeploymentReceiptPath $DeploymentExpectedStrings $DeploymentAllowedArrays @('preparation_attempted','preparation_completed','rollback_completed','deployment_added')",
        f"}} else {{ {missing} }}",
    ]
