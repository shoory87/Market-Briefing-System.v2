from __future__ import annotations

from .dashboard_operations_deployment_models import (
    DashboardOperationsScriptContext,
)
from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)


def build_operations_iam_enable_script(
    context: DashboardOperationsScriptContext,
    header: list[str],
) -> str:
    del context
    permissions = (
        "run.jobs.get",
        "run.jobs.list",
        "run.jobs.run",
        "run.jobs.runWithOverrides",
        "run.jobs.update",
        "run.executions.get",
        "run.executions.list",
        "run.operations.get",
        "cloudscheduler.jobs.get",
        "cloudscheduler.jobs.list",
        "cloudscheduler.jobs.pause",
        "cloudscheduler.jobs.enable",
    )
    lines = [
        "param([switch]$ConfirmIam)",
        *header,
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
        "  [pscustomobject]@{",
        "    Output = $CommandOutput",
        "    ExitCode = $CommandExitCode",
        "  }",
        "}",
        "if (-not $ConfirmIam) { throw 'Explicit -ConfirmIam is required' }",
        "$Permissions = @(",
        *[f"  '{permission}'" for permission in permissions],
        ")",
        "$RoleSpecPath = Join-Path $env:TEMP 'msn-dashboard-role.yaml'",
        "$AuditExpression = \"resource.name.startsWith('projects/_/buckets/$ArtifactBucket/objects/dashboard_audit/')\"",
        '$AuditCondition = "expression=$AuditExpression,title=dashboard-audit-create-only"',
        "$ProjectBindingAdded = $false",
        "$AuditBindingAdded = $false",
        "$ServiceUpdateAttempted = $false",
        "try {",
        "  $RoleSpec = @(",
        "    'title: MarketSignalNote Dashboard Operator'",
        "    'description: Exact runtime control permissions for the private dashboard'",
        "    'stage: GA'",
        "    'includedPermissions:'",
        '  ) + @($Permissions | ForEach-Object { "- $_" })',
        "  $RoleText = ($RoleSpec -join [Environment]::NewLine) + [Environment]::NewLine",
        "  [System.IO.File]::WriteAllText($RoleSpecPath, $RoleText, [System.Text.UTF8Encoding]::new($false))",
        "  $RoleProbe = Invoke-SilentGcloud { gcloud iam roles describe $OperatorRole --project $Project --quiet }",
        "  if ($RoleProbe.ExitCode -eq 0) {",
        "    gcloud iam roles update $OperatorRole --project $Project --file $RoleSpecPath --quiet",
        "  } else {",
        "    gcloud iam roles create $OperatorRole --project $Project --file $RoleSpecPath --quiet",
        "  }",
        "  if ($LASTEXITCODE -ne 0) { throw 'Custom operator role update failed' }",
        "  $ProjectPolicy = gcloud projects get-iam-policy $Project --format=json | ConvertFrom-Json",
        "  if ($LASTEXITCODE -ne 0) { throw 'Project IAM lookup failed' }",
        "  $ProjectBindingPreexisting = @($ProjectPolicy.bindings | Where-Object {",
        '    $_.role -eq $OperatorRoleName -and $_.members -contains "serviceAccount:$RuntimeServiceAccountEmail"',
        "  }).Count -ge 1",
        "  if (-not $ProjectBindingPreexisting) {",
        '    gcloud projects add-iam-policy-binding $Project --member="serviceAccount:$RuntimeServiceAccountEmail" --role=$OperatorRoleName --condition=None --quiet | Out-Null',
        "    if ($LASTEXITCODE -ne 0) { throw 'Operator role binding failed' }",
        "    $ProjectBindingAdded = $true",
        "  }",
        '  $BucketPolicy = gcloud storage buckets get-iam-policy "gs://$ArtifactBucket" --project $Project --format=json | ConvertFrom-Json',
        "  if ($LASTEXITCODE -ne 0) { throw 'Bucket IAM lookup failed' }",
        "  $AuditBindingPreexisting = @($BucketPolicy.bindings | Where-Object {",
        "    $ConditionProperty = $_.PSObject.Properties['condition']",
        "    $ConditionTitle = if ($null -ne $ConditionProperty) { [string]$ConditionProperty.Value.title } else { '' }",
        "    $ConditionExpression = if ($null -ne $ConditionProperty) { [string]$ConditionProperty.Value.expression } else { '' }",
        "    $_.role -eq 'roles/storage.objectCreator' -and",
        '      $_.members -contains "serviceAccount:$RuntimeServiceAccountEmail" -and',
        "      $ConditionTitle -eq 'dashboard-audit-create-only' -and",
        "      $ConditionExpression -eq $AuditExpression",
        "  }).Count -ge 1",
        "  if (-not $AuditBindingPreexisting) {",
        '    gcloud storage buckets add-iam-policy-binding "gs://$ArtifactBucket" --project $Project --member="serviceAccount:$RuntimeServiceAccountEmail" --role=roles/storage.objectCreator --condition="$AuditCondition" --quiet | Out-Null',
        "    if ($LASTEXITCODE -ne 0) { throw 'Create-only audit binding failed' }",
        "    $AuditBindingAdded = $true",
        "  }",
        "  $ServiceUpdateAttempted = $true",
        '  gcloud run services update $Service --project $Project --region $Region --update-env-vars="DASHBOARD_OPERATIONS_ENABLED=true,DASHBOARD_AUDIT_GCS_BUCKET=$ArtifactBucket" --max 1 | Out-Null',
        "  if ($LASTEXITCODE -ne 0) { throw 'Operations enablement failed' }",
        "  Write-Output 'Operations IAM and feature flag update accepted'",
        "} catch {",
        "  $RollbackFailed = $false",
        "  if ($ServiceUpdateAttempted) {",
        "    gcloud run services update $Service --project $Project --region $Region --update-env-vars=DASHBOARD_OPERATIONS_ENABLED=false --remove-env-vars=DASHBOARD_AUDIT_GCS_BUCKET --max 1 | Out-Null",
        "    if ($LASTEXITCODE -ne 0) { $RollbackFailed = $true }",
        "  }",
        "  if ($AuditBindingAdded) {",
        '    gcloud storage buckets remove-iam-policy-binding "gs://$ArtifactBucket" --project $Project --member="serviceAccount:$RuntimeServiceAccountEmail" --role=roles/storage.objectCreator --condition="$AuditCondition" --quiet | Out-Null',
        "    if ($LASTEXITCODE -ne 0) { $RollbackFailed = $true }",
        "  }",
        "  if ($ProjectBindingAdded) {",
        '    gcloud projects remove-iam-policy-binding $Project --member="serviceAccount:$RuntimeServiceAccountEmail" --role=$OperatorRoleName --condition=None --quiet | Out-Null',
        "    if ($LASTEXITCODE -ne 0) { $RollbackFailed = $true }",
        "  }",
        "  if ($RollbackFailed) { throw 'IAM enablement failed and rollback was incomplete' }",
        "  throw",
        "} finally {",
        "  if (Test-Path -LiteralPath $RoleSpecPath) {",
        "    Remove-Item -LiteralPath $RoleSpecPath -Force",
        "  }",
        "}",
        "",
    ]
    return "\n".join(lines)


def build_telegram_recovery_iam_enable_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    """Build the separately confirmed recovery IAM mutation artifact."""
    from .dashboard_telegram_recovery_iam_scripts import (
        build_recovery_iam_enable_script,
    )

    return build_recovery_iam_enable_script(context)


def build_operations_safety_restore_script(
    context: DashboardOperationsScriptContext,
    header: list[str],
) -> str:
    del context
    return "\n".join(
        [
            "param([switch]$ConfirmSafetyRestore)",
            *header,
            (
                "if (-not $ConfirmSafetyRestore) "
                "{ throw 'Explicit -ConfirmSafetyRestore is required' }"
            ),
            "$AuditCondition = \"expression=resource.name.startsWith('projects/_/buckets/$ArtifactBucket/objects/dashboard_audit/'),title=dashboard-audit-create-only\"",
            "gcloud run services update $Service --project $Project --region $Region --update-env-vars=DASHBOARD_OPERATIONS_ENABLED=false --remove-env-vars=DASHBOARD_AUDIT_GCS_BUCKET --max 1 | Out-Null",
            "if ($LASTEXITCODE -ne 0) { throw 'Operations disable failed' }",
            'gcloud storage buckets remove-iam-policy-binding "gs://$ArtifactBucket" --project $Project --member="serviceAccount:$RuntimeServiceAccountEmail" --role=roles/storage.objectCreator --condition="$AuditCondition" --quiet | Out-Null',
            "if ($LASTEXITCODE -ne 0) { throw 'Audit binding removal failed' }",
            'gcloud projects remove-iam-policy-binding $Project --member="serviceAccount:$RuntimeServiceAccountEmail" --role=$OperatorRoleName --condition=None --quiet | Out-Null',
            "if ($LASTEXITCODE -ne 0) { throw 'Operator role removal failed' }",
            "Write-Output 'Dashboard operations disabled and IAM bindings removed'",
            "",
        ]
    )
