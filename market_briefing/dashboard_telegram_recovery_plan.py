from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final, TypedDict

from typing_extensions import override

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
    TelegramRecoveryDeploymentScripts,
)
from .dashboard_telegram_recovery_policy import (
    RecoveryStoragePolicy,
    build_recovery_storage_policy,
)
from .dashboard_telegram_recovery_receipt_scripts import (
    recovery_plan_fingerprint,
)
from .telegram_recovery_gcs_boundary import (
    RecoveryGcsConfigurationError,
    validate_bucket_name,
)

_PROJECT_RE: Final = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", re.ASCII)
_REGION_RE: Final = re.compile(r"[a-z]+-[a-z]+[1-9][0-9]?", re.ASCII)
_SERVICE_RE: Final = re.compile(r"[a-z][a-z0-9-]{1,61}[a-z0-9]", re.ASCII)
_ACCOUNT_RE: Final = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", re.ASCII)
_SECRET_RE: Final = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,254}", re.ASCII)
_PREFIX_RE: Final = re.compile(
    r"[a-z0-9][a-z0-9_-]*(/[a-z0-9][a-z0-9_-]*)*/?", re.ASCII
)
_EXPECTED_PREFIXES: Final = (
    "telegram_recovery/",
    "telegram_recovery_audit/v1/cases/",
    "telegram_recovery_audit_recovery/v1/cases/",
)


@dataclass(frozen=True, slots=True)
class RecoveryDeploymentRawInput:
    project_id: str
    region: str
    service_name: str
    runtime_service_account: str
    artifact_bucket: str
    recovery_prefix: str
    audit_prefix: str
    audit_recovery_prefix: str
    bot_token_secret: str
    chat_id_secret: str
    thread_id_secret: str | None


@dataclass(frozen=True, slots=True)
class RecoveryDeploymentInputError(ValueError):
    field: str

    @override
    def __str__(self) -> str:
        return f"invalid Telegram recovery deployment {self.field}"


class RecoveryDeploymentPlanReport(TypedDict):
    schema_version: str
    status: str
    review_only: bool
    gcp_mutation_performed: bool
    secret_value_access_performed: bool
    telegram_api_execution: bool
    runtime_member: str
    plan_fingerprint: str
    storage_prefixes: list[str]
    required_secret_references: list[str]
    approval_switches: list[str]
    artifacts: list[str]


def parse_recovery_deployment_context(
    raw: RecoveryDeploymentRawInput,
) -> TelegramRecoveryDeploymentContext:
    """Parse raw generator inputs into a shell-safe recovery context."""
    patterns = (
        ("project_id", raw.project_id, _PROJECT_RE),
        ("region", raw.region, _REGION_RE),
        ("service_name", raw.service_name, _SERVICE_RE),
        (
            "runtime_service_account",
            raw.runtime_service_account,
            _ACCOUNT_RE,
        ),
    )
    for field, value, pattern in patterns:
        if pattern.fullmatch(value) is None:
            raise RecoveryDeploymentInputError(field)
    try:
        validate_bucket_name(raw.artifact_bucket)
    except RecoveryGcsConfigurationError as exc:
        raise RecoveryDeploymentInputError("artifact_bucket") from exc
    required_secrets = (raw.bot_token_secret, raw.chat_id_secret)
    if any(_SECRET_RE.fullmatch(secret) is None for secret in required_secrets):
        raise RecoveryDeploymentInputError("secret_reference")
    if raw.thread_id_secret is not None and (
        _SECRET_RE.fullmatch(raw.thread_id_secret) is None
    ):
        raise RecoveryDeploymentInputError("secret_reference")
    secrets = required_secrets + (
        () if raw.thread_id_secret is None else (raw.thread_id_secret,)
    )
    if len({secret.casefold() for secret in secrets}) != len(secrets):
        raise RecoveryDeploymentInputError("secret_reference_overlap")
    prefixes = tuple(
        _normalize_prefix(value)
        for value in (
            raw.recovery_prefix,
            raw.audit_prefix,
            raw.audit_recovery_prefix,
        )
    )
    if prefixes != _EXPECTED_PREFIXES:
        raise RecoveryDeploymentInputError("storage_prefix_allowlist")
    if len(set(prefixes)) != len(prefixes) or any(
        left.startswith(right) or right.startswith(left)
        for index, left in enumerate(prefixes)
        for right in prefixes[index + 1 :]
    ):
        raise RecoveryDeploymentInputError("storage_prefix_overlap")
    return TelegramRecoveryDeploymentContext(
        project_id=raw.project_id,
        region=raw.region,
        service_name=raw.service_name,
        runtime_service_account=raw.runtime_service_account,
        artifact_bucket=raw.artifact_bucket,
        recovery_prefix=prefixes[0],
        audit_prefix=prefixes[1],
        audit_recovery_prefix=prefixes[2],
        bot_token_secret=raw.bot_token_secret,
        chat_id_secret=raw.chat_id_secret,
        thread_id_secret=raw.thread_id_secret,
    )


def recovery_artifact_names() -> list[str]:
    return [
        "dashboard_telegram_recovery_deployment_plan.json",
        "telegram_recovery_storage_policy.json",
        "gcloud_18_telegram_recovery_inspect.dry_run.ps1",
        "gcloud_18_telegram_recovery_iam_enable.operator_run.ps1",
        "gcloud_18_telegram_recovery_secret_bindings.operator_run.ps1",
        "gcloud_18_telegram_recovery_prepare.operator_run.ps1",
        "gcloud_18_telegram_recovery_pre_enable_verify.dry_run.ps1",
        "gcloud_18_telegram_recovery_activate.operator_run.ps1",
        "gcloud_18_telegram_recovery_verify.dry_run.ps1",
        "gcloud_18_telegram_recovery_post_enable_verify.dry_run.ps1",
        "gcloud_18_telegram_recovery_rollback.operator_run.ps1",
    ]


def write_recovery_plan_artifacts(
    report_dir: Path,
    context: TelegramRecoveryDeploymentContext,
    scripts: TelegramRecoveryDeploymentScripts,
) -> None:
    """Write deterministic review-only recovery plan artifacts."""
    policy = build_recovery_storage_policy(context)
    report = _report(context, policy)
    _write_json(
        report_dir / "dashboard_telegram_recovery_deployment_plan.json",
        report,
    )
    _write_json(
        report_dir / "telegram_recovery_storage_policy.json",
        policy,
    )
    files = {
        "gcloud_18_telegram_recovery_inspect.dry_run.ps1": scripts.inspect,
        "gcloud_18_telegram_recovery_iam_enable.operator_run.ps1": scripts.iam_enable,
        "gcloud_18_telegram_recovery_secret_bindings.operator_run.ps1": scripts.secret_bindings,
        "gcloud_18_telegram_recovery_prepare.operator_run.ps1": scripts.prepare,
        "gcloud_18_telegram_recovery_pre_enable_verify.dry_run.ps1": scripts.pre_enable_verify,
        "gcloud_18_telegram_recovery_activate.operator_run.ps1": scripts.activate,
        "gcloud_18_telegram_recovery_verify.dry_run.ps1": scripts.core_verify,
        "gcloud_18_telegram_recovery_post_enable_verify.dry_run.ps1": scripts.post_enable_verify,
        "gcloud_18_telegram_recovery_rollback.operator_run.ps1": scripts.rollback,
    }
    for filename, content in files.items():
        _ = (report_dir / filename).write_text(content, encoding="utf-8")


def _write_json(
    path: Path, value: RecoveryDeploymentPlanReport | RecoveryStoragePolicy
) -> None:
    _ = path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _normalize_prefix(raw: str) -> str:
    if len(raw) > 200 or _PREFIX_RE.fullmatch(raw) is None:
        raise RecoveryDeploymentInputError("storage_prefix")
    return raw.rstrip("/") + "/"


def _report(
    context: TelegramRecoveryDeploymentContext,
    policy: RecoveryStoragePolicy,
) -> RecoveryDeploymentPlanReport:
    return RecoveryDeploymentPlanReport(
        schema_version="dashboard_telegram_recovery_deployment_plan.v1",
        status="READY_FOR_REVIEW_NOT_EXECUTION",
        review_only=True,
        gcp_mutation_performed=False,
        secret_value_access_performed=False,
        telegram_api_execution=False,
        runtime_member=policy["runtime_member"],
        plan_fingerprint=recovery_plan_fingerprint(context),
        storage_prefixes=[
            context.recovery_prefix,
            context.audit_prefix,
            context.audit_recovery_prefix,
        ],
        required_secret_references=[
            f"{env_name}={secret_name}"
            for env_name, secret_name in context.secret_references
        ],
        approval_switches=[
            "ConfirmRecoveryIam",
            "ConfirmRecoverySecretBindings",
            "ConfirmRecoveryPreparation",
            "ConfirmRecoveryActivation plus exact PreEnableReceiptSha256",
            "ConfirmRecoveryRollback",
        ],
        artifacts=recovery_artifact_names(),
    )
