from __future__ import annotations

from typing import Final

from .telegram_recovery_audit_models import (
    AuditEventKind,
    RecoveryAuditEventDocument,
)
from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_events import RecoveryEvent

_CANONICAL_KINDS: Final = frozenset(
    (
        AuditEventKind.CASE,
        AuditEventKind.REQUEST,
        AuditEventKind.APPROVAL,
        AuditEventKind.LEASE,
        AuditEventKind.PREPARED,
        AuditEventKind.OUTCOME,
        AuditEventKind.RECONCILIATION,
        AuditEventKind.CLOSE,
    )
)
_SUPPLEMENTAL_SOURCES: Final = {
    AuditEventKind.PREVIEW: frozenset((AuditEventKind.REQUEST,)),
    AuditEventKind.INTENT: frozenset((AuditEventKind.REQUEST,)),
    AuditEventKind.ACTOR_DECISION: frozenset((AuditEventKind.APPROVAL,)),
    AuditEventKind.TARGET_CHECK_STARTED: frozenset((AuditEventKind.APPROVAL,)),
    AuditEventKind.TARGET_CHECK_PASSED: frozenset((AuditEventKind.APPROVAL,)),
    AuditEventKind.FENCE: frozenset((AuditEventKind.LEASE,)),
    AuditEventKind.RETRY_GATE: frozenset((AuditEventKind.OUTCOME,)),
    AuditEventKind.STALE: frozenset((AuditEventKind.REQUEST, AuditEventKind.APPROVAL)),
    AuditEventKind.FAILURE: frozenset((AuditEventKind.OUTCOME, AuditEventKind.CLOSE)),
    AuditEventKind.REPAIR: _CANONICAL_KINDS,
}


def is_call_started_kind(kind: AuditEventKind) -> bool:
    return kind in frozenset((AuditEventKind.CALL_STARTED,))


def is_canonical_kind(kind: AuditEventKind) -> bool:
    return kind in _CANONICAL_KINDS


def is_outcome_kind(kind: AuditEventKind) -> bool:
    return kind in frozenset((AuditEventKind.OUTCOME,))


def is_prepared_kind(kind: AuditEventKind) -> bool:
    return kind in frozenset((AuditEventKind.PREPARED,))


def supplemental_allowed(
    source: RecoveryAuditEventDocument,
    kind: AuditEventKind,
) -> bool:
    allowed_sources = _SUPPLEMENTAL_SOURCES.get(kind, frozenset())
    retry_gate_ready = (
        kind is not AuditEventKind.RETRY_GATE or source.retry_at is not None
    )
    return source.audit_kind in allowed_sources and retry_gate_ready


def attempt_binding_matches(
    prepared: RecoveryAuditEventDocument,
    candidate: RecoveryAuditEventDocument,
) -> bool:
    return (
        candidate.approval_id == prepared.approval_id
        and candidate.lease_id == prepared.lease_id
        and candidate.fence_id == prepared.fence_id
        and candidate.attempt_id == prepared.attempt_id
        and candidate.part == prepared.part
    )


def audit_header_matches(
    envelope: TelegramRecoveryEnvelope,
    source: RecoveryEvent,
    document: RecoveryAuditEventDocument,
) -> bool:
    return (
        document.case_id == envelope.case_id
        and document.origin_id == envelope.origin.origin_id
        and document.source_event_id == source.event_id
        and document.source_event_type == source.event_type
        and document.event_revision == source.sequence
        and document.recorded_at == source.occurred_at
    )
