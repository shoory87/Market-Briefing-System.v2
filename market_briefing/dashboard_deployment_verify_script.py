from __future__ import annotations

from .dashboard_deployment_identity_scripts import (
    runtime_identity_guard_lines,
)
from .dashboard_deployment_iap_verify_script import iap_access_guard_lines
from .dashboard_deployment_scripts import DashboardDeploymentScriptContext


def build_dashboard_verify_script(
    context: DashboardDeploymentScriptContext,
) -> str:
    lines = _header(context)
    lines.extend(
        [
            (
                "$ReportPath = Join-Path $PSScriptRoot "
                "'dashboard_deployment_report.json'"
            ),
            "$VerificationStartedAt = (Get-Date).ToUniversalTime().ToString('o')",
            "$PendingReport = [ordered]@{",
            "  schema_version = 'dashboard_deployment_report.v1'",
            "  phase = 'phase16_dashboard_read_only_deployment'",
            "  status = 'VERIFYING'",
            "  verified_at_utc = $null",
            "  verification_started_at_utc = $VerificationStartedAt",
            "  gcp_mutation_performed = $false",
            "  telegram_api_execution = $false",
            "}",
            "$PendingJson = $PendingReport | ConvertTo-Json -Depth 4",
            (
                "[System.IO.File]::WriteAllText("
                "$ReportPath, $PendingJson, "
                "[System.Text.UTF8Encoding]::new($false))"
            ),
            (
                "$Json = gcloud run services describe $Service --project $Project "
                "--region $Region --format=json | ConvertFrom-Json"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Dashboard service JSON lookup failed' }",
            (
                "$IapEnabledAnnotation = "
                "$Json.metadata.annotations.PSObject.Properties"
                "['run.googleapis.com/iap-enabled']"
            ),
            (
                "if ($null -eq $IapEnabledAnnotation -or "
                "[string]$IapEnabledAnnotation.Value -ne 'true') { "
                "throw 'IAP is not enabled' }"
            ),
            "$Container = $Json.spec.template.spec.containers[0]",
            "if ($Container.image -ne $Image) { throw 'Dashboard image mismatch' }",
            (
                "if ([string]$Json.spec.template.spec.serviceAccountName "
                "-ne $RuntimeServiceAccountEmail) { "
                "throw 'Dashboard runtime service account mismatch' }"
            ),
            (
                "$Ready = @($Json.status.conditions | "
                "Where-Object { $_.type -eq 'Ready' })"
            ),
            (
                "if ($Ready.Count -ne 1 -or [string]$Ready[0].status -ne 'True') { "
                "throw 'Dashboard revision is not ready' }"
            ),
            "$Env = @{}",
            "foreach ($Item in $Container.env) {",
            (
                "  $ValueFromProperty = "
                "$Item.PSObject.Properties['valueFrom']"
            ),
            (
                "  $ValueSourceProperty = "
                "$Item.PSObject.Properties['valueSource']"
            ),
            (
                "  if (($null -ne $ValueFromProperty -and "
                "$null -ne $ValueFromProperty.Value) -or "
                "($null -ne $ValueSourceProperty -and "
                "$null -ne $ValueSourceProperty.Value)) { "
                "throw 'Dashboard must not use Secret-backed environment variables' }"
            ),
            "  $ValueProperty = $Item.PSObject.Properties['value']",
            (
                "  if ($null -ne $ValueProperty) { "
                "$Env[$Item.name] = [string]$ValueProperty.Value }"
            ),
            "}",
            (
                "if ($Env['DASHBOARD_ACTIONS_ENABLED'] -ne 'false') { "
                "throw 'Dashboard actions must remain disabled' }"
            ),
            "if ($Env['APP_ENV'] -ne 'cloud') { throw 'APP_ENV guard failed' }",
            (
                "if ($Env['DASHBOARD_GCS_BUCKET'] -ne $ArtifactBucket) { "
                "throw 'Dashboard artifact bucket mismatch' }"
            ),
            (
                "if ($Env['DASHBOARD_GCS_PREFIX'] -ne 'scheduled_outputs') { "
                "throw 'Dashboard artifact prefix mismatch' }"
            ),
            (
                "if ($Env['GCP_PROJECT_ID'] -ne $Project) { "
                "throw 'Dashboard project id mismatch' }"
            ),
            (
                "$ForbiddenEnv = @($Container.env | Where-Object { "
                "$_.name -match '(?i)(SECRET|TOKEN|API_KEY|TELEGRAM)' })"
            ),
            (
                "if ($ForbiddenEnv.Count -gt 0) { "
                "throw 'Dashboard contains forbidden secret-like environment variables' }"
            ),
            (
                "$ServicePolicy = gcloud run services get-iam-policy $Service "
                "--project $Project --region $Region --format=json | ConvertFrom-Json"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Dashboard service IAM lookup failed' }",
            (
                "$PublicMembers = @($ServicePolicy.bindings | ForEach-Object { "
                "$_.members } | Where-Object { "
                "$_ -in @('allUsers', 'allAuthenticatedUsers') })"
            ),
            (
                "if ($PublicMembers.Count -gt 0) { "
                "throw 'Dashboard service has a public IAM principal' }"
            ),
            "$ProjectNumber = gcloud projects describe $Project --format='value(projectNumber)'",
            "if ($LASTEXITCODE -ne 0) { throw 'Project number lookup failed' }",
            (
                "$IapMember = "
                "\"serviceAccount:service-$ProjectNumber@gcp-sa-iap.iam.gserviceaccount.com\""
            ),
            (
                "$InvokerMembers = @($ServicePolicy.bindings | Where-Object { "
                "$_.role -eq 'roles/run.invoker' } | ForEach-Object { "
                "$_.members } | Sort-Object -Unique)"
            ),
            (
                "if ($InvokerMembers.Count -ne 1 -or "
                "$InvokerMembers -notcontains $IapMember) { "
                "throw 'Cloud Run invoker access must be limited to IAP service agent' }"
            ),
            (
                "$BucketPolicy = gcloud storage buckets get-iam-policy "
                "\"gs://$ArtifactBucket\" --project $Project "
                "--format=json | ConvertFrom-Json"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Artifact bucket IAM lookup failed' }",
            "$RuntimeMember = \"serviceAccount:$RuntimeServiceAccountEmail\"",
            (
                "$ViewerBinding = @($BucketPolicy.bindings | Where-Object { "
                "$_.role -eq 'roles/storage.objectViewer' -and "
                "$_.members -contains $RuntimeMember })"
            ),
            (
                "if ($ViewerBinding.Count -ne 1) { "
                "throw 'Read-only artifact bucket binding is missing' }"
            ),
            (
                "$WriteRoles = @('roles/storage.admin', 'roles/storage.objectAdmin', "
                "'roles/storage.objectCreator', 'roles/storage.legacyBucketOwner', "
                "'roles/storage.legacyObjectOwner')"
            ),
            (
                "$WriteBinding = @($BucketPolicy.bindings | Where-Object { "
                "$_.role -in $WriteRoles -and $_.members -contains $RuntimeMember })"
            ),
            (
                "if ($WriteBinding.Count -gt 0) { "
                "throw 'Unexpected write-capable artifact bucket role' }"
            ),
        ]
    )
    lines.extend(iap_access_guard_lines())
    lines.extend(runtime_identity_guard_lines()[1:])
    lines.extend(
        [
            "$Report = [ordered]@{",
            "  schema_version = 'dashboard_deployment_report.v1'",
            "  phase = 'phase16_dashboard_read_only_deployment'",
            "  status = 'PASS'",
            "  verified_at_utc = (Get-Date).ToUniversalTime().ToString('o')",
            "  verification_started_at_utc = $VerificationStartedAt",
            "  project_id = $Project",
            "  region = $Region",
            "  service_name = $Service",
            "  image = $Image",
            "  runtime_service_account = $RuntimeServiceAccountEmail",
            "  artifact_bucket = $ArtifactBucket",
            "  iap_enabled = $true",
            "  public_access = $false",
            "  single_admin_iap_access = $true",
            "  iap_authorized_user_count = 1",
            "  custom_oauth_required = $AdminIsExternal",
            "  custom_oauth_configured = $CustomOauthClientConfigured",
            "  run_invoker_member_count = 1",
            "  actions_enabled = $false",
            "  gcs_access = 'read_only'",
            "  gcp_mutation_performed = $false",
            "  telegram_api_execution = $false",
            "}",
            "$ReportJson = $Report | ConvertTo-Json -Depth 4",
            (
                "[System.IO.File]::WriteAllText("
                "$ReportPath, $ReportJson, "
                "[System.Text.UTF8Encoding]::new($false))"
            ),
            "Write-Output 'PASS: Dashboard service is IAP-protected and read-only'",
            "Write-Output \"Verification report: $ReportPath\"",
            "",
        ]
    )
    return "\n".join(lines)


def _header(context: DashboardDeploymentScriptContext) -> list[str]:
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        "# Dashboard read-only deployment verification",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        f"$Image = '{context.image}'",
        f"$Service = '{context.service_name}'",
        f"$RuntimeServiceAccount = '{context.runtime_service_account}'",
        f"$ArtifactBucket = '{context.artifact_bucket}'",
        (
            "$RuntimeServiceAccountEmail = "
            '"$RuntimeServiceAccount@$Project.iam.gserviceaccount.com"'
        ),
        "",
    ]
