from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_script_support import (
    audit_repair_storage_condition,
    exact_storage_conditions,
)


def recovery_binding_classifier_lines(
    context: TelegramRecoveryDeploymentContext,
) -> list[str]:
    """Classify the total dedicated-role bucket binding inventory."""
    state_condition, audit_condition, evidence_condition = exact_storage_conditions(
        context
    )
    repair_condition = audit_repair_storage_condition(context)
    return [
        "$RecoveryBindingSpecs = @(",
        f"  @('projects/{context.project_id}/roles/marketBriefing.telegramRecoveryState','telegram-recovery-state-exact-prefix',\"{state_condition}\"),",
        f"  @('projects/{context.project_id}/roles/marketBriefing.telegramRecoveryAuditCreate','telegram-recovery-audit-create-prefixes',\"{audit_condition}\"),",
        f"  @('projects/{context.project_id}/roles/marketBriefing.telegramRecoveryAuditRead','telegram-recovery-audit-point-reads',\"{audit_condition}\"),",
        f"  @('projects/{context.project_id}/roles/marketBriefing.telegramRecoveryEvidence','telegram-recovery-evidence-exact-prefix',\"{evidence_condition}\"),",
        f"  @('projects/{context.project_id}/roles/marketBriefing.telegramAuditRepair','telegram-audit-repair-exact-prefixes',\"{repair_condition}\")",
        ")",
        "$BindingsExact = [string]$BucketIam.version -ceq '3'",
        "$RecoveryBindingInventory = [System.Collections.Generic.List[string]]::new()",
        '$RecoveryBindingInventory.Add("policy_version=$([string]$BucketIam.version)")',
        "foreach ($Spec in $RecoveryBindingSpecs) {",
        "  $RoleBindings = @($BucketIam.bindings | Where-Object { $_.role -ceq $Spec[0] })",
        "  if ($RoleBindings.Count -ne 1) { $BindingsExact = $false }",
        "  foreach ($Binding in $RoleBindings) {",
        "    $Members = @($Binding.members | ForEach-Object { [string]$_ } | Sort-Object -Unique)",
        "    $ConditionProperty = $Binding.PSObject.Properties['condition']",
        "    $Title = ''",
        "    $Expression = ''",
        "    if ($null -ne $ConditionProperty) {",
        "      $TitleProperty = $ConditionProperty.Value.PSObject.Properties['title']",
        "      $ExpressionProperty = $ConditionProperty.Value.PSObject.Properties['expression']",
        "      if ($null -ne $TitleProperty) { $Title = [string]$TitleProperty.Value }",
        "      if ($null -ne $ExpressionProperty) { $Expression = [string]$ExpressionProperty.Value }",
        "    }",
        "    $RecoveryBindingInventory.Add(\"$($Spec[0])|members=$($Members -join ',')|title=$Title|expression=$Expression\")",
        "    if ($Members.Count -ne 1 -or $Members[0] -cne $RuntimeMember -or $null -eq $ConditionProperty -or $Title -cne $Spec[1] -or $Expression -cne $Spec[2]) { $BindingsExact = $false }",
        "  }",
        "}",
        '$RecoveryBindingInventoryCanonical = @($RecoveryBindingInventory | Sort-Object) -join "`n"',
        "$RecoveryBindingInventoryBytes = [System.Text.UTF8Encoding]::new($false).GetBytes($RecoveryBindingInventoryCanonical)",
        "$RecoveryBindingInventorySha256 = [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($RecoveryBindingInventoryBytes)).ToLowerInvariant()",
    ]
