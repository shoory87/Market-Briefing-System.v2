from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
from typing import TypedDict

from .dashboard_operations_deployment_models import (
    DashboardOperationsScriptContext,
    DashboardOperationsScripts,
)
from .dashboard_operations_deployment_scripts import (
    build_operations_scripts,
)
from .errors import MarketBriefingError
from .jsonio import write_json_file


_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")


class DashboardOperationsDeploymentError(MarketBriefingError):
    """Raised when an operations deployment plan input is unsafe."""


class DashboardOperationsDeploymentReport(TypedDict):
    schema_version: str
    phase: str
    date_kst: str
    status: str
    gcp_mutation_performed: bool
    telegram_api_execution: bool
    operator_approval_required: bool
    project_id: str
    region: str
    service_name: str
    build_image: str
    approval_sequence: list[str]
    artifacts: list[str]


@dataclass(frozen=True, slots=True)
class DashboardOperationsDeploymentRequest:
    date_kst: str
    output_dir: Path
    project_id: str
    region: str
    repository: str
    image_name: str
    image_tag: str
    service_name: str
    runtime_service_account: str
    artifact_bucket: str


def generate_dashboard_operations_deployment_plan(
    request: DashboardOperationsDeploymentRequest,
) -> DashboardOperationsDeploymentReport:
    _validate(request)
    context = DashboardOperationsScriptContext(
        project_id=request.project_id,
        region=request.region,
        repository=request.repository,
        image_name=request.image_name,
        image_tag=request.image_tag,
        service_name=request.service_name,
        runtime_service_account=request.runtime_service_account,
        artifact_bucket=request.artifact_bucket,
    )
    report = DashboardOperationsDeploymentReport(
        schema_version="dashboard_operations_deployment_plan.v1",
        phase="phase18_dashboard_operations",
        date_kst=request.date_kst,
        status="WAITING_FOR_IAM_APPROVAL",
        gcp_mutation_performed=False,
        telegram_api_execution=False,
        operator_approval_required=True,
        project_id=request.project_id,
        region=request.region,
        service_name=request.service_name,
        build_image=context.build_image,
        approval_sequence=[
            "read_only_precheck",
            "cloud_build",
            "image_only_update",
            "separate_iam_and_action_enablement",
            "strict_read_only_verification",
        ],
        artifacts=_artifact_names(),
    )
    _write(request.output_dir / request.date_kst, report, context)
    return report


def _validate(request: DashboardOperationsDeploymentRequest) -> None:
    try:
        date.fromisoformat(request.date_kst)
    except ValueError as exc:
        raise DashboardOperationsDeploymentError(
            "date_kst_invalid"
        ) from exc
    values = (
        request.project_id,
        request.region,
        request.repository,
        request.image_name,
        request.image_tag,
        request.service_name,
        request.runtime_service_account,
        request.artifact_bucket,
    )
    if any(_IDENTIFIER.fullmatch(value) is None for value in values):
        raise DashboardOperationsDeploymentError(
            "deployment_identifier_invalid"
        )
    if request.image_tag == "latest":
        raise DashboardOperationsDeploymentError("latest_tag_forbidden")


def _artifact_names() -> list[str]:
    return [
        "dashboard_operations_deployment_plan.json",
        "dashboard_operations_deployment_plan.md",
        "gcloud_18_operations_precheck.dry_run.ps1",
        "gcloud_18_operations_build.operator_run.ps1",
        "gcloud_18_operations_image_update.operator_run.ps1",
        "gcloud_18_operations_iam_enable.operator_run.ps1",
        "gcloud_18_operations_verify.dry_run.ps1",
        "gcloud_18_operations_safety_restore.operator_run.ps1",
    ]


def _write(
    report_dir: Path,
    report: DashboardOperationsDeploymentReport,
    context: DashboardOperationsScriptContext,
) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    scripts = build_operations_scripts(context)
    write_json_file(
        report_dir / "dashboard_operations_deployment_plan.json",
        report,
    )
    files = _script_files(scripts)
    for filename, content in files.items():
        (report_dir / filename).write_text(content, encoding="utf-8")
    (report_dir / "dashboard_operations_deployment_plan.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )


def _script_files(
    scripts: DashboardOperationsScripts,
) -> dict[str, str]:
    return {
        "gcloud_18_operations_precheck.dry_run.ps1": scripts.precheck,
        "gcloud_18_operations_build.operator_run.ps1": scripts.build,
        "gcloud_18_operations_image_update.operator_run.ps1": (
            scripts.image_update
        ),
        "gcloud_18_operations_iam_enable.operator_run.ps1": (
            scripts.iam_enable
        ),
        "gcloud_18_operations_verify.dry_run.ps1": scripts.verify,
        "gcloud_18_operations_safety_restore.operator_run.ps1": (
            scripts.safety_restore
        ),
    }


def _markdown(report: DashboardOperationsDeploymentReport) -> str:
    return "\n".join(
        [
            "# Phase 18 Dashboard Operations Deployment",
            "",
            f"- status: `{report['status']}`",
            "- local generation performs no GCP mutation",
            "- Cloud Build and image update are separate from IAM enablement",
            "- IAM/action enablement requires explicit approval",
            "- no Secret value access",
            "- no Telegram API call",
            "- core-3 live boundary and non-core dry-run are verified read-only",
            "",
        ]
    )
