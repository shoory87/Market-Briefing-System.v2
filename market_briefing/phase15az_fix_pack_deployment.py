from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
import re
from typing import Any

from .errors import MarketBriefingError
from .jsonio import write_json_file
from .llm_budget import REGULAR_BRIEFING_REPAIR_CALL_BUDGET
from .phase15az_scripts import (
    Phase15AZScriptContext,
    Phase15AZScripts,
    Phase15AZRuntimeProfile,
    PHASE15AZ_JOBS,
    PHASE15AZ_SAFE_MAX_RETRIES,
    PHASE15AZ_SMOKE_MAX_RETRIES,
    build_phase15az_scripts,
    phase15az_jobs_for_profile,
)


PHASE15AZ_SCHEMA_VERSION = "phase15az_fix_pack_deployment_plan.v1"
PHASE15AZ_STAGE = "phase15az_fix_pack_deployment_plan"
PHASE15AZ_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15az_fix_pack_deployment"
_TAG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{7,127}$")


class Phase15AZDeploymentPlanError(MarketBriefingError):
    """Raised when a Phase 15AZ deployment plan is unsafe or incomplete."""


@dataclass(frozen=True, slots=True)
class Phase15AZDeploymentRequest:
    date_kst: str
    output_dir: Path
    project_id: str
    region: str
    repository: str
    image_name: str
    current_image_tag: str
    target_image_tag: str
    runtime_profile: Phase15AZRuntimeProfile = "legacy_mixed"
    closing_smoke_budget: int = REGULAR_BRIEFING_REPAIR_CALL_BUDGET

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


def generate_phase15az_fix_pack_deployment_plan(
    request: Phase15AZDeploymentRequest,
) -> dict[str, Any]:
    _validate_request(request)
    report_dir = request.output_dir / request.date_kst
    scripts = build_phase15az_scripts(
        Phase15AZScriptContext(
            date_kst=request.date_kst,
            project_id=request.project_id,
            region=request.region,
            current_image=request.current_image,
            target_image=request.target_image,
            runtime_profile=request.runtime_profile,
            closing_smoke_budget=request.closing_smoke_budget,
        )
    )
    artifacts = _artifact_paths(report_dir)
    selected_jobs = phase15az_jobs_for_profile(request.runtime_profile)
    llm_modes = {
        job.briefing_type: job.llm_mode
        for job in selected_jobs
    }
    report: dict[str, Any] = {
        "schema_version": PHASE15AZ_SCHEMA_VERSION,
        "phase": PHASE15AZ_STAGE,
        "date_kst": request.date_kst,
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": {
            "overall_status": "READY_FOR_OPERATOR_APPROVAL",
            "job_count": len(PHASE15AZ_JOBS),
            "image_only_update": True,
            "operator_approval_required": True,
            "broad_live_telegram_closed": True,
        },
        "deployment": {
            "project_id": request.project_id,
            "region": request.region,
            "current_image": request.current_image,
            "target_image": request.target_image,
        },
        "expected_runtime": {
            "collector_mode": "live",
            "telegram_mode": "dry_run",
            "llm_run_call_budget": 2,
            "llm_max_retries": PHASE15AZ_SAFE_MAX_RETRIES,
            "closing_provider_smoke_budget": request.closing_smoke_budget,
            "closing_provider_smoke_max_retries": PHASE15AZ_SMOKE_MAX_RETRIES,
            "due_only": True,
            "llm_modes": llm_modes,
        },
        "jobs": [asdict(job) for job in selected_jobs],
        "operator_policy": {
            "plan_cli_executes_gcp": False,
            "build_requires_separate_approval": True,
            "image_update_requires_separate_approval": True,
            "closing_smoke_requires_separate_approval": True,
            "scheduler_mutation": "forbidden",
            "telegram_live": "forbidden",
            "secret_value_access": "forbidden",
        },
        "artifacts": artifacts,
    }
    _write_artifacts(report_dir, report, scripts)
    return report


def _validate_request(request: Phase15AZDeploymentRequest) -> None:
    try:
        date.fromisoformat(request.date_kst)
    except ValueError as exc:
        raise Phase15AZDeploymentPlanError("date_kst must use YYYY-MM-DD") from exc
    identifiers = (
        request.project_id,
        request.region,
        request.repository,
        request.image_name,
    )
    if any(not value.strip() for value in identifiers):
        raise Phase15AZDeploymentPlanError("deployment identifiers must not be empty")
    if request.target_image_tag == "latest" or not _TAG_PATTERN.fullmatch(
        request.target_image_tag
    ):
        raise Phase15AZDeploymentPlanError("target image tag must be immutable and explicit")
    if request.current_image_tag == request.target_image_tag:
        raise Phase15AZDeploymentPlanError("target image tag must differ from current image tag")
    if request.runtime_profile not in {"legacy_mixed", "all_sample"}:
        raise Phase15AZDeploymentPlanError("unsupported runtime_profile")
    if request.closing_smoke_budget < REGULAR_BRIEFING_REPAIR_CALL_BUDGET:
        raise Phase15AZDeploymentPlanError(
            "closing provider smoke requires repair-capable budget >=10"
        )


def _artifact_paths(report_dir: Path) -> dict[str, str]:
    names = {
        "report_json": "phase15az_fix_pack_deployment_plan.json",
        "report_md": "phase15az_fix_pack_deployment_plan.md",
        "precheck": "gcloud_15az_precheck.dry_run.ps1",
        "build": "gcloud_15az_build.operator_run.ps1",
        "update_image": "gcloud_15az_update_image.operator_run.ps1",
        "verify": "gcloud_15az_verify.dry_run.ps1",
        "closing_provider_smoke": "gcloud_15az_closing_provider_smoke.operator_run.ps1",
        "restore_closing": "gcloud_15az_restore_closing.operator_run.ps1",
    }
    return {key: str(report_dir / filename) for key, filename in names.items()}


def _write_artifacts(
    report_dir: Path,
    report: dict[str, Any],
    scripts: Phase15AZScripts,
) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15az_fix_pack_deployment_plan.json", report)
    script_files = {
        "gcloud_15az_precheck.dry_run.ps1": scripts.precheck,
        "gcloud_15az_build.operator_run.ps1": scripts.build,
        "gcloud_15az_update_image.operator_run.ps1": scripts.update_image,
        "gcloud_15az_verify.dry_run.ps1": scripts.verify,
        "gcloud_15az_closing_provider_smoke.operator_run.ps1": scripts.closing_provider_smoke,
        "gcloud_15az_restore_closing.operator_run.ps1": scripts.restore_closing,
    }
    for filename, content in script_files.items():
        (report_dir / filename).write_text(content, encoding="utf-8")
    (report_dir / "phase15az_fix_pack_deployment_plan.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )


def _render_markdown(report: dict[str, Any]) -> str:
    deployment = report["deployment"]
    smoke_budget = report["expected_runtime"]["closing_provider_smoke_budget"]
    return "\n".join(
        [
            "# Phase 15AZ Fix Pack Deployment Plan",
            "",
            "## Status",
            "",
            "`READY_FOR_OPERATOR_APPROVAL`",
            "",
            "## Boundary",
            "",
            "- The planner made no GCP, LLM, Telegram, or network call.",
            "- All nine Cloud Run Jobs remain `TELEGRAM_MODE=dry_run` and budget `2`.",
            "- The deployment step changes the container image only.",
            f"- Closing provider smoke repair-capable budget: `{smoke_budget}`.",
            f"- Closing provider smoke max retries: `{PHASE15AZ_SMOKE_MAX_RETRIES}`; base Jobs restore to `{PHASE15AZ_SAFE_MAX_RETRIES}`.",
            "- Scheduler mutation and Telegram live delivery remain forbidden.",
            "",
            "## Images",
            "",
            f"- Current: `{deployment['current_image']}`",
            f"- Target: `{deployment['target_image']}`",
            "",
            "## Approval Gates",
            "",
            "1. Run the read-only precheck.",
            "2. Obtain explicit approval before the image build.",
            "3. Obtain explicit approval before the image-only Job update.",
            "4. Run the read-only verification.",
            "5. Obtain explicit approval before the closing provider smoke.",
            "6. Verify that closing was restored to sample mode and budget 2.",
            "",
        ]
    )
