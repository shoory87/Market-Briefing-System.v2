from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re
from typing import Any, Final

from .errors import MarketBriefingError
from .jsonio import write_json_file
from .phase17_admin_alert_scripts import (
    AdminAlertScriptContext,
    build_admin_alert_build,
    build_admin_alert_deploy,
    build_admin_alert_precheck,
)
from .phase17_admin_alert_safety_restore_script import (
    build_admin_alert_safety_restore,
)
from .phase17_admin_chat_secret_script import (
    build_admin_chat_secret_registration,
)
from .phase17_admin_chat_discovery_script import (
    build_admin_chat_discovery_registration,
)
from .phase17_admin_alert_smoke_script import build_private_admin_alert_smoke
from .phase17_admin_alert_verify_script import build_admin_alert_verify
from .phase17_observability_specs import alert_policy_specs


DEFAULT_OUTPUT_DIR: Final = Path("outputs") / "phase17_admin_alert_plan"
_PROJECT: Final = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
_RESOURCE: Final = re.compile(r"^[a-z][a-z0-9-]{1,61}[a-z0-9]$")
_TAG: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class Phase17AdminAlertPlanError(MarketBriefingError):
    """Raised when a Phase 17 admin-alert plan input is unsafe."""


@dataclass(frozen=True, slots=True)
class Phase17AdminAlertPlanRequest:
    project_id: str
    region: str
    artifact_repository: str
    image_tag: str
    bucket_name: str
    date_kst: str
    output_dir: Path = DEFAULT_OUTPUT_DIR


def generate_phase17_admin_alert_plan(
    request: Phase17AdminAlertPlanRequest,
) -> dict[str, Any]:
    _validate(request)
    report_dir = (request.output_dir / request.date_kst).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    image_uri = (
        f"{request.region}-docker.pkg.dev/{request.project_id}/"
        f"{request.artifact_repository}/market-briefing:{request.image_tag}"
    )
    context = AdminAlertScriptContext(
        project_id=request.project_id,
        region=request.region,
        image_uri=image_uri,
        bucket_name=request.bucket_name,
        service_name="market-briefing-admin-alert-relay",
        topic_name="market-briefing-admin-alerts",
        subscription_name="market-briefing-admin-alerts-push",
    )
    report = _report(request, context, report_dir)
    write_json_file(report_dir / "phase17_admin_alert_plan.json", report)
    write_json_file(
        report_dir / "notification_channel.pubsub.json",
        {
            "type": "pubsub",
            "displayName": "MarketSignalNote Admin Telegram Relay",
            "description": "Authenticated PubSub route to the private admin alert relay.",
            "labels": {
                "topic": (
                    f"projects/{request.project_id}/topics/"
                    f"{context.topic_name}"
                )
            },
            "userLabels": {
                "system": "market-briefing-v2",
                "phase": "phase17",
                "route": "admin-telegram",
            },
            "enabled": True,
        },
    )
    policy_dir = report_dir / "alert_policies.bound"
    for index, policy in enumerate(alert_policy_specs(), start=1):
        write_json_file(policy_dir / f"{index:02d}.json", policy)
    scripts = {
        "gcloud_17a_precheck.dry_run.ps1": build_admin_alert_precheck(context),
        "gcloud_17a_build.operator_run.ps1": build_admin_alert_build(context),
        "gcloud_17a_deploy.operator_run.ps1": build_admin_alert_deploy(context),
        "gcloud_17a_verify.dry_run.ps1": build_admin_alert_verify(context),
        "gcloud_17a_private_alert_smoke.operator_run.ps1": (
            build_private_admin_alert_smoke(context, request.date_kst)
        ),
        "gcloud_17a_safety_restore.operator_run.ps1": (
            build_admin_alert_safety_restore(context)
        ),
        "gcloud_17a_register_admin_chat_secret.operator_run.ps1": (
            build_admin_chat_secret_registration(request.project_id)
        ),
        "gcloud_17a_discover_register_admin_chat.operator_run.ps1": (
            build_admin_chat_discovery_registration(request.project_id)
        ),
    }
    for name, text in scripts.items():
        (report_dir / name).write_text(text, encoding="utf-8")
    (report_dir / "phase17_admin_alert_plan.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )
    return report


def _report(
    request: Phase17AdminAlertPlanRequest,
    context: AdminAlertScriptContext,
    report_dir: Path,
) -> dict[str, Any]:
    return {
        "schema_version": "phase17_admin_alert_plan.v1",
        "phase": "phase17_admin_telegram_alert_relay",
        "date_kst": request.date_kst,
        "status": "READY_FOR_IAM_SECRET_APPROVAL",
        "project_id": request.project_id,
        "region": request.region,
        "bucket_name": request.bucket_name,
        "image_uri": context.image_uri,
        "report_dir": str(report_dir),
        "service_name": context.service_name,
        "topic_name": context.topic_name,
        "subscription_name": context.subscription_name,
        "required_secrets": [
            "TELEGRAM_BOT_TOKEN",
            "TELEGRAM_ADMIN_CHAT_ID",
        ],
        "approval_boundaries": {
            "cloud_build": "preapproved_by_active_goal",
            "iam_and_secret_bindings": "separate_user_approval_required",
            "admin_chat_secret_version": "separate_user_action_required",
            "telegram_test_message": "separate_user_approval_required",
        },
        "security": {
            "cloud_run_public_access": False,
            "push_authentication": "service_account_oidc",
            "max_instances": 1,
            "concurrency": 1,
            "idempotency_prefix": "telegram_idempotency/admin_alert/",
            "raw_payload_persistence": False,
            "secret_value_access_by_scripts": False,
            "failed_deployment_disables_policies_and_removes_bindings": True,
            "failed_deployment_deletes_resources": False,
            "masked_interactive_secret_registration": True,
            "secret_registration_uses_temporary_file": False,
            "telegram_lookup_call_limit": 2,
            "telegram_api_call_limit": 2,
            "telegram_identity_call_limit": 1,
            "telegram_updates_call_limit": 1,
            "telegram_lookup_raw_response_persisted": False,
        },
        "gcp_mutation_performed": False,
        "telegram_api_call_performed": False,
    }


def _validate(request: Phase17AdminAlertPlanRequest) -> None:
    if _PROJECT.fullmatch(request.project_id) is None:
        raise Phase17AdminAlertPlanError("Unsafe GCP project id.")
    for value in (
        request.region,
        request.artifact_repository,
        request.bucket_name,
    ):
        if _RESOURCE.fullmatch(value) is None:
            raise Phase17AdminAlertPlanError("Unsafe resource name.")
    if _TAG.fullmatch(request.image_tag) is None:
        raise Phase17AdminAlertPlanError("Unsafe image tag.")
    try:
        date.fromisoformat(request.date_kst)
    except ValueError as exc:
        raise Phase17AdminAlertPlanError(
            "date_kst must be YYYY-MM-DD."
        ) from exc


def _markdown(report: dict[str, Any]) -> str:
    return "\n".join(
        [
            "# Phase 17A Admin Telegram Alert Relay",
            "",
            f"- status: `{report['status']}`",
            f"- service: `{report['service_name']}`",
            f"- region: `{report['region']}`",
            "- Cloud Run public access: `false`",
            "- Telegram API call performed: `false`",
            "- GCP mutation performed by plan generator: `false`",
            "",
            "IAM changes, Secret bindings, and the first private admin-chat "
            "test require separate explicit approval.",
            "",
        ]
    )
