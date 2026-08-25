from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)


def rollback_state_classification_lines(
    context: TelegramRecoveryDeploymentContext,
) -> list[str]:
    """Classify every owned resource as exact, absent, or ambiguous."""
    return [
        "$DeploymentPresentNames = @()",
        "$DeploymentAbsentNames = @()",
        "$ServiceRefsPresent = @()",
        "$ServiceRefsAbsent = @()",
        "$AccessorsPresent = @()",
        "$AccessorsAbsent = @()",
        "$BindingsPresent = @()",
        "$BindingsAbsent = @()",
        "$RolesPresent = @()",
        "$RolesAbsent = @()",
        "$HasAnyOwnership = $HasActivation -or $HasDeployment -or $HasServiceRefs -or $HasAccessors -or $HasBindings -or $HasRoles",
        "$GlobalRecoveryInventory = $null",
        "if ($HasAnyOwnership) { $GlobalRecoveryInventory = Read-StrictRecoveryEnvironmentInventory }",
        *_service_classification_lines(context),
        *_secret_classification_lines(),
        *_binding_classification_lines(),
        *_role_classification_lines(),
    ]


def _service_classification_lines(
    context: TelegramRecoveryDeploymentContext,
) -> list[str]:
    expected = [
        "    TELEGRAM_PARTIAL_RECOVERY_ENABLED = 'false'",
        "    TELEGRAM_PARTIAL_RECOVERY_GCS_BUCKET = $ArtifactBucket",
        "    TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX = $RecoveryPrefix",
        "    TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE = 'TELEGRAM_BOT_TOKEN'",
        "    TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE = 'TELEGRAM_CHAT_ID'",
        "    TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE = 'TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SECONDS'",
        "    TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SECONDS = '10'",
    ]
    if context.thread_id_secret is not None:
        expected.append(
            "    TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE = 'TELEGRAM_MESSAGE_THREAD_ID'"
        )
    return [
        "$ActivationRemovalNeeded = $false",
        "if ($HasActivation -or $HasDeployment -or $HasServiceRefs) {",
        "  $Inventory = $GlobalRecoveryInventory",
        "  $PlainEnv = $Inventory.PlainEnv",
        "  $SecretRefs = $Inventory.SecretRefs",
        "  if ($HasActivation) {",
        "    if (-not $ActivationReceipt.pre_enable_false_verified) { throw 'Activation receipt lacks verified false baseline' }",
        "    if ($SecretRefs.ContainsKey('TELEGRAM_PARTIAL_RECOVERY_ENABLED')) { throw 'Recovery activation representation drift before rollback' }",
        "    if ($PlainEnv.ContainsKey('TELEGRAM_PARTIAL_RECOVERY_ENABLED')) {",
        "      $EnabledValue = $PlainEnv['TELEGRAM_PARTIAL_RECOVERY_ENABLED']",
        "      if ($EnabledValue -ceq 'true') { $ActivationRemovalNeeded = $true }",
        "      elseif ($EnabledValue -cne 'false') { throw 'Recovery activation state drift before rollback' }",
        "    }",
        "  }",
        "  if ($HasDeployment) {",
        "    $ExpectedEnv = [ordered]@{",
        *expected,
        "    }",
        "    foreach ($Name in @($DeploymentReceipt.environment_added)) {",
        "      if ($SecretRefs.ContainsKey($Name)) { throw 'Recovery preparation representation drift before rollback' }",
        "      if ($PlainEnv.ContainsKey($Name)) {",
        "        $Value = $PlainEnv[$Name]",
        "        if ($Name -ceq 'TELEGRAM_PARTIAL_RECOVERY_ENABLED' -and $ActivationRemovalNeeded -and $Value -ceq 'true') {",
        "          $DeploymentPresentNames += $Name",
        "        } elseif ($Value -ceq $ExpectedEnv[$Name]) {",
        "          $DeploymentPresentNames += $Name",
        "        } else { throw 'Recovery preparation state drift before rollback' }",
        "      } else { $DeploymentAbsentNames += $Name }",
        "    }",
        "  }",
        "  if ($HasServiceRefs) {",
        "    foreach ($Spec in $RecoverySecretSpecs) {",
        "      if ($Spec.EnvName -in @($SecretReceipt.service_refs_added)) {",
        "        if ($PlainEnv.ContainsKey($Spec.EnvName)) { throw 'Recovery secret representation drift before rollback' }",
        "        if ($SecretRefs.ContainsKey($Spec.EnvName)) {",
        "          if ($SecretRefs[$Spec.EnvName] -cne $Spec.SecretName) { throw 'Recovery secret reference drift before rollback' }",
        "          $ServiceRefsPresent += $Spec.EnvName",
        "        } else { $ServiceRefsAbsent += $Spec.EnvName }",
        "      }",
        "    }",
        "  }",
        "}",
    ]


def _secret_classification_lines() -> list[str]:
    return [
        "if ($HasAccessors) {",
        "  foreach ($Spec in $RecoverySecretSpecs) {",
        "    $Secret = $Spec.SecretName",
        "    if ($Secret -in @($SecretReceipt.accessors_added)) {",
        "      $IamProbe = Invoke-SilentGcloud { gcloud secrets get-iam-policy $Secret --project $Project --format=json }",
        "      $Iam = Convert-ProbeJson $IamProbe 'Recovery secret rollback IAM lookup failed'",
        "      $RuntimeBindings = @($Iam.bindings | Where-Object { $RuntimeMember -in @($_.members) })",
        "      if ($RuntimeBindings.Count -eq 0) {",
        "        $AccessorsAbsent += $Secret",
        "      } elseif ($RuntimeBindings.Count -eq 1 -and $RuntimeBindings[0].role -ceq 'roles/secretmanager.secretAccessor') {",
        "        $AccessorsPresent += $Secret",
        "      } else { throw 'Recovery secret IAM drift before rollback' }",
        "    }",
        "  }",
        "}",
    ]


def _binding_classification_lines() -> list[str]:
    return [
        "if ($HasBindings) {",
        '  $BucketProbe = Invoke-SilentGcloud { gcloud storage buckets get-iam-policy "gs://$ArtifactBucket" --project $Project --format=json }',
        "  $BucketIam = Convert-ProbeJson $BucketProbe 'Recovery rollback bucket IAM lookup failed'",
        "  foreach ($Spec in $BindingSpecs) {",
        "    if ($Spec[1] -in @($IamReceipt.bindings_added)) {",
        '      $RoleName = "projects/$Project/roles/$($Spec[0])"',
        "      $MemberBindings = @($BucketIam.bindings | Where-Object { $_.role -ceq $RoleName -and $RuntimeMember -cin @($_.members) })",
        "      $Exact = @($MemberBindings | Where-Object { $_.condition.title -ceq $Spec[1] -and $_.condition.expression -ceq $Spec[2] })",
        "      if ($MemberBindings.Count -eq 0) {",
        "        $BindingsAbsent += $Spec[1]",
        "      } elseif ($MemberBindings.Count -eq 1 -and $Exact.Count -eq 1) {",
        "        $BindingsPresent += $Spec[1]",
        "      } else { throw 'Recovery storage IAM drift before rollback' }",
        "    }",
        "  }",
        "}",
    ]


def _role_classification_lines() -> list[str]:
    return [
        "if ($HasRoles) {",
        "  foreach ($Spec in $RoleSpecs) {",
        "    $RoleId = $Spec[0]",
        "    if ($RoleId -in @($IamReceipt.roles_created)) {",
        '      $ExpectedRoleName = "projects/$Project/roles/$RoleId"',
        '      $RoleProbe = Invoke-SilentGcloud { gcloud iam roles list --project $Project --filter="name:$ExpectedRoleName" --format=json }',
        "      $ListedRoles = @(Convert-ProbeJson $RoleProbe 'Recovery rollback custom role lookup failed')",
        "      if ($ListedRoles.Count -eq 0) {",
        "        $RolesAbsent += $RoleId",
        "      } elseif ($ListedRoles.Count -eq 1) {",
        "        $Role = $ListedRoles[0]",
        "        $ActualPermissions = (@($Role.includedPermissions) | Sort-Object) -join ','",
        "        if ($Role.name -cne $ExpectedRoleName -or $ActualPermissions -cne $Spec[2] -or $Role.deleted) { throw 'Recovery custom role drift before rollback' }",
        "        $RolesPresent += $RoleId",
        "      } else { throw 'Recovery custom role state ambiguous before rollback' }",
        "    }",
        "  }",
        "}",
    ]
