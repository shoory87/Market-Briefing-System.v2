from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TypedDict

from .dashboard_operations_deployment_models import (
    DashboardOperationsScriptContext,
    DashboardOperationsScripts,
)
from .dashboard_operations_deployment_scripts import (
    build_operations_scripts,
    build_telegram_recovery_scripts,
)
from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_plan import (
    RecoveryDeploymentInputError,
    RecoveryDeploymentRawInput,
    parse_recovery_deployment_context,
    recovery_artifact_names,
    write_recovery_plan_artifacts,
)
from .errors import MarketBriefingError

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
    recovery_prefix: str = "telegram_recovery/"
    recovery_audit_prefix: str = "telegram_recovery_audit/v1/cases/"
    recovery_audit_recovery_prefix: str = "telegram_recovery_audit_recovery/v1/cases/"
    telegram_bot_token_secret: str = "TELEGRAM_BOT_TOKEN"
    telegram_chat_id_secret: str = "TELEGRAM_CHAT_ID"
    telegram_thread_id_secret: str | None = "TELEGRAM_MESSAGE_THREAD_ID"


def generate_dashboard_operations_deployment_plan(
    request: DashboardOperationsDeploymentRequest,
) -> DashboardOperationsDeploymentReport:
    _validate(request)
    try:
        recovery_context = parse_recovery_deployment_context(
            RecoveryDeploymentRawInput(
                project_id=request.project_id,
                region=request.region,
                service_name=request.service_name,
                runtime_service_account=request.runtime_service_account,
                artifact_bucket=request.artifact_bucket,
                recovery_prefix=request.recovery_prefix,
                audit_prefix=request.recovery_audit_prefix,
                audit_recovery_prefix=request.recovery_audit_recovery_prefix,
                bot_token_secret=request.telegram_bot_token_secret,
                chat_id_secret=request.telegram_chat_id_secret,
                thread_id_secret=request.telegram_thread_id_secret,
            )
        )
    except RecoveryDeploymentInputError as exc:
        raise DashboardOperationsDeploymentError(str(exc)) from exc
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
    _write(
        request.output_dir / request.date_kst,
        report,
        context,
        recovery_context,
    )
    return report


def _validate(request: DashboardOperationsDeploymentRequest) -> None:
    try:
        _ = date.fromisoformat(request.date_kst)
    except ValueError as exc:
        raise DashboardOperationsDeploymentError("date_kst_invalid") from exc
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
        raise DashboardOperationsDeploymentError("deployment_identifier_invalid")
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
        *recovery_artifact_names(),
    ]


def _write(
    report_dir: Path,
    report: DashboardOperationsDeploymentReport,
    context: DashboardOperationsScriptContext,
    recovery_context: TelegramRecoveryDeploymentContext,
) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    scripts = build_operations_scripts(context)
    recovery_scripts = build_telegram_recovery_scripts(recovery_context)
    _ = (report_dir / "dashboard_operations_deployment_plan.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    files = _script_files(scripts)
    for filename, content in files.items():
        _ = (report_dir / filename).write_text(content, encoding="utf-8")
    _ = (report_dir / "dashboard_operations_deployment_plan.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )
    write_recovery_plan_artifacts(
        report_dir,
        recovery_context,
        recovery_scripts,
    )


def _script_files(
    scripts: DashboardOperationsScripts,
) -> dict[str, str]:
    return {
        "gcloud_18_operations_precheck.dry_run.ps1": scripts.precheck,
        "gcloud_18_operations_build.operator_run.ps1": scripts.build,
        "gcloud_18_operations_image_update.operator_run.ps1": (scripts.image_update),
        "gcloud_18_operations_iam_enable.operator_run.ps1": (scripts.iam_enable),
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
