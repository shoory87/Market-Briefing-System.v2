from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
from typing import Final, TypedDict

from .dashboard_deployment_scripts import (
    DashboardDeploymentScriptContext,
    DashboardDeploymentScripts,
    build_dashboard_deployment_scripts,
)
from .errors import MarketBriefingError
from .jsonio import write_json_file


DEFAULT_OUTPUT_DIR: Final = Path("outputs") / "dashboard_v1_deployment"
_IDENTIFIER_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")
_IMAGE_TAG_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{7,127}$")
_IMAGE_DIGEST_PATTERN: Final = re.compile(r"^sha256:[0-9a-f]{64}$")


class _RuntimeReport(TypedDict):
    actions_enabled: bool
    gcs_access: str
    telegram_mode: str


class DashboardDeploymentReport(TypedDict):
    schema_version: str
    phase: str
    date_kst: str
    status: str
    gcp_mutation_performed: bool
    telegram_api_execution: bool
    operator_approval_required: bool
    project_id: str
    region: str
    image: str
    build_image: str
    service_name: str
    runtime_service_account: str
    artifact_bucket: str
    runtime: _RuntimeReport
    approval_sequence: list[str]
    artifacts: list[str]


class DashboardDeploymentVerificationPlaceholder(TypedDict):
    schema_version: str
    phase: str
    status: str
    gcp_mutation_performed: bool
    telegram_api_execution: bool


class DashboardDeploymentPlanError(MarketBriefingError):
    """Raised when a Dashboard deployment plan is unsafe."""


@dataclass(frozen=True, slots=True)
class DashboardDeploymentRequest:
    date_kst: str
    output_dir: Path
    project_id: str
    region: str
    repository: str
    image_name: str
    image_tag: str
    image_digest: str
    service_name: str
    runtime_service_account: str
    artifact_bucket: str

    @property
    def image(self) -> str:
        return (
            f"{self.region}-docker.pkg.dev/{self.project_id}/"
            f"{self.repository}/{self.image_name}@{self.image_digest}"
        )

    @property
    def build_image(self) -> str:
        return (
            f"{self.region}-docker.pkg.dev/{self.project_id}/"
            f"{self.repository}/{self.image_name}:{self.image_tag}"
        )


def generate_dashboard_deployment_plan(
    request: DashboardDeploymentRequest,
) -> DashboardDeploymentReport:
    _validate_request(request)
    report_dir = (request.output_dir / request.date_kst).resolve()
    scripts = build_dashboard_deployment_scripts(
        DashboardDeploymentScriptContext(
            project_id=request.project_id,
            region=request.region,
            image=request.image,
            build_image=request.build_image,
            service_name=request.service_name,
            runtime_service_account=request.runtime_service_account,
            artifact_bucket=request.artifact_bucket,
        )
    )
    report = DashboardDeploymentReport(
        schema_version="dashboard_deployment_plan.v1",
        phase="phase16_dashboard_read_only_deployment",
        date_kst=request.date_kst,
        status="WAITING_FOR_OPERATOR_APPROVAL",
        gcp_mutation_performed=False,
        telegram_api_execution=False,
        operator_approval_required=True,
        project_id=request.project_id,
        region=request.region,
        image=request.image,
        build_image=request.build_image,
        service_name=request.service_name,
        runtime_service_account=request.runtime_service_account,
        artifact_bucket=request.artifact_bucket,
        runtime={
            "actions_enabled": False,
            "gcs_access": "read_only",
            "telegram_mode": "not_configured",
        },
        approval_sequence=[
            "read_only_precheck",
            "cloud_build",
            "read_only_service_deploy",
            "single_admin_iap_access",
            "authenticated_browser_qa",
        ],
        artifacts=_artifact_names(),
    )
    _write_artifacts(report_dir, report, scripts)
    return report


def _validate_request(request: DashboardDeploymentRequest) -> None:
    try:
        date.fromisoformat(request.date_kst)
    except ValueError as exc:
        raise DashboardDeploymentPlanError("date_kst must use YYYY-MM-DD") from exc
    identifiers = (
        request.project_id,
        request.region,
        request.repository,
        request.image_name,
        request.service_name,
        request.runtime_service_account,
        request.artifact_bucket,
    )
    if any(_IDENTIFIER_PATTERN.fullmatch(value) is None for value in identifiers):
        raise DashboardDeploymentPlanError("deployment identifier is unsafe")
    if _IMAGE_TAG_PATTERN.fullmatch(request.image_tag) is None:
        raise DashboardDeploymentPlanError("image tag is unsafe or mutable")
    if request.image_tag == "latest":
        raise DashboardDeploymentPlanError("latest image tag is forbidden")
    if _IMAGE_DIGEST_PATTERN.fullmatch(request.image_digest) is None:
        raise DashboardDeploymentPlanError("image digest must be immutable sha256")


def _artifact_names() -> list[str]:
    return [
        "dashboard_deployment_plan.json",
        "dashboard_deployment_plan.md",
        "gcloud_16_dashboard_precheck.dry_run.ps1",
        "gcloud_16_dashboard_build.operator_run.ps1",
        "gcloud_16_dashboard_deploy_read_only.operator_run.ps1",
        "gcloud_16_dashboard_iap_access.operator_run.ps1",
        "gcloud_16_dashboard_iap_revoke.operator_run.ps1",
        "gcloud_16_dashboard_verify.dry_run.ps1",
        "gcloud_16_dashboard_safety_restore.operator_run.ps1",
        "dashboard_deployment_report.json",
    ]


def _write_artifacts(
    report_dir: Path,
    report: DashboardDeploymentReport,
    scripts: DashboardDeploymentScripts,
) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "dashboard_deployment_plan.json", report)
    write_json_file(
        report_dir / "dashboard_deployment_report.json",
        DashboardDeploymentVerificationPlaceholder(
            schema_version="dashboard_deployment_report.v1",
            phase="phase16_dashboard_read_only_deployment",
            status="NOT_RUN",
            gcp_mutation_performed=False,
            telegram_api_execution=False,
        ),
    )
    script_files = {
        "gcloud_16_dashboard_precheck.dry_run.ps1": scripts.precheck,
        "gcloud_16_dashboard_build.operator_run.ps1": scripts.build,
        "gcloud_16_dashboard_deploy_read_only.operator_run.ps1": scripts.deploy_read_only,
        "gcloud_16_dashboard_iap_access.operator_run.ps1": scripts.iap_access,
        "gcloud_16_dashboard_iap_revoke.operator_run.ps1": scripts.iap_revoke,
        "gcloud_16_dashboard_verify.dry_run.ps1": scripts.verify,
        "gcloud_16_dashboard_safety_restore.operator_run.ps1": scripts.safety_restore,
    }
    for filename, content in script_files.items():
        (report_dir / filename).write_text(content, encoding="utf-8")
    (report_dir / "dashboard_deployment_plan.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )


def _markdown(report: DashboardDeploymentReport) -> str:
    return "\n".join(
        [
            "# Dashboard V1 Read-only Deployment Plan",
            "",
            f"- status: `{report['status']}`",
            f"- service: `{report['service_name']}`",
            f"- image: `{report['image']}`",
            f"- build image: `{report['build_image']}`",
            "- direct Cloud Run IAP: required",
            "- unauthenticated access: forbidden",
            "- Dashboard actions: disabled",
            "- GCS artifacts: read-only",
            "- Telegram configuration/API call: absent",
            "- administrator identity: supplied only at operator execution time",
            "- build, deploy, and IAP access require separate approvals",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Dashboard deployment artifacts.")
    parser.add_argument("--date-kst", required=True)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--region", default="asia-northeast3")
    parser.add_argument("--repository", default="market-briefing")
    parser.add_argument("--image-name", default="market-briefing-system-v2")
    parser.add_argument("--image-tag", required=True)
    parser.add_argument("--image-digest", required=True)
    parser.add_argument("--service-name", default="market-briefing-dashboard")
    parser.add_argument("--runtime-service-account", default="market-briefing-dashboard")
    parser.add_argument(
        "--artifact-bucket",
        default="marketsignalnote-v2-briefing-artifacts",
    )
    args = parser.parse_args(argv)
    report = generate_dashboard_deployment_plan(
        DashboardDeploymentRequest(
            date_kst=args.date_kst,
            output_dir=args.output_dir,
            project_id=args.project_id,
            region=args.region,
            repository=args.repository,
            image_name=args.image_name,
            image_tag=args.image_tag,
            image_digest=args.image_digest,
            service_name=args.service_name,
            runtime_service_account=args.runtime_service_account,
            artifact_bucket=args.artifact_bucket,
        )
    )
    print(f"dashboard_deployment_status: {report['status']}")
    print("gcp_mutation_performed: False")
    print("telegram_api_execution: False")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
