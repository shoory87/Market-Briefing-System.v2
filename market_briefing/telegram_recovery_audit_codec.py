from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typing_extensions import override

from .strict_json import StrictJsonError, require_strict_json
from .telegram_recovery_audit_models import (
    AuditEventKind,
    AuditFailureCode,
    RecoveryAuditEventDocument,
    RecoveryAuditFailureDocument,
)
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

_MODEL_CONFIG: Final = ConfigDict(
    extra="forbid",
    frozen=True,
    hide_input_in_errors=True,
)
_DIGEST: Final = r"^[0-9a-f]{64}$"
_ID: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
_CODE: Final = r"^[a-z][a-z0-9_]{0,63}$"
MAX_RECOVERY_AUDIT_EVENT_BYTES: Final = 8_192
MAX_RECOVERY_AUDIT_FAILURE_BYTES: Final = 2_048


class _AuditEventPayload(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    schema_version: Literal["telegram_recovery_audit_event.v1"]
    audit_event_id: str = Field(pattern=_DIGEST)
    audit_kind: AuditEventKind
    source_event_type: str = Field(pattern=r"^[A-Z][A-Z_]{2,63}$")
    case_id: CaseId = Field(pattern=_ID)
    origin_id: OriginId = Field(pattern=_ID)
    event_revision: EventSequence = Field(strict=True, ge=1)
    source_event_id: EventId = Field(pattern=_ID)
    recorded_at: UtcDatetime
    part: PartReference | None = None
    actor_ref_digest: ActorRefDigest | None = Field(default=None, pattern=_DIGEST)
    approval_id: ApprovalId | None = Field(default=None, pattern=_ID)
    lease_id: LeaseId | None = Field(default=None, pattern=_ID)
    fence_id: LeaseId | None = Field(default=None, pattern=_ID)
    attempt_id: AttemptId | None = Field(default=None, pattern=_ID)
    reconciliation_id: ReconciliationId | None = Field(default=None, pattern=_ID)
    attempt_certainty: SendCertainty | None = None
    api_call_performed: bool
    telegram_message_id: TelegramMessageId | None = Field(
        default=None, strict=True, gt=0
    )
    retry_at: UtcDatetime | None = None
    reason_code: str | None = Field(default=None, pattern=_CODE)


class _AuditFailurePayload(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    schema_version: Literal["telegram_recovery_audit_failure.v1"]
    failure_id: str = Field(pattern=_DIGEST)
    case_id: CaseId = Field(pattern=_ID)
    origin_id: OriginId = Field(pattern=_ID)
    event_revision: EventSequence = Field(strict=True, ge=1)
    source_event_id: EventId = Field(pattern=_ID)
    recorded_at: UtcDatetime
    failure_code: AuditFailureCode


@dataclass(frozen=True, slots=True)
class RecoveryAuditParseError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def parse_audit_document(payload: bytes) -> RecoveryAuditEventDocument:
    parsed = _try_parse_event(payload)
    if parsed is None:
        raise RecoveryAuditParseError("audit_document_invalid") from None
    return RecoveryAuditEventDocument(
        parsed.schema_version,
        parsed.audit_event_id,
        parsed.audit_kind,
        parsed.source_event_type,
        parsed.case_id,
        parsed.origin_id,
        parsed.event_revision,
        parsed.source_event_id,
        parsed.recorded_at,
        parsed.part,
        parsed.actor_ref_digest,
        parsed.approval_id,
        parsed.lease_id,
        parsed.fence_id,
        parsed.attempt_id,
        parsed.reconciliation_id,
        parsed.attempt_certainty,
        parsed.api_call_performed,
        parsed.telegram_message_id,
        parsed.retry_at,
        parsed.reason_code,
    )


def serialize_audit_document(document: RecoveryAuditEventDocument) -> bytes:
    payload = _try_event_payload(document)
    if payload is None:
        raise RecoveryAuditParseError("audit_document_invalid") from None
    return payload.model_dump_json().encode()


def parse_audit_failure(payload: bytes) -> RecoveryAuditFailureDocument:
    try:
        require_strict_json(payload, max_bytes=MAX_RECOVERY_AUDIT_FAILURE_BYTES)
        parsed = _AuditFailurePayload.model_validate_json(payload)
    except (StrictJsonError, ValidationError):
        raise RecoveryAuditParseError("audit_failure_invalid") from None
    return RecoveryAuditFailureDocument(
        parsed.schema_version,
        parsed.failure_id,
        parsed.case_id,
        parsed.origin_id,
        parsed.event_revision,
        parsed.source_event_id,
        parsed.recorded_at,
        parsed.failure_code,
    )


def serialize_audit_failure(document: RecoveryAuditFailureDocument) -> bytes:
    payload = _try_failure_payload(document)
    if payload is None:
        raise RecoveryAuditParseError("audit_failure_invalid") from None
    return payload.model_dump_json().encode()


def _try_parse_event(payload: bytes) -> _AuditEventPayload | None:
    try:
        require_strict_json(payload, max_bytes=MAX_RECOVERY_AUDIT_EVENT_BYTES)
        return _AuditEventPayload.model_validate_json(payload)
    except (StrictJsonError, ValidationError):
        return None


def _try_event_payload(
    document: RecoveryAuditEventDocument,
) -> _AuditEventPayload | None:
    try:
        return _AuditEventPayload(
            schema_version=document.schema_version,
            audit_event_id=document.audit_event_id,
            audit_kind=document.audit_kind,
            source_event_type=document.source_event_type,
            case_id=document.case_id,
            origin_id=document.origin_id,
            event_revision=document.event_revision,
            source_event_id=document.source_event_id,
            recorded_at=document.recorded_at,
            part=document.part,
            actor_ref_digest=document.actor_ref_digest,
            approval_id=document.approval_id,
            lease_id=document.lease_id,
            fence_id=document.fence_id,
            attempt_id=document.attempt_id,
            reconciliation_id=document.reconciliation_id,
            attempt_certainty=document.attempt_certainty,
            api_call_performed=document.api_call_performed,
            telegram_message_id=document.telegram_message_id,
            retry_at=document.retry_at,
            reason_code=document.reason_code,
        )
    except ValidationError:
        return None


def _try_failure_payload(
    document: RecoveryAuditFailureDocument,
) -> _AuditFailurePayload | None:
    try:
        return _AuditFailurePayload(
            schema_version=document.schema_version,
            failure_id=document.failure_id,
            case_id=document.case_id,
            origin_id=document.origin_id,
            event_revision=document.event_revision,
            source_event_id=document.source_event_id,
            recorded_at=document.recorded_at,
            failure_code=document.failure_code,
        )
    except ValidationError:
        return None
