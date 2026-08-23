from __future__ import annotations

from typing import Any


def build_precheck_script(
    *,
    project_id: str,
    bucket_name: str,
) -> str:
    lines = [
        "$ErrorActionPreference = 'Stop'",
        f"$ProjectId = '{project_id}'",
        f"$Bucket = 'gs://{bucket_name}'",
        "Write-Host '=== Existing user-defined log metrics ==='",
        "& gcloud logging metrics list --project $ProjectId --format='table(name,description)'",
        "if ($LASTEXITCODE -ne 0) { throw 'Cannot list log metrics.' }",
        "Write-Host '=== Existing alert policies ==='",
        "& gcloud monitoring policies list --project $ProjectId --format='table(displayName,enabled)'",
        "if ($LASTEXITCODE -ne 0) { throw 'Cannot list alert policies.' }",
        "Write-Host '=== Current bucket lifecycle and retention ==='",
        (
            "& gcloud storage buckets describe $Bucket --project $ProjectId "
            "--format='yaml(name,location,lifecycle_config,retention_policy,soft_delete_policy,uniform_bucket_level_access)'"
        ),
        "if ($LASTEXITCODE -ne 0) { throw 'Cannot describe artifact bucket.' }",
    ]
    return "\n".join(lines) + "\n"


def build_metric_operator_script(
    *,
    project_id: str,
    metrics: list[dict[str, Any]],
) -> str:
    lines = [
        "param([switch]$ConfirmCostResources)",
        "$ErrorActionPreference = 'Stop'",
        f"$ProjectId = '{project_id}'",
        "if (-not $ConfirmCostResources) {",
        "  throw 'Explicit -ConfirmCostResources approval is required.'",
        "}",
        "$Metrics = @(",
    ]
    for metric in metrics:
        lines.extend(
            [
                "  @{",
                f"    Name = '{metric['name']}'",
                f"    Description = '{metric['description']}'",
                f"    Filter = '{metric['filter']}'",
                "  }",
            ]
        )
    lines.extend(
        [
            ")",
            "foreach ($Metric in $Metrics) {",
            (
                "  $Existing = & gcloud logging metrics list --project $ProjectId "
                "--filter=\"name=$($Metric.Name)\" --format='value(name)'"
            ),
            "  if ($LASTEXITCODE -ne 0) { throw \"Cannot precheck metric $($Metric.Name).\" }",
            "  if ($Existing) { throw \"Metric already exists: $($Metric.Name)\" }",
            "}",
            "foreach ($Metric in $Metrics) {",
            "  & gcloud logging metrics create $Metric.Name --project $ProjectId --description $Metric.Description --log-filter $Metric.Filter",
            "  if ($LASTEXITCODE -ne 0) { throw \"Metric creation failed: $($Metric.Name)\" }",
            "}",
            "Write-Host 'Log metrics created. Alert policies and lifecycle were not changed.'",
        ]
    )
    return "\n".join(lines) + "\n"
