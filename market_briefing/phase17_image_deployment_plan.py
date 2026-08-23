from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
import re
from typing import Any, Final

from .errors import MarketBriefingError
from .jsonio import write_json_file
from .phase17_image_deployment_scripts import (
    PHASE17_DEPLOYMENT_JOBS,
    Phase17DeploymentScriptContext,
    Phase17DeploymentScripts,
    build_phase17_deployment_scripts,
)


PHASE17_IMAGE_DEPLOYMENT_SCHEMA_VERSION: Final = (
    "phase17_image_deployment_plan.v1"
)
PHASE17_IMAGE_DEPLOYMENT_OUTPUT_DIR: Final = (
    Path("outputs") / "phase17_image_deployment_plan"
)
IDENTIFIER_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")
IMAGE_TAG_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{7,127}$")


class Phase17ImageDeploymentPlanError(MarketBriefingError):
    """Raised when a Phase 17 image deployment request is unsafe."""


@dataclass(frozen=True, slots=True)
class Phase17ImageDeploymentRequest:
    date_kst: str
    output_dir: Path
    project_id: str
    region: str
    repository: str
    image_name: str
    current_image_tag: str
    target_image_tag: str

    @property
    def current_image(self) -> str:
        return self._image(self.current_image_tag)

    @property
    def target_image(self) -> str:
        return self._image(self.target_image_tag)

    def _image(self, tag: str) -> str:
        return (
            f"{self.region}-docker.pkg.dev/{self.project_id}/"
            f"{self.repository}/{self.image_name}:{tag}"
        )


def generate_phase17_image_deployment_plan(
    request: Phase17ImageDeploymentRequest,
) -> dict[str, Any]:
    _validate_request(request)
    report_dir = (request.output_dir / request.date_kst).resolve()
    scripts = build_phase17_deployment_scripts(
        Phase17DeploymentScriptContext(
            project_id=request.project_id,
            region=request.region,
            current_image=request.current_image,
            target_image=request.target_image,
        )
    )
    report: dict[str, Any] = {
        "schema_version": PHASE17_IMAGE_DEPLOYMENT_SCHEMA_VERSION,
        "phase": "phase17_image_deployment_plan",
        "date_kst": request.date_kst,
        "status": "WAITING_FOR_PHASE15BB_CLOSEOUT",
        "gcp_mutation_performed": False,
        "telegram_api_execution": False,
        "operator_approval_required": True,
        "phase15bb_closeout_required": True,
        "job_count": len(PHASE17_DEPLOYMENT_JOBS),
        "deployment": {
            "project_id": request.project_id,
            "region": request.region,
            "current_image": request.current_image,
            "target_image": request.target_image,
            "image_only_update": True,
        },
        "expected_runtime": {
            "collector_mode": "live",
            "llm_mode": "sample",
            "llm_run_call_budget": 2,
            "telegram_mode": "dry_run",
            "due_only": True,
        },
        "jobs": [asdict(job) for job in PHASE17_DEPLOYMENT_JOBS],
        "closeout_gate": {
            "closing_scheduler_state": "ENABLED",
            "temporary_closing_run_developer_binding": "absent",
            "all_job_runtime_guards": "pass",
        },
        "approval_gates": {
            "build": "separate_explicit_approval",
            "image_update": "separate_explicit_approval",
            "rollback": "separate_explicit_approval",
            "log_metrics": "separate_cost_resource_approval",
        },
        "forbidden": [
            "scheduler_mutation",
            "runtime_env_mutation",
            "job_args_mutation",
            "telegram_live",
            "cloud_run_execution",
            "secret_value_access",
        ],
        "artifacts": _artifact_names(),
    }
    _write_artifacts(report_dir, report, scripts)
    return report


def _validate_request(request: Phase17ImageDeploymentRequest) -> None:
    try:
        date.fromisoformat(request.date_kst)
    except ValueError as exc:
        raise Phase17ImageDeploymentPlanError(
            "date_kst must use YYYY-MM-DD"
        ) from exc
    identifiers = (
        request.project_id,
        request.region,
        request.repository,
        request.image_name,
    )
    if any(IDENTIFIER_PATTERN.fullmatch(value) is None for value in identifiers):
        raise Phase17ImageDeploymentPlanError("deployment identifier is unsafe")
    tags = (request.current_image_tag, request.target_image_tag)
    if any(IMAGE_TAG_PATTERN.fullmatch(tag) is None for tag in tags):
        raise Phase17ImageDeploymentPlanError("image tag is unsafe or mutable")
    if request.target_image_tag == "latest":
        raise Phase17ImageDeploymentPlanError("latest image tag is forbidden")
    if request.current_image_tag == request.target_image_tag:
        raise Phase17ImageDeploymentPlanError("target image must differ from current")


def _artifact_names() -> dict[str, str]:
    return {
        "report_json": "phase17_image_deployment_plan.json",
        "report_md": "phase17_image_deployment_plan.md",
        "precheck": "gcloud_17_image_precheck.dry_run.ps1",
        "build": "gcloud_17_build.operator_run.ps1",
        "update_images": "gcloud_17_update_images.operator_run.ps1",
        "verify": "gcloud_17_image_verify.dry_run.ps1",
        "rollback_images": "gcloud_17_rollback_images.operator_run.ps1",
    }


def _write_artifacts(
    report_dir: Path,
    report: dict[str, Any],
    scripts: Phase17DeploymentScripts,
) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase17_image_deployment_plan.json", report)
    script_files = {
        "gcloud_17_image_precheck.dry_run.ps1": scripts.precheck,
        "gcloud_17_build.operator_run.ps1": scripts.build,
        "gcloud_17_update_images.operator_run.ps1": scripts.update_images,
        "gcloud_17_image_verify.dry_run.ps1": scripts.verify,
        "gcloud_17_rollback_images.operator_run.ps1": scripts.rollback_images,
    }
    for filename, content in script_files.items():
        (report_dir / filename).write_text(content, encoding="utf-8")
    (report_dir / "phase17_image_deployment_plan.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )


def _markdown(report: dict[str, Any]) -> str:
    deployment = report["deployment"]
    return "\n".join(
        [
            "# Phase 17 Image Deployment Plan",
            "",
            f"- status: `{report['status']}`",
            "- GCP mutation performed: `false`",
            "- Telegram API execution: `false`",
            "- Phase 15BB strict closeout is a hard prerequisite.",
            "- All nine Jobs must remain `sample / budget 2 / Telegram dry_run`.",
            "- Build, image update, and rollback each require explicit approval.",
            "- Scheduler, runtime env, args, and Telegram mode are never changed.",
            "",
            f"- current image: `{deployment['current_image']}`",
            f"- target image: `{deployment['target_image']}`",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate an approval-gated Phase 17 image deployment plan."
    )
    parser.add_argument("--date-kst", required=True)
    parser.add_argument("--output-dir", type=Path, default=PHASE17_IMAGE_DEPLOYMENT_OUTPUT_DIR)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--region", default="asia-northeast3")
    parser.add_argument("--repository", default="market-briefing")
    parser.add_argument("--image-name", default="market-briefing-system-v2")
    parser.add_argument("--current-image-tag", required=True)
    parser.add_argument("--target-image-tag", required=True)
    args = parser.parse_args(argv)
    report = generate_phase17_image_deployment_plan(
        Phase17ImageDeploymentRequest(
            date_kst=args.date_kst,
            output_dir=args.output_dir,
            project_id=args.project_id,
            region=args.region,
            repository=args.repository,
            image_name=args.image_name,
            current_image_tag=args.current_image_tag,
            target_image_tag=args.target_image_tag,
        )
    )
    print(f"phase17_image_deployment_status: {report['status']}")
    print("gcp_mutation_performed: False")
    print("telegram_api_execution: False")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
