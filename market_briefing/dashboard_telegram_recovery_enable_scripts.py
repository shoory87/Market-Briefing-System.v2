from __future__ import annotations

from .dashboard_deployment_identity_scripts import (
    telegram_recovery_secret_reference_lines,
)
from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_receipt_scripts import strict_receipt_support_lines
from .dashboard_telegram_recovery_service_receipt_scripts import (
    load_deployment_receipt_lines,
)
from .dashboard_telegram_recovery_role_scripts import (
    require_exact_recovery_roles_lines,
    require_exact_secret_access_lines,
)
from .dashboard_telegram_recovery_script_support import (
    audit_repair_storage_condition,
    exact_storage_conditions,
    recovery_script_header,
    silent_gcloud_lines,
)


def build_recovery_deployment_enable_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    """Build exact recovery configuration while keeping the feature disabled."""
    state_condition, audit_condition, evidence_condition = exact_storage_conditions(
        context
    )
    repair_condition = audit_repair_storage_condition(context)
    expected_env = _expected_environment_lines(context)
    lines = [
        "param([switch]$ConfirmRecoveryPreparation)",
        *recovery_script_header(
            "Telegram partial-sent recovery disabled preparation",
            context,
        ),
        "if (-not $ConfirmRecoveryPreparation) { throw 'Explicit -ConfirmRecoveryPreparation is required' }",
        *silent_gcloud_lines(),
        *strict_receipt_support_lines(),
        *load_deployment_receipt_lines(context, required=True),
        "$ServiceProbe = Invoke-SilentGcloud { gcloud run services describe $Service --project $Project --region $Region --format=json }",
        "$ServiceState = Convert-ProbeJson $ServiceProbe 'Recovery service lookup failed'",
        *telegram_recovery_secret_reference_lines(context),
        "if (-not $RecoverySecretRefsExact) { throw 'Exact Telegram secret references are required before recovery deployment' }",
        f'$ExpectedStateCondition = "{state_condition}"',
        f'$ExpectedAuditCondition = "{audit_condition}"',
        f'$ExpectedEvidenceCondition = "{evidence_condition}"',
        f'$ExpectedRepairCondition = "{repair_condition}"',
        '$BucketProbe = Invoke-SilentGcloud { gcloud storage buckets get-iam-policy "gs://$ArtifactBucket" --project $Project --format=json }',
        "$BucketIam = Convert-ProbeJson $BucketProbe 'Recovery bucket IAM lookup failed'",
        "$BindingSpecs = @(",
        "  @(\"projects/$Project/roles/marketBriefing.telegramRecoveryState\",'telegram-recovery-state-exact-prefix',$ExpectedStateCondition),",
        "  @(\"projects/$Project/roles/marketBriefing.telegramRecoveryAuditCreate\",'telegram-recovery-audit-create-prefixes',$ExpectedAuditCondition),",
        "  @(\"projects/$Project/roles/marketBriefing.telegramRecoveryAuditRead\",'telegram-recovery-audit-point-reads',$ExpectedAuditCondition),",
        "  @(\"projects/$Project/roles/marketBriefing.telegramRecoveryEvidence\",'telegram-recovery-evidence-exact-prefix',$ExpectedEvidenceCondition),",
        "  @(\"projects/$Project/roles/marketBriefing.telegramAuditRepair\",'telegram-audit-repair-exact-prefixes',$ExpectedRepairCondition)",
        ")",
        "foreach ($Spec in $BindingSpecs) {",
        "  $Matches = @($BucketIam.bindings | Where-Object { $_.role -eq $Spec[0] -and $RuntimeMember -in @($_.members) -and $_.condition.title -ceq $Spec[1] -and $_.condition.expression -ceq $Spec[2] })",
        "  if ($Matches.Count -ne 1) { throw 'Exact recovery storage bindings are required before recovery deployment' }",
        "}",
        "$Expected = [ordered]@{",
        *expected_env,
        "}",
        "$Actual = @{}",
        "foreach ($Item in @($ServiceState.spec.template.spec.containers[0].env)) {",
        "  $Value = $Item.PSObject.Properties['value']",
        "  if ($null -ne $Value) { $Actual[[string]$Item.name] = [string]$Value.Value }",
        "}",
        "$Present = @($Expected.Keys | Where-Object { $Actual.ContainsKey($_) })",
        "$Wrong = @($Present | Where-Object { $Actual[$_] -cne $Expected[$_] })",
        "$Extra = @($Actual.Keys | Where-Object { $_ -clike 'TELEGRAM_PARTIAL_RECOVERY_*' -and $_ -cnotin @($Expected.Keys) })",
        "$Missing = @($Expected.Keys | Where-Object { -not $Actual.ContainsKey($_) })",
        "$ConfigurationClassification = if ($Wrong.Count -gt 0) { 'WRONG' } elseif ($Extra.Count -gt 0) { 'EXTRA' } elseif ($Present.Count -eq 0) { 'ABSENT' } elseif ($Missing.Count -eq 0) { 'EXACT_COMPLETE' } else { 'EXACT_SUBSET' }",
        "if ($ConfigurationClassification -in @('WRONG','EXTRA')) { throw 'Altered or extra recovery deployment configuration requires review' }",
        "if ($Missing.Count -gt 0) {",
        *require_exact_recovery_roles_lines(),
        *require_exact_secret_access_lines(),
        "  foreach ($Name in $Missing) {",
        "    if ($Name -notin @($DeploymentReceipt.environment_added)) { $DeploymentReceipt.environment_added += $Name }",
        "  }",
        "  $DeploymentReceipt.preparation_attempted = $true",
        "  $DeploymentReceipt.preparation_completed = $false",
        "  $DeploymentReceipt.rollback_completed = $false",
        "  $DeploymentReceipt.deployment_added = $true",
        "  Write-AtomicReceipt $DeploymentReceiptPath $DeploymentReceipt",
        "  $UpdateEnv = @($Missing | ForEach-Object { \"$_=$($Expected[$_])\" }) -join ','",
        "  gcloud run services update $Service --project $Project --region $Region --update-env-vars=$UpdateEnv --max 1 --quiet | Out-Null",
        "  if ($LASTEXITCODE -ne 0) { throw 'Recovery deployment enablement failed' }",
        "  $DeploymentReceipt.preparation_completed = $true",
        "  Write-AtomicReceipt $DeploymentReceiptPath $DeploymentReceipt",
        "} elseif (@($DeploymentReceipt.environment_added).Count -gt 0 -and -not $DeploymentReceipt.preparation_completed) {",
        "  $DeploymentReceipt.preparation_completed = $true",
        "  Write-AtomicReceipt $DeploymentReceiptPath $DeploymentReceipt",
        "}",
        "if (-not (Test-Path -LiteralPath $DeploymentReceiptPath)) { Write-AtomicReceipt $DeploymentReceiptPath $DeploymentReceipt }",
        "Write-Output 'Recovery configuration exact and prepared with feature disabled'",
        "",
    ]
    return "\n".join(lines)


def _expected_environment_lines(
    context: TelegramRecoveryDeploymentContext,
) -> list[str]:
    lines = [
        "  TELEGRAM_PARTIAL_RECOVERY_ENABLED = 'false'",
        "  TELEGRAM_PARTIAL_RECOVERY_GCS_BUCKET = $ArtifactBucket",
        "  TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX = $RecoveryPrefix",
        "  TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE = 'TELEGRAM_BOT_TOKEN'",
        "  TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE = 'TELEGRAM_CHAT_ID'",
        "  TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE = 'TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SECONDS'",
        "  TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SECONDS = '10'",
    ]
    if context.thread_id_secret is not None:
        lines.append(
            "  TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE = 'TELEGRAM_MESSAGE_THREAD_ID'"
        )
    return lines
