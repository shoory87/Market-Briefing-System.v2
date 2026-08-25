from __future__ import annotations


def recovery_role_specs_lines() -> list[str]:
    return [
        "$RoleSpecs = @(",
        "  @('marketBriefing.telegramRecoveryState','Telegram recovery state CAS','storage.objects.create,storage.objects.get,storage.objects.update'),",
        "  @('marketBriefing.telegramRecoveryAuditCreate','Telegram recovery audit create','storage.objects.create'),",
        "  @('marketBriefing.telegramRecoveryAuditRead','Telegram recovery audit point read','storage.objects.get'),",
        "  @('marketBriefing.telegramRecoveryEvidence','Telegram transport response evidence','storage.objects.create,storage.objects.get'),",
        "  @('marketBriefing.telegramAuditRepair','Telegram audit repair controls and receipts','storage.objects.create,storage.objects.get')",
        ")",
    ]


def require_exact_recovery_roles_lines() -> list[str]:
    """Read and require each custom role's exact permission body."""
    return [
        *recovery_role_specs_lines(),
        "foreach ($Spec in $RoleSpecs) {",
        "  $RoleProbe = Invoke-SilentGcloud { gcloud iam roles describe $($Spec[0]) --project $Project --format=json }",
        "  if ($RoleProbe.ExitCode -ne 0) { throw 'Recovery custom role missing before Cloud Run mutation' }",
        '  $Role = ($RoleProbe.Output -join "`n") | ConvertFrom-Json',
        "  $ActualPermissions = (@($Role.includedPermissions) | Sort-Object) -join ','",
        "  if ($ActualPermissions -ne $Spec[2] -or $Role.deleted) { throw 'Recovery custom role permission drift' }",
        "}",
    ]


def require_exact_secret_access_lines() -> list[str]:
    """Freshly require exact runtime accessor IAM for configured secrets."""
    return [
        "foreach ($SecretSpec in $RecoverySecretSpecs) {",
        "  $Secret = $SecretSpec.SecretName",
        "  $IamProbe = Invoke-SilentGcloud { gcloud secrets get-iam-policy $Secret --project $Project --format=json }",
        "  if ($IamProbe.ExitCode -ne 0) { throw 'Telegram secret IAM lookup failed before Cloud Run mutation' }",
        '  $Iam = ($IamProbe.Output -join "`n") | ConvertFrom-Json',
        "  $RuntimeBindings = @($Iam.bindings | Where-Object { $RuntimeMember -in @($_.members) })",
        "  if ($RuntimeBindings.Count -ne 1 -or $RuntimeBindings[0].role -ne 'roles/secretmanager.secretAccessor') { throw 'Telegram secret access drift before Cloud Run mutation' }",
        "}",
    ]
