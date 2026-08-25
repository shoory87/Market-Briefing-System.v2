from __future__ import annotations

from typing import Final

from typing_extensions import TypedDict

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)

_STATE_PERMISSIONS: Final = (
    "storage.objects.create",
    "storage.objects.get",
    "storage.objects.update",
)
_AUDIT_CREATE_PERMISSIONS: Final = ("storage.objects.create",)
_POINT_READ_PERMISSIONS: Final = ("storage.objects.get",)
_EVIDENCE_PERMISSIONS: Final = (
    "storage.objects.create",
    "storage.objects.get",
)
_EVIDENCE_PREFIX: Final = "telegram_recovery_transport_evidence/v1/cases/"
_REPAIR_PREFIXES: Final = (
    "telegram_recovery_audit_repairs/v1/intents/",
    "telegram_recovery_audit_repairs/v1/claims/",
    "telegram_recovery_audit_repair_receipts/v1/receipts/",
)


class RecoveryRolePolicy(TypedDict):
    role_id: str
    purpose: str
    permissions: list[str]
    condition_title: str
    condition_expression: str


class RecoveryStoragePolicy(TypedDict):
    schema_version: str
    runtime_member: str
    roles: list[RecoveryRolePolicy]
    artifact_point_reads: list[str]
    wildcard_resources: bool


def build_recovery_storage_policy(
    context: TelegramRecoveryDeploymentContext,
) -> RecoveryStoragePolicy:
    """Build the reviewable exact storage permission matrix."""
    state_condition = _prefix_condition(
        context.artifact_bucket,
        (context.recovery_prefix,),
    )
    audit_condition = _prefix_condition(
        context.artifact_bucket,
        (context.audit_prefix, context.audit_recovery_prefix),
    )
    evidence_condition = _prefix_condition(
        context.artifact_bucket,
        (_EVIDENCE_PREFIX,),
    )
    repair_condition = _prefix_condition(context.artifact_bucket, _REPAIR_PREFIXES)
    return RecoveryStoragePolicy(
        schema_version="dashboard_telegram_recovery_storage_policy.v1",
        runtime_member=(f"serviceAccount:{context.runtime_service_account_email}"),
        roles=[
            RecoveryRolePolicy(
                role_id="marketBriefing.telegramRecoveryState",
                purpose="recovery_create_read_compare_and_swap",
                permissions=list(_STATE_PERMISSIONS),
                condition_title="telegram-recovery-state-exact-prefix",
                condition_expression=state_condition,
            ),
            RecoveryRolePolicy(
                role_id="marketBriefing.telegramRecoveryAuditCreate",
                purpose="audit_and_audit_recovery_create_only",
                permissions=list(_AUDIT_CREATE_PERMISSIONS),
                condition_title="telegram-recovery-audit-create-prefixes",
                condition_expression=audit_condition,
            ),
            RecoveryRolePolicy(
                role_id="marketBriefing.telegramRecoveryAuditRead",
                purpose="audit_exact_artifact_point_reads",
                permissions=list(_POINT_READ_PERMISSIONS),
                condition_title="telegram-recovery-audit-point-reads",
                condition_expression=audit_condition,
            ),
            RecoveryRolePolicy(
                role_id="marketBriefing.telegramRecoveryEvidence",
                purpose="transport_response_evidence_create_and_point_read",
                permissions=list(_EVIDENCE_PERMISSIONS),
                condition_title="telegram-recovery-evidence-exact-prefix",
                condition_expression=evidence_condition,
            ),
            RecoveryRolePolicy(
                role_id="marketBriefing.telegramAuditRepair",
                purpose="audit_repair_intent_claim_and_receipt_create_point_read",
                permissions=list(_EVIDENCE_PERMISSIONS),
                condition_title="telegram-audit-repair-exact-prefixes",
                condition_expression=repair_condition,
            ),
        ],
        artifact_point_reads=[
            f"{context.recovery_prefix}catalog.json",
            f"{context.recovery_prefix}cases/{{case_id}}.json",
            f"{context.recovery_prefix}owners/{{sha256_digest}}.json",
            (
                f"{context.recovery_prefix}cases/{{case_id}}/events/"
                "{sequence_8_digit}.json"
            ),
            (f"{context.audit_prefix}{{case_id}}/events/{{sha256_digest}}.json"),
            (f"{context.audit_recovery_prefix}{{case_id}}/{{sha256_digest}}.json"),
            (
                f"{_EVIDENCE_PREFIX}{{case_id}}/attempts/{{attempt_id}}/parts/"
                "{part_index_and_id}.json"
            ),
            f"{_REPAIR_PREFIXES[0]}{{sha256_digest}}.json",
            f"{_REPAIR_PREFIXES[1]}{{sha256_digest}}.json",
            f"{_REPAIR_PREFIXES[2]}{{sha256_digest}}.json",
        ],
        wildcard_resources=False,
    )


def _prefix_condition(bucket: str, prefixes: tuple[str, ...]) -> str:
    expressions = tuple(
        f"resource.name.startsWith('projects/_/buckets/{bucket}/objects/{prefix}')"
        for prefix in prefixes
    )
    return " || ".join(expressions)
