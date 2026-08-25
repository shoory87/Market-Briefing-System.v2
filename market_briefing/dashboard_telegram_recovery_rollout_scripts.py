from __future__ import annotations

from .dashboard_telegram_recovery_binding_classifier import (
    recovery_binding_classifier_lines,
)
from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_receipt_scripts import (
    recovery_plan_fingerprint,
    strict_receipt_support_lines,
)
from .dashboard_telegram_recovery_service_receipt_scripts import (
    load_activation_receipt_lines,
)
from .dashboard_deployment_identity_scripts import (
    telegram_recovery_secret_reference_lines,
)
from .dashboard_telegram_recovery_script_support import (
    recovery_script_header,
    silent_gcloud_lines,
)


def build_recovery_pre_enable_verify_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    """Build strict disabled-state verification and its activation receipt."""
    fingerprint = recovery_plan_fingerprint(context)
    expected_environment = _expected_environment(context, enabled=False)
    lines = [
        "param([switch]$CheckOnly,[string]$ExpectedReceiptSha256 = '')",
        *recovery_script_header(
            "Telegram recovery strict pre-enable verification", context
        ),
        *silent_gcloud_lines(),
        f"$PlanFingerprint = '{fingerprint}'",
        "$ReceiptPath = Join-Path $PSScriptRoot 'telegram_recovery_pre_enable_receipt.json'",
        "if ($CheckOnly) {",
        "  if (-not (Test-Path -LiteralPath $ReceiptPath)) { throw 'Canonical pre-enable receipt is required' }",
        "  $InitialReceiptBytes = [System.IO.File]::ReadAllBytes($ReceiptPath)",
        "  $InitialReceiptSha = [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($InitialReceiptBytes)).ToLowerInvariant()",
        "  if ($InitialReceiptSha -cne $ExpectedReceiptSha256) { throw 'Pre-enable receipt fingerprint mismatch' }",
        "}",
        "if (-not $CheckOnly -and (Test-Path -LiteralPath $ReceiptPath)) { Remove-Item -LiteralPath $ReceiptPath -Force }",
        "$RoutePath = Join-Path $PSScriptRoot 'telegram_recovery_route_boundary_pre_enable.json'",
        "if (-not (Test-Path -LiteralPath $RoutePath)) { throw 'Canonical pre-enable route boundary artifact is required' }",
        "$RouteBytes = [System.IO.File]::ReadAllBytes($RoutePath)",
        "$Route = [System.Text.Encoding]::UTF8.GetString($RouteBytes) | ConvertFrom-Json",
        "if ($Route.schema_version -cne 'telegram_recovery_route_boundary.v1' -or $Route.plan_fingerprint -cne $PlanFingerprint -or $Route.stage -cne 'PRE_ENABLE' -or $Route.unauthenticated_status -notin @(401,403) -or $Route.disabled_authenticated_status -ne 503 -or $Route.authenticated_routes_executable) { throw 'Pre-enable route boundary verification failed' }",
        "$ServiceProbe = Invoke-SilentGcloud { gcloud run services describe $Service --project $Project --region $Region --format=json }",
        "$ServiceState = Convert-ProbeJson $ServiceProbe 'Recovery service lookup failed'",
        '$BucketProbe = Invoke-SilentGcloud { gcloud storage buckets get-iam-policy "gs://$ArtifactBucket" --project $Project --format=json }',
        "$BucketIam = Convert-ProbeJson $BucketProbe 'Recovery bucket IAM lookup failed'",
        "$ExpectedRoles = [ordered]@{",
        "  'marketBriefing.telegramRecoveryState' = 'storage.objects.create,storage.objects.get,storage.objects.update'",
        "  'marketBriefing.telegramRecoveryAuditCreate' = 'storage.objects.create'",
        "  'marketBriefing.telegramRecoveryAuditRead' = 'storage.objects.get'",
        "  'marketBriefing.telegramRecoveryEvidence' = 'storage.objects.create,storage.objects.get'",
        "  'marketBriefing.telegramAuditRepair' = 'storage.objects.create,storage.objects.get'",
        "}",
        "$RolesExact = $true",
        "foreach ($RoleId in $ExpectedRoles.Keys) {",
        "  $Probe = Invoke-SilentGcloud { gcloud iam roles describe $RoleId --project $Project --format=json }",
        "  if ($Probe.ExitCode -ne 0) { $RolesExact = $false; continue }",
        '  $Role = ($Probe.Output -join "`n") | ConvertFrom-Json',
        "  if ((@($Role.includedPermissions) | Sort-Object) -join ',' -cne $ExpectedRoles[$RoleId] -or $Role.deleted) { $RolesExact = $false }",
        "}",
        *recovery_binding_classifier_lines(context),
        *telegram_recovery_secret_reference_lines(context),
        "$SecretAccessExact = $true",
        "foreach ($SecretSpec in $RecoverySecretSpecs) {",
        "  $SecretProbe = Invoke-SilentGcloud { gcloud secrets get-iam-policy $SecretSpec.SecretName --project $Project --format=json }",
        "  if ($SecretProbe.ExitCode -ne 0) { $SecretAccessExact = $false; continue }",
        '  $SecretIam = ($SecretProbe.Output -join "`n") | ConvertFrom-Json',
        "  $RuntimeBindings = @($SecretIam.bindings | Where-Object { $RuntimeMember -cin @($_.members) })",
        "  if ($RuntimeBindings.Count -ne 1 -or $RuntimeBindings[0].role -cne 'roles/secretmanager.secretAccessor') { $SecretAccessExact = $false }",
        "}",
        "$ExpectedEnv = [ordered]@{",
        *expected_environment,
        "}",
        "$PlainEnv = @{}",
        "foreach ($Item in @($ServiceState.spec.template.spec.containers[0].env)) {",
        "  $Value = $Item.PSObject.Properties['value']",
        "  if ($null -ne $Value) { $PlainEnv[[string]$Item.name] = [string]$Value.Value }",
        "}",
        "$RecoveryNames = @($PlainEnv.Keys | Where-Object { $_ -clike 'TELEGRAM_PARTIAL_RECOVERY_*' })",
        "$EnvironmentExact = $RecoveryNames.Count -eq $ExpectedEnv.Count -and @($ExpectedEnv.Keys | Where-Object { -not $PlainEnv.ContainsKey($_) -or $PlainEnv[$_] -cne $ExpectedEnv[$_] }).Count -eq 0",
        "$ProjectNumberProbe = Invoke-SilentGcloud { gcloud projects describe $Project --format='value(projectNumber)' }",
        "if ($ProjectNumberProbe.ExitCode -ne 0) { throw 'Project number lookup failed' }",
        "$ProjectNumber = ($ProjectNumberProbe.Output -join '').Trim()",
        "$ServiceIamProbe = Invoke-SilentGcloud { gcloud run services get-iam-policy $Service --project $Project --region $Region --format=json }",
        "$ServiceIam = Convert-ProbeJson $ServiceIamProbe 'Service IAM lookup failed'",
        '$IapMember = "serviceAccount:service-$ProjectNumber@gcp-sa-iap.iam.gserviceaccount.com"',
        "$InvokerMembers = @($ServiceIam.bindings | Where-Object { $_.role -ceq 'roles/run.invoker' } | ForEach-Object { $_.members } | Sort-Object -Unique)",
        "$IapOnlyInvoker = $InvokerMembers.Count -eq 1 -and $InvokerMembers[0] -ceq $IapMember",
        "if (-not $RolesExact -or -not $BindingsExact -or -not $RecoverySecretRefsExact -or -not $SecretAccessExact -or -not $EnvironmentExact -or -not $IapOnlyInvoker) { throw 'Strict recovery prerequisites failed' }",
        "$RouteSha = [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($RouteBytes)).ToLowerInvariant()",
        "$Receipt = [ordered]@{ schema_version='dashboard_telegram_recovery_pre_enable_receipt.v2'; plan_fingerprint=$PlanFingerprint; project_id=$Project; region=$Region; service_name=$Service; stage='PRE_ENABLE'; configuration_classification='EXACT_COMPLETE_DISABLED'; storage_roles_exact=$true; storage_bindings_exact=$true; storage_binding_inventory=@($RecoveryBindingInventory | Sort-Object); storage_binding_inventory_sha256=$RecoveryBindingInventorySha256; secret_references_exact=$true; secret_access_exact=$true; iap_only_invoker=$true; route_boundary_sha256=$RouteSha }",
        "$Canonical = ($Receipt | ConvertTo-Json -Compress) + [Environment]::NewLine",
        "$CanonicalBytes = [System.Text.UTF8Encoding]::new($false).GetBytes($Canonical)",
        "$CanonicalSha = [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($CanonicalBytes)).ToLowerInvariant()",
        "if ($CheckOnly) {",
        "  if (-not (Test-Path -LiteralPath $ReceiptPath)) { throw 'Canonical pre-enable receipt is required' }",
        "  $Existing = [System.IO.File]::ReadAllBytes($ReceiptPath)",
        "  $ExistingSha = [Convert]::ToHexString([System.Security.Cryptography.SHA256]::HashData($Existing)).ToLowerInvariant()",
        "  if ($ExistingSha -cne $CanonicalSha -or $ExpectedReceiptSha256 -cne $CanonicalSha) { throw 'Pre-enable receipt bytes or state drifted' }",
        "} else { [System.IO.File]::WriteAllBytes($ReceiptPath,$CanonicalBytes) }",
        'Write-Output "pre_enable_receipt_sha256=$CanonicalSha"',
        "",
    ]
    return "\n".join(lines)


def build_recovery_activation_script(context: TelegramRecoveryDeploymentContext) -> str:
    """Build separately confirmed activation bound to the canonical receipt."""
    lines = [
        "param([switch]$ConfirmRecoveryActivation,[Parameter(Mandatory=$true)][string]$PreEnableReceiptSha256)",
        *recovery_script_header("Telegram recovery activation", context),
        "if (-not $ConfirmRecoveryActivation) { throw 'Explicit -ConfirmRecoveryActivation is required' }",
        "if ($PreEnableReceiptSha256 -cnotmatch '^[0-9a-f]{64}$') { throw 'Exact pre-enable receipt fingerprint is required' }",
        *strict_receipt_support_lines(),
        *load_activation_receipt_lines(context, required=True),
        "function Read-StrictPreEnableReceipt {",
        "  & (Join-Path $PSScriptRoot 'gcloud_18_telegram_recovery_pre_enable_verify.dry_run.ps1') -CheckOnly -ExpectedReceiptSha256 $PreEnableReceiptSha256",
        "  if ($LASTEXITCODE -ne 0) { throw 'Pre-enable receipt verification failed' }",
        "}",
        "Read-StrictPreEnableReceipt",
        "if ($ActivationReceipt.activation_completed) { throw 'Recovery is already activated' }",
        "$ActivationReceipt.pre_enable_false_verified = $true",
        "$ActivationReceipt.activation_attempted = $true",
        "$ActivationReceipt.activation_completed = $false",
        "$ActivationReceipt.rollback_completed = $false",
        "Write-AtomicReceipt $ActivationReceiptPath $ActivationReceipt",
        "gcloud run services update $Service --project $Project --region $Region --update-env-vars=TELEGRAM_PARTIAL_RECOVERY_ENABLED=true --max 1 --quiet | Out-Null",
        "if ($LASTEXITCODE -ne 0) { throw 'Recovery activation failed' }",
        "$ActivationReceipt.activation_completed = $true",
        "Write-AtomicReceipt $ActivationReceiptPath $ActivationReceipt",
        "Write-Output 'Recovery activation accepted; post-enable verification is still required'",
        "",
    ]
    return "\n".join(lines)


def build_recovery_post_enable_verify_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    """Build post-enable route and exact enabled-state verification."""
    fingerprint = recovery_plan_fingerprint(context)
    return "\n".join(
        [
            *recovery_script_header(
                "Telegram recovery post-enable verification", context
            ),
            *silent_gcloud_lines(),
            f"$PlanFingerprint = '{fingerprint}'",
            "$RoutePath = Join-Path $PSScriptRoot 'telegram_recovery_route_boundary_post_enable.json'",
            "if (-not (Test-Path -LiteralPath $RoutePath)) { throw 'Canonical post-enable route boundary artifact is required' }",
            "$Route = [System.IO.File]::ReadAllText($RoutePath,[System.Text.Encoding]::UTF8) | ConvertFrom-Json",
            "if ($Route.schema_version -cne 'telegram_recovery_route_boundary.v1' -or $Route.plan_fingerprint -cne $PlanFingerprint -or $Route.stage -cne 'POST_ENABLE' -or $Route.unauthenticated_status -notin @(401,403) -or -not $Route.authenticated_routes_executable) { throw 'Post-enable route boundary verification failed' }",
            "& (Join-Path $PSScriptRoot 'gcloud_18_telegram_recovery_verify.dry_run.ps1')",
            "if ($LASTEXITCODE -ne 0) { throw 'Core post-enable verification failed' }",
            "$ServiceProbe = Invoke-SilentGcloud { gcloud run services describe $Service --project $Project --region $Region --format=json }",
            "$ServiceState = Convert-ProbeJson $ServiceProbe 'Recovery service lookup failed'",
            "$Enabled = @($ServiceState.spec.template.spec.containers[0].env | Where-Object { $_.name -ceq 'TELEGRAM_PARTIAL_RECOVERY_ENABLED' -and $_.value -ceq 'true' }).Count -eq 1",
            "if (-not $Enabled) { throw 'Recovery feature is not exactly enabled' }",
            "Write-Output 'PASS: POST_ENABLE recovery and route boundary verification'",
            "",
        ]
    )


def _expected_environment(
    context: TelegramRecoveryDeploymentContext, *, enabled: bool
) -> list[str]:
    value = "true" if enabled else "false"
    lines = [
        f"  TELEGRAM_PARTIAL_RECOVERY_ENABLED = '{value}'",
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
