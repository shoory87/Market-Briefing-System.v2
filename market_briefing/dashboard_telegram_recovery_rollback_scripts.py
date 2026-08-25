from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_receipt_scripts import (
    load_iam_receipt_lines,
    load_secret_receipt_lines,
    strict_receipt_support_lines,
)
from .dashboard_telegram_recovery_service_receipt_scripts import (
    load_activation_receipt_lines,
    load_deployment_receipt_lines,
)
from .dashboard_telegram_recovery_role_scripts import recovery_role_specs_lines
from .dashboard_telegram_recovery_rollback_action_scripts import (
    rollback_reconciliation_action_lines,
)
from .dashboard_telegram_recovery_rollback_environment_inventory import (
    rollback_environment_inventory_support_lines,
)
from .dashboard_telegram_recovery_rollback_preflight_scripts import (
    rollback_state_classification_lines,
)
from .dashboard_telegram_recovery_script_support import (
    audit_repair_storage_condition,
    exact_storage_conditions,
    recovery_script_header,
    silent_gcloud_lines,
)


def build_recovery_rollback_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    """Build independently reconciling, crash-consistent rollback."""
    state_condition, audit_condition, evidence_condition = exact_storage_conditions(
        context
    )
    repair_condition = audit_repair_storage_condition(context)
    lines = [
        "param([switch]$ConfirmRecoveryRollback)",
        *recovery_script_header(
            "Telegram partial-sent recovery receipt-scoped rollback",
            context,
        ),
        "if (-not $ConfirmRecoveryRollback) { throw 'Explicit -ConfirmRecoveryRollback is required' }",
        *silent_gcloud_lines(),
        *rollback_environment_inventory_support_lines(context),
        *strict_receipt_support_lines(),
        *load_activation_receipt_lines(context, required=False),
        *load_deployment_receipt_lines(context, required=False),
        *load_secret_receipt_lines(context, required=False),
        *load_iam_receipt_lines(context, required=False),
        f'$StateCondition = "{state_condition}"',
        f'$AuditCondition = "{audit_condition}"',
        f'$EvidenceCondition = "{evidence_condition}"',
        f'$RepairCondition = "{repair_condition}"',
        "$BindingSpecs = @(",
        "  @('marketBriefing.telegramRecoveryState','telegram-recovery-state-exact-prefix',$StateCondition),",
        "  @('marketBriefing.telegramRecoveryAuditCreate','telegram-recovery-audit-create-prefixes',$AuditCondition),",
        "  @('marketBriefing.telegramRecoveryAuditRead','telegram-recovery-audit-point-reads',$AuditCondition),",
        "  @('marketBriefing.telegramRecoveryEvidence','telegram-recovery-evidence-exact-prefix',$EvidenceCondition),",
        "  @('marketBriefing.telegramAuditRepair','telegram-audit-repair-exact-prefixes',$RepairCondition)",
        ")",
        *recovery_role_specs_lines(),
        "$HasActivation = $null -ne $ActivationReceipt -and $ActivationReceipt.activation_attempted",
        "$HasDeployment = $null -ne $DeploymentReceipt -and @($DeploymentReceipt.environment_added).Count -gt 0",
        "$HasServiceRefs = $null -ne $SecretReceipt -and @($SecretReceipt.service_refs_added).Count -gt 0",
        "$HasAccessors = $null -ne $SecretReceipt -and @($SecretReceipt.accessors_added).Count -gt 0",
        "$HasBindings = $null -ne $IamReceipt -and @($IamReceipt.bindings_added).Count -gt 0",
        "$HasRoles = $null -ne $IamReceipt -and @($IamReceipt.roles_created).Count -gt 0",
        *rollback_state_classification_lines(context),
        *rollback_reconciliation_action_lines(context),
        "Write-Output 'Receipt-scoped Telegram recovery rollback completed'",
        "",
    ]
    return "\n".join(lines)
