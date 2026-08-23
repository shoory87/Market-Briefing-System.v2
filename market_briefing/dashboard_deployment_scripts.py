from __future__ import annotations

from dataclasses import dataclass

from .dashboard_deployment_iap_script import (
    build_dashboard_iap_access_script,
    build_dashboard_iap_revoke_script,
)
from .dashboard_deployment_identity_scripts import (
    runtime_identity_guard_lines,
)


@dataclass(frozen=True, slots=True)
class DashboardDeploymentScriptContext:
    project_id: str
    region: str
    image: str
    build_image: str
    service_name: str
    runtime_service_account: str
    artifact_bucket: str


@dataclass(frozen=True, slots=True)
class DashboardDeploymentScripts:
    precheck: str
    build: str
    deploy_read_only: str
    iap_access: str
    iap_revoke: str
    verify: str
    safety_restore: str


def build_dashboard_deployment_scripts(
    context: DashboardDeploymentScriptContext,
) -> DashboardDeploymentScripts:
    from .dashboard_deployment_verify_script import build_dashboard_verify_script

    return DashboardDeploymentScripts(
        precheck=_precheck_script(context),
        build=_build_script(context),
        deploy_read_only=_deploy_script(context),
        iap_access=build_dashboard_iap_access_script(
            _header("Dashboard single-admin IAP access", context)
        ),
        iap_revoke=build_dashboard_iap_revoke_script(
            _header("Dashboard single-admin IAP revoke", context)
        ),
        verify=build_dashboard_verify_script(context),
        safety_restore=_safety_restore_script(context),
    )


def _header(title: str, context: DashboardDeploymentScriptContext) -> list[str]:
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"# {title}",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        f"$Image = '{context.image}'",
        f"$BuildImage = '{context.build_image}'",
        f"$Service = '{context.service_name}'",
        f"$RuntimeServiceAccount = '{context.runtime_service_account}'",
        f"$ArtifactBucket = '{context.artifact_bucket}'",
        (
            "$RuntimeServiceAccountEmail = "
            '"$RuntimeServiceAccount@$Project.iam.gserviceaccount.com"'
        ),
        "",
    ]


def _precheck_script(context: DashboardDeploymentScriptContext) -> str:
    lines = _header("Dashboard read-only deployment precheck", context)
    lines.extend(
        [
            "$ActiveProject = gcloud config get-value project 2>$null",
            "if ($LASTEXITCODE -ne 0) { throw 'Active project lookup failed' }",
            "if ($ActiveProject.Trim() -ne $Project) { throw 'Active project mismatch' }",
            (
                "gcloud artifacts repositories describe market-briefing "
                "--location $Region --project $Project --quiet | Out-Null"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Artifact Registry precheck failed' }",
            (
                "gcloud storage buckets describe \"gs://$ArtifactBucket\" "
                "--project $Project --quiet | Out-Null"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Artifact bucket precheck failed' }",
            (
                "$EnabledApis = gcloud services list --enabled --project $Project "
                "--format='value(config.name)'"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Enabled API lookup failed' }",
            "$RequiredApis = @(",
            "  'artifactregistry.googleapis.com'",
            "  'cloudbuild.googleapis.com'",
            "  'run.googleapis.com'",
            "  'iap.googleapis.com'",
            ")",
            "foreach ($Api in $RequiredApis) {",
            "  if ($EnabledApis -contains $Api) {",
            "    Write-Output \"READY API: $Api\"",
            "  } else {",
            "    Write-Output \"PENDING API: $Api (approved deploy can enable it)\"",
            "  }",
            "}",
            "$ProjectInfo = gcloud projects describe $Project --format=json | ConvertFrom-Json",
            "if ($LASTEXITCODE -ne 0) { throw 'Project metadata lookup failed' }",
            "$ParentProperty = $ProjectInfo.PSObject.Properties['parent']",
            "$ParentType = if ($null -eq $ParentProperty) { 'none' } else {",
            "  [string]$ParentProperty.Value.type",
            "}",
            "Write-Output \"Project parent type: $ParentType\"",
            "Write-Output 'PASS: project, registry, and artifact bucket are readable'",
            "",
        ]
    )
    return "\n".join(lines)


def _build_script(context: DashboardDeploymentScriptContext) -> str:
    lines = ["param([switch]$ConfirmBuild)", *_header("Dashboard image build", context)]
    lines.extend(
        [
            "if (-not $ConfirmBuild) { throw 'Use -ConfirmBuild after explicit approval' }",
            "gcloud builds submit --project $Project --tag $BuildImage .",
            "if ($LASTEXITCODE -ne 0) { throw 'Dashboard image build failed' }",
            "Write-Output 'Dashboard image build completed'",
            "",
        ]
    )
    return "\n".join(lines)


def _deploy_script(context: DashboardDeploymentScriptContext) -> str:
    lines = [
        "param([switch]$ConfirmDeploy)",
        *_header("Dashboard read-only Cloud Run deployment", context),
    ]
    lines.extend(
        [
            "if (-not $ConfirmDeploy) { throw 'Use -ConfirmDeploy after explicit approval' }",
            (
                "$ExistingServices = @(gcloud run services list --project $Project "
                "--region $Region --format='value(metadata.name)')"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Dashboard service inventory failed' }",
            (
                "if ($ExistingServices -contains $Service) { "
                "throw 'Dashboard service already exists; use a separate update plan' }"
            ),
            "gcloud services enable run.googleapis.com iap.googleapis.com --project $Project",
            "if ($LASTEXITCODE -ne 0) { throw 'Required API enablement failed' }",
            (
                "$RuntimeServiceAccounts = @(gcloud iam service-accounts list "
                "--project $Project --format='value(email)')"
            ),
            (
                "if ($LASTEXITCODE -ne 0) { "
                "throw 'Dashboard service account inventory failed' }"
            ),
            "if ($RuntimeServiceAccounts -notcontains $RuntimeServiceAccountEmail) {",
            (
                "  gcloud iam service-accounts create $RuntimeServiceAccount "
                "--project $Project --display-name='MarketSignalNote Dashboard'"
            ),
            "  if ($LASTEXITCODE -ne 0) { throw 'Dashboard service account creation failed' }",
            "}",
        ]
    )
    lines.extend(runtime_identity_guard_lines())
    lines.extend(
        [
            (
                "gcloud storage buckets add-iam-policy-binding \"gs://$ArtifactBucket\" "
                "--project $Project --member=\"serviceAccount:$RuntimeServiceAccountEmail\" "
                "--role=roles/storage.objectViewer --quiet"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Read-only artifact IAM grant failed' }",
            "$ProjectNumber = gcloud projects describe $Project --format='value(projectNumber)'",
            "if ($LASTEXITCODE -ne 0) { throw 'Project number lookup failed' }",
            "gcloud run deploy $Service `",
            "  --project $Project `",
            "  --region $Region `",
            "  --image $Image `",
            "  --service-account $RuntimeServiceAccountEmail `",
            "  --no-allow-unauthenticated `",
            "  --iap `",
            "  --port 8080 `",
            "  --command=python `",
            (
                '  --args="-m,uvicorn,market_briefing.dashboard_app:'
                "create_default_dashboard_app,--factory,--no-server-header,"
                '--host,0.0.0.0,--port,8080" `'
            ),
            (
                '  --set-env-vars="APP_ENV=cloud,DASHBOARD_ACTIONS_ENABLED=false,'
                "DASHBOARD_GCS_BUCKET=$ArtifactBucket,DASHBOARD_GCS_PREFIX=scheduled_outputs,"
                "GCP_PROJECT_ID=$Project,GCP_REGION=$Region,DASHBOARD_IAP_AUDIENCE="
                '/projects/$ProjectNumber/locations/$Region/services/$Service" `'
            ),
            "  --cpu 1 --memory 512Mi --min 0 --max 1 --concurrency 20 --timeout 30",
            "if ($LASTEXITCODE -ne 0) { throw 'Dashboard Cloud Run deployment failed' }",
            (
                "gcloud run services add-iam-policy-binding $Service --project $Project "
                "--region $Region --member=\"serviceAccount:service-$ProjectNumber@"
                "gcp-sa-iap.iam.gserviceaccount.com\" --role=roles/run.invoker --quiet"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'IAP invoker grant failed' }",
            "Write-Output 'Dashboard read-only service deployed; user access is still closed'",
            "",
        ]
    )
    return "\n".join(lines)


def _safety_restore_script(context: DashboardDeploymentScriptContext) -> str:
    lines = [
        "param([switch]$ConfirmSafetyRestore)",
        *_header("Dashboard safety restore", context),
    ]
    lines.extend(
        [
            (
                "if (-not $ConfirmSafetyRestore) { "
                "throw 'Use -ConfirmSafetyRestore after explicit approval' }"
            ),
            (
                "gcloud run services update $Service --project $Project --region $Region "
                "--iap --update-env-vars=DASHBOARD_ACTIONS_ENABLED=false "
                "--no-allow-unauthenticated"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Dashboard safety restore failed' }",
            "Write-Output 'Dashboard actions disabled and public access remains blocked'",
            "",
        ]
    )
    return "\n".join(lines)
