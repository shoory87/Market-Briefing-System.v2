from __future__ import annotations

from dataclasses import dataclass, replace
from typing import assert_never

from .telegram_recovery_audit_documents import (
    AuditEventKind,
    RecoveryAuditEventDocument,
    audit_document_identity,
)
from .telegram_recovery_events import (
    ApprovalGrantedEvent,
    ApprovalRequestedEvent,
    AttemptPreparedEvent,
    CaseOpenedEvent,
    LeaseAcquiredEvent,
    PartRetryableFailureEvent,
    PartSentEvent,
    PartTerminalFailureEvent,
    PartUnknownEvent,
    RecoveryEvent,
    RemoteSentAttestedEvent,
)
from .telegram_recovery_identities import (
    ActorRefDigest,
    ApprovalId,
    AttemptId,
    LeaseId,
    ReconciliationId,
    TelegramMessageId,
    UtcDatetime,
)
from .telegram_recovery_origin import PartReference
from .telegram_recovery_transport import SendCertainty


@dataclass(frozen=True, slots=True)
class _AuditBindings:
    kind: AuditEventKind
    part: PartReference | None = None
    actor: ActorRefDigest | None = None
    approval: ApprovalId | None = None
    lease: LeaseId | None = None
    attempt: AttemptId | None = None
    reconciliation: ReconciliationId | None = None
    certainty: SendCertainty | None = None
    api_call: bool = False
    message_id: TelegramMessageId | None = None
    retry_at: UtcDatetime | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class _Outcome:
    certainty: SendCertainty
    message_id: TelegramMessageId | None = None
    retry_at: UtcDatetime | None = None
    reason: str | None = None


def build_event_audit_document(event: RecoveryEvent) -> RecoveryAuditEventDocument:
    match event:
        case CaseOpenedEvent():
            binding = _AuditBindings(AuditEventKind.CASE)
        case ApprovalRequestedEvent():
            binding = _AuditBindings(
                AuditEventKind.REQUEST,
                event.part,
                event.actor_ref_digest,
                event.approval_id,
            )
        case ApprovalGrantedEvent():
            binding = _AuditBindings(
                AuditEventKind.APPROVAL,
                event.part,
                event.actor_ref_digest,
                event.approval_id,
            )
        case LeaseAcquiredEvent():
            binding = _AuditBindings(
                AuditEventKind.LEASE,
                event.part,
                approval=event.approval_id,
                lease=event.lease_id,
            )
        case AttemptPreparedEvent():
            binding = _attempt_binding(AuditEventKind.PREPARED, event)
        case PartSentEvent():
            binding = _outcome_binding(
                event, _Outcome(SendCertainty.SENT, event.telegram_message_id)
            )
        case PartRetryableFailureEvent():
            binding = _outcome_binding(
                event,
                _Outcome(
                    SendCertainty.DEFINITELY_NOT_SENT,
                    retry_at=event.not_before,
                    reason="retryable_failure",
                ),
            )
        case PartTerminalFailureEvent():
            binding = _outcome_binding(
                event,
                _Outcome(
                    SendCertainty.DEFINITELY_NOT_SENT,
                    reason=event.failure_code,
                ),
            )
        case PartUnknownEvent():
            binding = _outcome_binding(
                event,
                _Outcome(SendCertainty.UNKNOWN, reason=event.uncertainty_code),
            )
        case RemoteSentAttestedEvent():
            binding = _AuditBindings(
                AuditEventKind.RECONCILIATION,
                event.part,
                event.actor_ref_digest,
                attempt=event.attempt_id,
                reconciliation=event.reconciliation_id,
                certainty=SendCertainty.SENT,
                message_id=event.telegram_message_id,
            )
        case remaining:
            if remaining.event_type == "CASE_CLOSED":
                return _build_document(
                    event,
                    _AuditBindings(
                        AuditEventKind.CLOSE,
                        reason=remaining.close_code,
                    ),
                )
            assert_never(remaining)
    return _build_document(event, binding)


def build_call_started_audit_document(
    event: AttemptPreparedEvent,
) -> RecoveryAuditEventDocument:
    return _build_document(
        event,
        _attempt_binding(AuditEventKind.CALL_STARTED, event, api_call=True),
    )


def build_call_started_stage(
    source: RecoveryAuditEventDocument,
) -> RecoveryAuditEventDocument:
    staged = replace(
        source,
        audit_event_id="0" * 64,
        audit_kind=AuditEventKind.CALL_STARTED,
        api_call_performed=True,
    )
    return replace(staged, audit_event_id=audit_document_identity(staged))


def build_stage_audit_document(
    source: RecoveryAuditEventDocument,
    kind: AuditEventKind,
) -> RecoveryAuditEventDocument:
    staged = replace(source, audit_event_id="0" * 64, audit_kind=kind)
    return replace(staged, audit_event_id=audit_document_identity(staged))


def _build_document(
    event: RecoveryEvent,
    binding: _AuditBindings,
) -> RecoveryAuditEventDocument:
    document = RecoveryAuditEventDocument(
        "telegram_recovery_audit_event.v1",
        "0" * 64,
        binding.kind,
        event.event_type,
        event.case_id,
        event.origin_id,
        event.sequence,
        event.event_id,
        event.occurred_at,
        binding.part,
        binding.actor,
        binding.approval,
        binding.lease,
        binding.lease,
        binding.attempt,
        binding.reconciliation,
        binding.certainty,
        binding.api_call,
        binding.message_id,
        binding.retry_at,
        binding.reason,
    )
    return replace(document, audit_event_id=audit_document_identity(document))


def _attempt_binding(
    kind: AuditEventKind,
    event: AttemptPreparedEvent,
    *,
    api_call: bool = False,
) -> _AuditBindings:
    return _AuditBindings(
        kind,
        event.part,
        approval=event.approval_id,
        lease=event.lease_id,
        attempt=event.attempt_id,
        api_call=api_call,
    )


def _outcome_binding(
    event: PartSentEvent
    | PartRetryableFailureEvent
    | PartTerminalFailureEvent
    | PartUnknownEvent,
    outcome: _Outcome,
) -> _AuditBindings:
    return _AuditBindings(
        AuditEventKind.OUTCOME,
        event.part,
        approval=event.approval_id,
        lease=event.lease_id,
        attempt=event.attempt_id,
        certainty=outcome.certainty,
        api_call=True,
        message_id=outcome.message_id,
        retry_at=outcome.retry_at,
        reason=outcome.reason,
    )
