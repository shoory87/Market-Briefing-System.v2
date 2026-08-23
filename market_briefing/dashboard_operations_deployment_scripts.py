from __future__ import annotations

from .dashboard_operations_deployment_models import (
    DashboardOperationsScriptContext,
    DashboardOperationsScripts,
)
from .dashboard_operations_iam_scripts import (
    build_operations_iam_enable_script,
    build_operations_safety_restore_script,
)


def build_operations_scripts(
    context: DashboardOperationsScriptContext,
) -> DashboardOperationsScripts:
    from .dashboard_operations_verify_script import (
        build_operations_verify_script,
    )

    return DashboardOperationsScripts(
        precheck=_precheck(context),
        build=_build(context),
        image_update=_image_update(context),
        iam_enable=build_operations_iam_enable_script(
            context,
            _header("Phase 18 IAM and operations enablement", context),
        ),
        verify=build_operations_verify_script(
            _header("Phase 18 strict read-only verification", context)
        ),
        safety_restore=build_operations_safety_restore_script(
            context,
            _header("Phase 18 operations safety restore", context),
        ),
    )


def _header(title: str, context: DashboardOperationsScriptContext) -> list[str]:
    return [
        "$ErrorActionPreference = 'Stop'",
        "Set-StrictMode -Version Latest",
        f"# {title}",
        f"$Project = '{context.project_id}'",
        f"$Region = '{context.region}'",
        f"$Service = '{context.service_name}'",
        f"$RuntimeServiceAccount = '{context.runtime_service_account}'",
        f"$ArtifactBucket = '{context.artifact_bucket}'",
        f"$BuildImage = '{context.build_image}'",
        (
            "$RuntimeServiceAccountEmail = "
            '"$RuntimeServiceAccount@$Project.iam.gserviceaccount.com"'
        ),
        "$OperatorRole = 'marketBriefing.dashboardOperator'",
        "$OperatorRoleName = \"projects/$Project/roles/$OperatorRole\"",
        "",
    ]


def _precheck(context: DashboardOperationsScriptContext) -> str:
    lines = _header("Phase 18 operations read-only precheck", context)
    lines.extend(
        [
            "$ActiveProject = gcloud config get-value project 2>$null",
            "if ($ActiveProject.Trim() -ne $Project) { throw 'Active project mismatch' }",
            (
                "gcloud run services describe $Service --project $Project "
                "--region $Region --format=json | Out-Null"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Dashboard service lookup failed' }",
            (
                "$Jobs = @(gcloud run jobs list --project $Project --region $Region "
                "--format='value(metadata.name)')"
            ),
            "if ($LASTEXITCODE -ne 0 -or $Jobs.Count -ne 9) { throw 'Expected 9 jobs' }",
            (
                "$Schedulers = @(gcloud scheduler jobs list --project $Project "
                "--location $Region --format='value(name)')"
            ),
            (
                "if ($LASTEXITCODE -ne 0 -or $Schedulers.Count -ne 9) "
                "{ throw 'Expected 9 schedulers' }"
            ),
            (
                "gcloud storage buckets describe \"gs://$ArtifactBucket\" "
                "--project $Project --quiet | Out-Null"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Artifact bucket lookup failed' }",
            "Write-Output 'PASS: read-only operations precheck'",
            "",
        ]
    )
    return "\n".join(lines)


def _build(context: DashboardOperationsScriptContext) -> str:
    return "\n".join(
        [
            "param([switch]$ConfirmBuild)",
            *_header("Phase 18 Dashboard operations image build", context),
            "if (-not $ConfirmBuild) { throw 'Explicit -ConfirmBuild is required' }",
            "gcloud builds submit --project $Project --tag $BuildImage .",
            "if ($LASTEXITCODE -ne 0) { throw 'Dashboard operations build failed' }",
            "Write-Output 'Dashboard operations image build completed'",
            "",
        ]
    )


def _image_update(context: DashboardOperationsScriptContext) -> str:
    return "\n".join(
        [
            "param([switch]$ConfirmImageDeploy)",
            *_header("Phase 18 image-only Dashboard update", context),
            (
                "if (-not $ConfirmImageDeploy) "
                "{ throw 'Explicit -ConfirmImageDeploy is required' }"
            ),
            (
                "$Digest = gcloud artifacts docker images describe $BuildImage "
                "--project $Project --format='value(image_summary.digest)'"
            ),
            "if ($LASTEXITCODE -ne 0 -or -not $Digest) { throw 'Image digest lookup failed' }",
            "$ImageWithoutTag = $BuildImage -replace ':[^/:]+$', ''",
            '$DigestImage = "$ImageWithoutTag@$Digest"',
            (
                "gcloud run services update $Service --project $Project "
                "--region $Region --image $DigestImage"
            ),
            "if ($LASTEXITCODE -ne 0) { throw 'Image-only update failed' }",
            "Write-Output \"Image-only update accepted: $DigestImage\"",
            "",
        ]
    )

