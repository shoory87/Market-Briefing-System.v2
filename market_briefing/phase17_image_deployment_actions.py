from __future__ import annotations

from .phase17_image_deployment_scripts import (
    PHASE17_DEPLOYMENT_JOBS,
    Phase17DeploymentScriptContext,
    deployment_header,
    runtime_guard_lines,
)


def build_image_script(context: Phase17DeploymentScriptContext) -> str:
    lines = [
        "param([switch]$ConfirmBuild)",
        *deployment_header("Phase 17 operator-approved image build", context),
        "if (-not $ConfirmBuild) { throw 'Explicit -ConfirmBuild approval is required' }",
        *runtime_guard_lines((context.current_image,)),
        f"$TargetImage = '{context.target_image}'",
        "gcloud builds submit --tag $TargetImage --project $Project .",
        "if ($LASTEXITCODE -ne 0) { throw 'Phase 17 image build failed' }",
        "Write-Output \"Built image: $TargetImage\"",
        "",
    ]
    return "\n".join(lines)


def build_image_update_script(context: Phase17DeploymentScriptContext) -> str:
    lines = [
        "param([switch]$ConfirmImageUpdate)",
        *deployment_header("Phase 17 operator-approved image-only update", context),
        (
            "if (-not $ConfirmImageUpdate) { "
            "throw 'Explicit -ConfirmImageUpdate approval is required' }"
        ),
        *runtime_guard_lines((context.current_image,)),
        f"$CurrentImage = '{context.current_image}'",
        f"$TargetImage = '{context.target_image}'",
        "try {",
    ]
    for job in PHASE17_DEPLOYMENT_JOBS:
        lines.extend(
            [
                (
                    f'  gcloud run jobs update "{job.job_name}" --image "$TargetImage" '
                    '--region "$Region" --project "$Project" --quiet'
                ),
                (
                    "  if ($LASTEXITCODE -ne 0) { "
                    f"throw 'Image update failed: {job.job_name}' }}"
                ),
            ]
        )
    lines.extend(f"  {line}" for line in runtime_guard_lines((context.target_image,)))
    lines.extend(
        [
            "} catch {",
            *_indent_lines(_converge_to_current_lines(), spaces=2),
            (
                "  if ($RollbackFailures.Count -gt 0) { "
                "throw 'Partial deployment rollback failed' }"
            ),
            "  throw",
            "}",
            "Write-Output 'Phase 17 image-only update completed: 9/9'",
            "",
        ]
    )
    return "\n".join(lines)


def build_rollback_script(context: Phase17DeploymentScriptContext) -> str:
    lines = [
        "param([switch]$ConfirmRollback)",
        *deployment_header("Phase 17 operator-approved image-only rollback", context),
        (
            "if (-not $ConfirmRollback) { "
            "throw 'Explicit -ConfirmRollback approval is required' }"
        ),
        *runtime_guard_lines((context.current_image, context.target_image)),
        f"$CurrentImage = '{context.current_image}'",
        f"$TargetImage = '{context.target_image}'",
        *_converge_to_current_lines(),
        (
            "if ($RollbackFailures.Count -gt 0) { "
            "throw 'Rollback convergence verification failed' }"
        ),
        *runtime_guard_lines((context.current_image,)),
    ]
    lines.extend(["Write-Output 'Phase 17 image-only rollback completed: 9/9'", ""])
    return "\n".join(lines)


def _converge_to_current_lines() -> list[str]:
    return [
        "$RollbackFailures = @()",
        "foreach ($Expected in $Jobs) {",
        (
            "  $Raw = gcloud run jobs describe $Expected.Name --region $Region "
            "--project $Project --format=json"
        ),
        "  if ($LASTEXITCODE -ne 0) {",
        "    $RollbackFailures += \"describe:$($Expected.Name)\"",
        "    continue",
        "  }",
        "  $Job = $Raw | ConvertFrom-Json",
        "  $Container = $Job.spec.template.spec.template.spec.containers[0]",
        "  if ($Container.image -eq $TargetImage) {",
        (
            "    gcloud run jobs update $Expected.Name --image \"$CurrentImage\" "
            "--region \"$Region\" --project \"$Project\" --quiet"
        ),
        "    if ($LASTEXITCODE -ne 0) {",
        "      $RollbackFailures += \"update:$($Expected.Name)\"",
        "    }",
        "  } elseif ($Container.image -ne $CurrentImage) {",
        "    $RollbackFailures += \"unexpected:$($Expected.Name)\"",
        "  }",
        "}",
        "foreach ($Expected in $Jobs) {",
        (
            "  $Raw = gcloud run jobs describe $Expected.Name --region $Region "
            "--project $Project --format=json"
        ),
        "  if ($LASTEXITCODE -ne 0) {",
        "    $RollbackFailures += \"verify-describe:$($Expected.Name)\"",
        "    continue",
        "  }",
        "  $Job = $Raw | ConvertFrom-Json",
        "  $Container = $Job.spec.template.spec.template.spec.containers[0]",
        "  if ($Container.image -ne $CurrentImage) {",
        "    $RollbackFailures += \"verify-image:$($Expected.Name)\"",
        "  }",
        "}",
    ]


def _indent_lines(lines: list[str], *, spaces: int) -> list[str]:
    prefix = " " * spaces
    return [f"{prefix}{line}" for line in lines]
