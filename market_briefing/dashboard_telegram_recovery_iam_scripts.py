from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_receipt_scripts import (
    load_iam_receipt_lines,
    strict_receipt_support_lines,
)
from .dashboard_telegram_recovery_role_scripts import recovery_role_specs_lines
from .dashboard_telegram_recovery_script_support import (
    audit_repair_storage_condition,
    exact_storage_conditions,
    recovery_script_header,
    silent_gcloud_lines,
)


def build_recovery_iam_enable_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    """Build confirmation-gated custom-role and scoped-binding enablement."""
    state_condition, audit_condition, evidence_condition = exact_storage_conditions(
        context
    )
    repair_condition = audit_repair_storage_condition(context)
    lines = [
        "param([switch]$ConfirmRecoveryIam)",
        *recovery_script_header(
            "Telegram partial-sent recovery storage IAM enablement",
            context,
        ),
        "if (-not $ConfirmRecoveryIam) { throw 'Explicit -ConfirmRecoveryIam is required' }",
        *silent_gcloud_lines(),
        *strict_receipt_support_lines(),
        *load_iam_receipt_lines(context, required=True),
        f'$StateCondition = "{state_condition}"',
        f'$AuditCondition = "{audit_condition}"',
        f'$EvidenceCondition = "{evidence_condition}"',
        f'$RepairCondition = "{repair_condition}"',
        *recovery_role_specs_lines(),
        "$BindingSpecs = @(",
        "  @('marketBriefing.telegramRecoveryState','telegram-recovery-state-exact-prefix',$StateCondition),",
        "  @('marketBriefing.telegramRecoveryAuditCreate','telegram-recovery-audit-create-prefixes',$AuditCondition),",
        "  @('marketBriefing.telegramRecoveryAuditRead','telegram-recovery-audit-point-reads',$AuditCondition),",
        "  @('marketBriefing.telegramRecoveryEvidence','telegram-recovery-evidence-exact-prefix',$EvidenceCondition),",
        "  @('marketBriefing.telegramAuditRepair','telegram-audit-repair-exact-prefixes',$RepairCondition)",
        ")",
        '$BucketProbe = Invoke-SilentGcloud { gcloud storage buckets get-iam-policy "gs://$ArtifactBucket" --project $Project --format=json }',
        "$BucketIam = Convert-ProbeJson $BucketProbe 'Recovery bucket IAM lookup failed'",
        "foreach ($Spec in $RoleSpecs) {",
        "  $RoleId = $Spec[0]",
        "  $RoleProbe = Invoke-SilentGcloud { gcloud iam roles describe $RoleId --project $Project --format=json }",
        "  if ($RoleProbe.ExitCode -eq 0) {",
        '    $Role = ($RoleProbe.Output -join "`n") | ConvertFrom-Json',
        "    $Actual = (@($Role.includedPermissions) | Sort-Object) -join ','",
        "    if ($Actual -ne $Spec[2] -or $Role.deleted) { throw 'Existing recovery custom role differs from plan' }",
        "  } else {",
        "    $CreateProbe = Invoke-SilentGcloud { gcloud iam roles create $RoleId --project $Project --title=$($Spec[1]) --description='Dedicated Telegram recovery runtime permission' --stage=GA --permissions=$($Spec[2]) --quiet }",
        "    if ($CreateProbe.ExitCode -ne 0) { throw 'Recovery custom role creation failed' }",
        "    if ($RoleId -notin @($IamReceipt.roles_created)) {",
        "      $IamReceipt.roles_created += $RoleId",
        "      Write-AtomicReceipt $IamReceiptPath $IamReceipt",
        "    }",
        "  }",
        "}",
        "if (-not (Test-Path -LiteralPath $IamReceiptPath)) { Write-AtomicReceipt $IamReceiptPath $IamReceipt }",
        "foreach ($Spec in $BindingSpecs) {",
        '  $RoleName = "projects/$Project/roles/$($Spec[0])"',
        "  $MemberBindings = @($BucketIam.bindings | Where-Object { $_.role -eq $RoleName -and $RuntimeMember -in @($_.members) })",
        "  $Exact = @($MemberBindings | Where-Object { $_.condition.title -eq $Spec[1] -and $_.condition.expression -eq $Spec[2] })",
        "  if ($Exact.Count -gt 1 -or ($MemberBindings.Count -gt 0 -and $Exact.Count -ne 1)) { throw 'Altered recovery storage binding requires review' }",
        "  if ($Exact.Count -eq 0) {",
        '    $Condition = "expression=$($Spec[2]),title=$($Spec[1]),description=Exact Telegram recovery artifact scope"',
        '    $AddProbe = Invoke-SilentGcloud { gcloud storage buckets add-iam-policy-binding "gs://$ArtifactBucket" --project $Project --member=$RuntimeMember --role=$RoleName --condition=$Condition --quiet }',
        "    if ($AddProbe.ExitCode -ne 0) { throw 'Recovery storage binding failed' }",
        "    if ($Spec[1] -notin @($IamReceipt.bindings_added)) {",
        "      $IamReceipt.bindings_added += $Spec[1]",
        "      Write-AtomicReceipt $IamReceiptPath $IamReceipt",
        "    }",
        "  }",
        "}",
        "Write-Output 'Recovery storage IAM changes accepted; deployment remains disabled'",
        "",
    ]
    return "\n".join(lines)
