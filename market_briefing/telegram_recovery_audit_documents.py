from __future__ import annotations

import hashlib
from dataclasses import dataclass
from enum import StrEnum, unique
from typing import Literal

from .telegram_recovery_identities import (
    ActorRefDigest,
    ApprovalId,
    AttemptId,
    CaseId,
    EventId,
    EventSequence,
    LeaseId,
    OriginId,
    ReconciliationId,
    TelegramMessageId,
    UtcDatetime,
)
from .telegram_recovery_origin import PartReference
from .telegram_recovery_transport import SendCertainty


@unique
class AuditEventKind(StrEnum):
    CASE = "CASE"
    REQUEST = "REQUEST"
    PREVIEW = "PREVIEW"
    INTENT = "INTENT"
    ACTOR_DECISION = "ACTOR_DECISION"
    TARGET_CHECK_STARTED = "TARGET_CHECK_STARTED"
    TARGET_CHECK_PASSED = "TARGET_CHECK_PASSED"
    APPROVAL = "APPROVAL"
    LEASE = "LEASE"
    FENCE = "FENCE"
    PREPARED = "PREPARED"
    CALL_STARTED = "CALL_STARTED"
    OUTCOME = "OUTCOME"
    RETRY_GATE = "RETRY_GATE"
    RECONCILIATION = "RECONCILIATION"
    STALE = "STALE"
    CLOSE = "CLOSE"
    FAILURE = "FAILURE"
    REPAIR = "REPAIR"


@unique
class AuditFailureCode(StrEnum):
    STALE_INTENT = "stale_intent"
    APPEND_CONFLICT = "audit_append_conflict"
    STORE_OUTAGE = "audit_store_outage"
    RECORD_CORRUPT = "audit_record_corrupt"
    RECORD_MISSING = "audit_record_missing"


@dataclass(frozen=True, slots=True)
class RecoveryAuditEventDocument:
    schema_version: Literal["telegram_recovery_audit_event.v1"]
    audit_event_id: str
    audit_kind: AuditEventKind
    source_event_type: str
    case_id: CaseId
    origin_id: OriginId
    event_revision: EventSequence
    source_event_id: EventId
    recorded_at: UtcDatetime
    part: PartReference | None
    actor_ref_digest: ActorRefDigest | None
    approval_id: ApprovalId | None
    lease_id: LeaseId | None
    fence_id: LeaseId | None
    attempt_id: AttemptId | None
    reconciliation_id: ReconciliationId | None
    attempt_certainty: SendCertainty | None
    api_call_performed: bool
    telegram_message_id: TelegramMessageId | None
    retry_at: UtcDatetime | None
    reason_code: str | None


@dataclass(frozen=True, slots=True)
class RecoveryAuditFailureDocument:
    schema_version: Literal["telegram_recovery_audit_failure.v1"]
    failure_id: str
    case_id: CaseId
    origin_id: OriginId
    event_revision: EventSequence
    source_event_id: EventId
    recorded_at: UtcDatetime
    failure_code: AuditFailureCode


def build_failure_audit_document(
    event: RecoveryAuditEventDocument,
    failure_code: AuditFailureCode,
) -> RecoveryAuditFailureDocument:
    seed = f"failure:{event.audit_event_id}:{failure_code.value}"
    return RecoveryAuditFailureDocument(
        "telegram_recovery_audit_failure.v1",
        hashlib.sha256(seed.encode()).hexdigest(),
        event.case_id,
        event.origin_id,
        event.event_revision,
        event.source_event_id,
        event.recorded_at,
        failure_code,
    )


def audit_document_identity(document: RecoveryAuditEventDocument) -> str:
    values = (
        document.schema_version,
        document.audit_kind.value,
        document.source_event_type,
        str(document.case_id),
        str(document.origin_id),
        str(int(document.event_revision)),
        str(document.source_event_id),
        document.recorded_at.isoformat(),
        _part_identity(document.part),
        str(document.actor_ref_digest or ""),
        str(document.approval_id or ""),
        str(document.lease_id or ""),
        str(document.fence_id or ""),
        str(document.attempt_id or ""),
        str(document.reconciliation_id or ""),
        "" if document.attempt_certainty is None else document.attempt_certainty.value,
        str(int(document.api_call_performed)),
        ""
        if document.telegram_message_id is None
        else str(int(document.telegram_message_id)),
        "" if document.retry_at is None else document.retry_at.isoformat(),
        document.reason_code or "",
    )
    return hashlib.sha256("\x1f".join(values).encode()).hexdigest()


def _part_identity(part: PartReference | None) -> str:
    if part is None:
        return ""
    return f"{part.part_id}:{int(part.part_index)}"
