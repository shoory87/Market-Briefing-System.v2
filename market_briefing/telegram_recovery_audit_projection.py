from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum, unique
from typing import TypedDict

from .telegram_recovery_audit_models import (
    AuditEventKind,
    AuditFailureCode,
    RecoveryAuditEventDocument,
    RecoveryAuditFailureDocument,
)
from .telegram_recovery_audit_summary import (
    AttemptCertainty,
    RecoveryNextAction,
    attempt_certainty,
    attempt_latencies,
    latest_actor,
    recovery_next_action,
    safe_reason_codes,
)
from .telegram_recovery_audit_validation import verify_recovery_audit
from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_events import ApprovalGrantedEvent, AttemptPreparedEvent
from .telegram_recovery_identities import ActorRefDigest, CaseId, TelegramMessageId
from .telegram_recovery_reducer import replay_recovery
from .telegram_recovery_view import CaseState, PartStatus


@unique
class AuditIntegrity(StrEnum):
    VERIFIED = "VERIFIED"
    UNAVAILABLE = "UNAVAILABLE"


class SafeProjectionJson(TypedDict):
    case_id: str
    integrity: str
    state: str | None
    event_count: int
    attempt_count: int
    confirmation_count: int
    api_call_performed: bool
    message_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class SafeRecoveryHistoryItem:
    event_revision: int
    event_type: str
    audit_kind: str
    occurred_at: str
    reason_code: str | None


@dataclass(frozen=True, slots=True)
class RecoveryCaseProjection:
    case_id: CaseId
    integrity: AuditIntegrity
    state: CaseState | None
    next_action: RecoveryNextAction | None
    attempt_certainty: AttemptCertainty
    history: tuple[SafeRecoveryHistoryItem, ...]
    attempt_count: int
    confirmation_count: int
    unknown_count: int
    api_call_performed: bool
    message_ids: tuple[TelegramMessageId, ...]
    retry_at: str | None
    actor_ref_digest: ActorRefDigest | None
    attempt_latencies_ms: tuple[int, ...]
    reason_codes: tuple[str, ...]

    def to_safe_dict(self) -> SafeProjectionJson:
        return {
            "case_id": self.case_id,
            "integrity": self.integrity.value,
            "state": None if self.state is None else self.state.value,
            "event_count": len(self.history),
            "attempt_count": self.attempt_count,
            "confirmation_count": self.confirmation_count,
            "api_call_performed": self.api_call_performed,
            "message_ids": tuple(int(value) for value in self.message_ids),
        }


def project_recovery_case(
    envelope: TelegramRecoveryEnvelope,
    audit_events: tuple[RecoveryAuditEventDocument, ...],
    failures: tuple[RecoveryAuditFailureDocument, ...] = (),
) -> RecoveryCaseProjection:
    failure_code = verify_recovery_audit(envelope, audit_events, failures)
    if failure_code is not None:
        return _unavailable(envelope.case_id, failure_code)
    view = replay_recovery(envelope)
    call_started = any(
        item.audit_kind is AuditEventKind.CALL_STARTED for item in audit_events
    )
    unresolved_started = call_started and view.prepared_attempt is not None
    state = CaseState.RECONCILIATION_REQUIRED if unresolved_started else view.state
    return RecoveryCaseProjection(
        case_id=envelope.case_id,
        integrity=AuditIntegrity.VERIFIED,
        state=state,
        next_action=recovery_next_action(state),
        attempt_certainty=attempt_certainty(view, unresolved_started),
        history=tuple(_history(item) for item in audit_events),
        attempt_count=sum(
            isinstance(event, AttemptPreparedEvent) for event in envelope.events
        ),
        confirmation_count=sum(
            isinstance(event, ApprovalGrantedEvent) for event in envelope.events
        ),
        unknown_count=sum(part.status is PartStatus.UNKNOWN for part in view.parts),
        api_call_performed=any(item.api_call_performed for item in audit_events),
        message_ids=tuple(
            part.telegram_message_id
            for part in view.parts
            if part.telegram_message_id is not None
        ),
        retry_at=(
            None if view.retry_gate is None else view.retry_gate.not_before.isoformat()
        ),
        actor_ref_digest=latest_actor(audit_events),
        attempt_latencies_ms=attempt_latencies(audit_events),
        reason_codes=safe_reason_codes(audit_events, failures),
    )


def _unavailable(
    case_id: CaseId,
    reason: AuditFailureCode,
) -> RecoveryCaseProjection:
    return RecoveryCaseProjection(
        case_id=case_id,
        integrity=AuditIntegrity.UNAVAILABLE,
        state=None,
        next_action=None,
        attempt_certainty=AttemptCertainty.UNKNOWN,
        history=(),
        attempt_count=0,
        confirmation_count=0,
        unknown_count=0,
        api_call_performed=False,
        message_ids=(),
        retry_at=None,
        actor_ref_digest=None,
        attempt_latencies_ms=(),
        reason_codes=(reason.value,),
    )


def _history(document: RecoveryAuditEventDocument) -> SafeRecoveryHistoryItem:
    return SafeRecoveryHistoryItem(
        event_revision=int(document.event_revision),
        event_type=document.source_event_type,
        audit_kind=document.audit_kind.value,
        occurred_at=document.recorded_at.isoformat(),
        reason_code=document.reason_code,
    )
