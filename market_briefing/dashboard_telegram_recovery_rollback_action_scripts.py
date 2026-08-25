from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)


def rollback_reconciliation_action_lines(
    context: TelegramRecoveryDeploymentContext,
) -> list[str]:
    """Freshly classify and reconcile each owned resource before its turn."""
    return [
        *_activation_action_lines(),
        *_storage_action_lines(),
        *_secret_binding_action_lines(),
        *_role_action_lines(),
        *_deployment_action_lines(context),
        *_secret_reference_action_lines(),
    ]


def _activation_action_lines() -> list[str]:
    return [
        "if ($HasActivation) {",
        "  $FreshInventory = Read-StrictRecoveryEnvironmentInventory",
        "  if ($FreshInventory.SecretRefs.ContainsKey('TELEGRAM_PARTIAL_RECOVERY_ENABLED')) { throw 'Recovery activation representation changed before mutation' }",
        "  $EnabledValue = $null",
        "  if ($FreshInventory.PlainEnv.ContainsKey('TELEGRAM_PARTIAL_RECOVERY_ENABLED')) { $EnabledValue = $FreshInventory.PlainEnv['TELEGRAM_PARTIAL_RECOVERY_ENABLED'] }",
        "  if ($EnabledValue -ceq 'true') {",
        "    gcloud run services update $Service --project $Project --region $Region --update-env-vars=TELEGRAM_PARTIAL_RECOVERY_ENABLED=false --max 1 --quiet | Out-Null",
        "    if ($LASTEXITCODE -ne 0) { throw 'Recovery activation rollback failed' }",
        "  } elseif ($null -ne $EnabledValue -and $EnabledValue -cne 'false') { throw 'Recovery activation changed before mutation' }",
        "  $ActivationReceipt.activation_attempted = $false",
        "  $ActivationReceipt.activation_completed = $false",
        "  $ActivationReceipt.rollback_completed = $true",
        "  Write-AtomicReceipt $ActivationReceiptPath $ActivationReceipt",
        "}",
    ]


def _storage_action_lines() -> list[str]:
    return [
        "if ($HasBindings) {",
        "  foreach ($Spec in $BindingSpecs) {",
        "    if ($Spec[1] -in @($IamReceipt.bindings_added)) {",
        "      Read-StrictRecoveryEnvironmentInventory | Out-Null",
        '      $RoleName = "projects/$Project/roles/$($Spec[0])"',
        '      $FreshBucketProbe = Invoke-SilentGcloud { gcloud storage buckets get-iam-policy "gs://$ArtifactBucket" --project $Project --format=json }',
        "      $FreshBucketIam = Convert-ProbeJson $FreshBucketProbe 'Recovery storage IAM recheck failed'",
        "      $FreshMemberBindings = @($FreshBucketIam.bindings | Where-Object { $_.role -ceq $RoleName -and $RuntimeMember -cin @($_.members) })",
        "      $FreshExact = @($FreshMemberBindings | Where-Object { $_.condition.title -ceq $Spec[1] -and $_.condition.expression -ceq $Spec[2] })",
        "      if ($FreshMemberBindings.Count -eq 0) {",
        "        $IamReceipt.bindings_added = @($IamReceipt.bindings_added | Where-Object { $_ -cne $Spec[1] })",
        "        Write-AtomicReceipt $IamReceiptPath $IamReceipt",
        "      } elseif ($FreshMemberBindings.Count -eq 1 -and $FreshExact.Count -eq 1) {",
        '        $ObservedStoragePrecondition = "$($FreshBucketIam.etag)|$RoleName|$($Spec[1])|$($Spec[2])"',
        '        $Condition = "expression=$($Spec[2]),title=$($Spec[1]),description=Exact Telegram recovery artifact scope"',
        '        gcloud storage buckets remove-iam-policy-binding "gs://$ArtifactBucket" --project $Project --member=$RuntimeMember --role=$RoleName --condition=$Condition --quiet | Out-Null',
        '        if ($LASTEXITCODE -ne 0) { throw "Recovery storage rollback failed after precondition: $ObservedStoragePrecondition" }',
        "        $IamReceipt.bindings_added = @($IamReceipt.bindings_added | Where-Object { $_ -cne $Spec[1] })",
        "        Write-AtomicReceipt $IamReceiptPath $IamReceipt",
        "      } else { throw 'Recovery storage IAM changed before mutation' }",
        "    }",
        "  }",
        "}",
    ]


def _secret_binding_action_lines() -> list[str]:
    return [
        "if ($HasAccessors) {",
        "  foreach ($Spec in $RecoverySecretSpecs) {",
        "    $Secret = $Spec.SecretName",
        "    if ($Secret -in @($SecretReceipt.accessors_added)) {",
        "      Read-StrictRecoveryEnvironmentInventory | Out-Null",
        "      $FreshIamProbe = Invoke-SilentGcloud { gcloud secrets get-iam-policy $Secret --project $Project --format=json }",
        "      $FreshIam = Convert-ProbeJson $FreshIamProbe 'Recovery secret IAM recheck failed'",
        "      $FreshRuntimeBindings = @($FreshIam.bindings | Where-Object { $RuntimeMember -in @($_.members) })",
        "      if ($FreshRuntimeBindings.Count -eq 0) {",
        "        $SecretReceipt.accessors_added = @($SecretReceipt.accessors_added | Where-Object { $_ -cne $Secret })",
        "        Write-AtomicReceipt $SecretReceiptPath $SecretReceipt",
        "      } elseif ($FreshRuntimeBindings.Count -eq 1 -and $FreshRuntimeBindings[0].role -ceq 'roles/secretmanager.secretAccessor') {",
        '        $ObservedSecretPrecondition = "$($FreshIam.etag)|$Secret|$RuntimeMember|roles/secretmanager.secretAccessor"',
        "        gcloud secrets remove-iam-policy-binding $Secret --project $Project --member=$RuntimeMember --role=roles/secretmanager.secretAccessor --condition=None --quiet | Out-Null",
        '        if ($LASTEXITCODE -ne 0) { throw "Recovery secret IAM rollback failed after precondition: $ObservedSecretPrecondition" }',
        "        $SecretReceipt.accessors_added = @($SecretReceipt.accessors_added | Where-Object { $_ -cne $Secret })",
        "        Write-AtomicReceipt $SecretReceiptPath $SecretReceipt",
        "      } else { throw 'Recovery secret IAM changed before mutation' }",
        "    }",
        "  }",
        "}",
        "if ($null -ne $SecretReceipt -and @($SecretReceipt.accessors_added).Count -eq 0 -and @($SecretReceipt.service_refs_added).Count -eq 0 -and $SecretReceipt.preparation_attempted) {",
        "  $SecretReceipt.preparation_attempted = $false",
        "  $SecretReceipt.preparation_completed = $false",
        "  $SecretReceipt.rollback_completed = $true",
        "  Write-AtomicReceipt $SecretReceiptPath $SecretReceipt",
        "}",
    ]


def _role_action_lines() -> list[str]:
    return [
        "if ($HasRoles) {",
        "  foreach ($Spec in $RoleSpecs) {",
        "    $RoleId = $Spec[0]",
        "    if ($RoleId -in @($IamReceipt.roles_created)) {",
        "      Read-StrictRecoveryEnvironmentInventory | Out-Null",
        '      $ExpectedRoleName = "projects/$Project/roles/$RoleId"',
        '      $FreshRoleProbe = Invoke-SilentGcloud { gcloud iam roles list --project $Project --filter="name:$ExpectedRoleName" --format=json }',
        "      $FreshRoles = @(Convert-ProbeJson $FreshRoleProbe 'Recovery custom role recheck failed')",
        "      if ($FreshRoles.Count -eq 0) {",
        "        $IamReceipt.roles_created = @($IamReceipt.roles_created | Where-Object { $_ -cne $RoleId })",
        "        Write-AtomicReceipt $IamReceiptPath $IamReceipt",
        "      } elseif ($FreshRoles.Count -eq 1) {",
        "        $FreshRole = $FreshRoles[0]",
        "        $FreshPermissions = (@($FreshRole.includedPermissions) | Sort-Object) -join ','",
        "        if ($FreshRole.name -cne $ExpectedRoleName -or $FreshPermissions -cne $Spec[2] -or $FreshRole.deleted -or [string]::IsNullOrEmpty([string]$FreshRole.etag)) { throw 'Recovery custom role changed before mutation' }",
        '        $ObservedRolePrecondition = "$($FreshRole.name)|$FreshPermissions|etag=$($FreshRole.etag)|deleted=$($FreshRole.deleted)"',
        "        gcloud iam roles delete $RoleId --project $Project --etag=$($FreshRole.etag) --quiet | Out-Null",
        '        if ($LASTEXITCODE -ne 0) { throw "Recovery custom role rollback failed after precondition: $ObservedRolePrecondition" }',
        "        $IamReceipt.roles_created = @($IamReceipt.roles_created | Where-Object { $_ -cne $RoleId })",
        "        Write-AtomicReceipt $IamReceiptPath $IamReceipt",
        "      } else { throw 'Recovery custom role state ambiguous before mutation' }",
        "    }",
        "  }",
        "}",
    ]


def _deployment_action_lines(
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
        "if ($HasDeployment) {",
        "  $FreshInventory = Read-StrictRecoveryEnvironmentInventory",
        "  $FreshPlainEnv = $FreshInventory.PlainEnv",
        "  $ExpectedFreshEnv = [ordered]@{",
        *expected,
        "  }",
        "  $FreshPresentEnv = @()",
        "  $FreshAbsentEnv = @()",
        "  foreach ($Name in @($DeploymentReceipt.environment_added)) {",
        "    if ($FreshInventory.SecretRefs.ContainsKey($Name)) { throw 'Recovery preparation representation changed before mutation' }",
        "    if ($FreshPlainEnv.ContainsKey($Name)) {",
        "      if ($FreshPlainEnv[$Name] -cne $ExpectedFreshEnv[$Name]) { throw 'Recovery preparation changed before mutation' }",
        "      $FreshPresentEnv += $Name",
        "    } else { $FreshAbsentEnv += $Name }",
        "  }",
        "  if ($FreshAbsentEnv.Count -gt 0) {",
        "    $DeploymentReceipt.environment_added = @($DeploymentReceipt.environment_added | Where-Object { $FreshAbsentEnv -cnotcontains $_ })",
        "    $DeploymentReceipt.deployment_added = @($DeploymentReceipt.environment_added).Count -gt 0",
        "    Write-AtomicReceipt $DeploymentReceiptPath $DeploymentReceipt",
        "  }",
        "  if ($FreshPresentEnv.Count -gt 0) {",
        "    $RemoveEnv = $FreshPresentEnv -join ','",
        "    gcloud run services update $Service --project $Project --region $Region --remove-env-vars=$RemoveEnv --quiet | Out-Null",
        "    if ($LASTEXITCODE -ne 0) { throw 'Recovery preparation rollback failed' }",
        "    $DeploymentReceipt.environment_added = @($DeploymentReceipt.environment_added | Where-Object { $FreshPresentEnv -cnotcontains $_ })",
        "    $DeploymentReceipt.deployment_added = @($DeploymentReceipt.environment_added).Count -gt 0",
        "    Write-AtomicReceipt $DeploymentReceiptPath $DeploymentReceipt",
        "  }",
        "  if (@($DeploymentReceipt.environment_added).Count -eq 0) {",
        "    $DeploymentReceipt.preparation_attempted = $false",
        "    $DeploymentReceipt.preparation_completed = $false",
        "    $DeploymentReceipt.rollback_completed = $true",
        "    $DeploymentReceipt.deployment_added = $false",
        "    Write-AtomicReceipt $DeploymentReceiptPath $DeploymentReceipt",
        "  }",
        "}",
    ]


def _secret_reference_action_lines() -> list[str]:
    return [
        "if ($HasServiceRefs) {",
        "  $FreshInventory = Read-StrictRecoveryEnvironmentInventory",
        "  $FreshSecretRefs = $FreshInventory.SecretRefs",
        "  $FreshPresentRefs = @()",
        "  $FreshAbsentRefs = @()",
        "  foreach ($Spec in $RecoverySecretSpecs) {",
        "    if ($Spec.EnvName -in @($SecretReceipt.service_refs_added)) {",
        "      if ($FreshInventory.PlainEnv.ContainsKey($Spec.EnvName)) { throw 'Recovery secret representation changed before mutation' }",
        "      if ($FreshSecretRefs.ContainsKey($Spec.EnvName)) {",
        "        if ($FreshSecretRefs[$Spec.EnvName] -cne $Spec.SecretName) { throw 'Recovery secret reference changed before mutation' }",
        "        $FreshPresentRefs += $Spec.EnvName",
        "      } else { $FreshAbsentRefs += $Spec.EnvName }",
        "    }",
        "  }",
        "  if ($FreshAbsentRefs.Count -gt 0) {",
        "    $SecretReceipt.service_refs_added = @($SecretReceipt.service_refs_added | Where-Object { $FreshAbsentRefs -cnotcontains $_ })",
        "    Write-AtomicReceipt $SecretReceiptPath $SecretReceipt",
        "  }",
        "  if ($FreshPresentRefs.Count -gt 0) {",
        "    $RemoveSecrets = $FreshPresentRefs -join ','",
        '    $ObservedSecretRefPrecondition = "$Service|secretRefs=$RemoveSecrets"',
        "    gcloud run services update $Service --project $Project --region $Region --remove-secrets=$RemoveSecrets --quiet | Out-Null",
        '    if ($LASTEXITCODE -ne 0) { throw "Recovery secret reference rollback failed after precondition: $ObservedSecretRefPrecondition" }',
        "    $SecretReceipt.service_refs_added = @($SecretReceipt.service_refs_added | Where-Object { $FreshPresentRefs -cnotcontains $_ })",
        "    Write-AtomicReceipt $SecretReceiptPath $SecretReceipt",
        "  }",
        "}",
        "if ($null -ne $SecretReceipt -and @($SecretReceipt.accessors_added).Count -eq 0 -and @($SecretReceipt.service_refs_added).Count -eq 0 -and $SecretReceipt.preparation_attempted) {",
        "  $SecretReceipt.preparation_attempted = $false",
        "  $SecretReceipt.preparation_completed = $false",
        "  $SecretReceipt.rollback_completed = $true",
        "  Write-AtomicReceipt $SecretReceiptPath $SecretReceipt",
        "}",
    ]
