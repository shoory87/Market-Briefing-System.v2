from __future__ import annotations

from datetime import datetime
from enum import StrEnum, unique
from typing import Final

from .telegram_recovery_audit_models import (
    AuditEventKind,
    RecoveryAuditEventDocument,
    RecoveryAuditFailureDocument,
)
from .telegram_recovery_audit_rules import is_outcome_kind, is_prepared_kind
from .telegram_recovery_identities import ActorRefDigest
from .telegram_recovery_view import CaseState, RecoveryView


@unique
class AttemptCertainty(StrEnum):
    NOT_APPLICABLE = "NOT_APPLICABLE"
    PROVEN_UNATTEMPTED = "PROVEN_UNATTEMPTED"
    DEFINITELY_NOT_SENT = "DEFINITELY_NOT_SENT"
    SENT = "SENT"
    UNKNOWN = "UNKNOWN"


@unique
class RecoveryNextAction(StrEnum):
    REQUEST_APPROVAL = "REQUEST_APPROVAL"
    WAIT_FOR_RETRY = "WAIT_FOR_RETRY"
    MONITOR_EXECUTION = "MONITOR_EXECUTION"
    RECONCILE_REMOTE_OUTCOME = "RECONCILE_REMOTE_OUTCOME"
    NONE = "NONE"


_NEXT_ACTIONS: Final = {
    CaseState.ACTION_REQUIRED: RecoveryNextAction.REQUEST_APPROVAL,
    CaseState.APPROVAL_PENDING: RecoveryNextAction.REQUEST_APPROVAL,
    CaseState.EXECUTING: RecoveryNextAction.MONITOR_EXECUTION,
    CaseState.RETRY_WAIT: RecoveryNextAction.WAIT_FOR_RETRY,
    CaseState.RECONCILIATION_REQUIRED: RecoveryNextAction.RECONCILE_REMOTE_OUTCOME,
    CaseState.RECOVERED: RecoveryNextAction.NONE,
    CaseState.CLOSED: RecoveryNextAction.NONE,
}
_CERTAINTIES: Final = {
    CaseState.ACTION_REQUIRED: AttemptCertainty.PROVEN_UNATTEMPTED,
    CaseState.APPROVAL_PENDING: AttemptCertainty.PROVEN_UNATTEMPTED,
    CaseState.EXECUTING: AttemptCertainty.PROVEN_UNATTEMPTED,
    CaseState.RETRY_WAIT: AttemptCertainty.DEFINITELY_NOT_SENT,
    CaseState.RECONCILIATION_REQUIRED: AttemptCertainty.UNKNOWN,
    CaseState.RECOVERED: AttemptCertainty.SENT,
    CaseState.CLOSED: AttemptCertainty.DEFINITELY_NOT_SENT,
}
_REASON_KINDS: Final = frozenset((AuditEventKind.OUTCOME, AuditEventKind.CLOSE))


def recovery_next_action(state: CaseState) -> RecoveryNextAction:
    return _NEXT_ACTIONS[state]


def attempt_certainty(
    view: RecoveryView,
    unresolved_started: bool,
) -> AttemptCertainty:
    if unresolved_started:
        return AttemptCertainty.UNKNOWN
    return _CERTAINTIES[view.state]


def latest_actor(
    documents: tuple[RecoveryAuditEventDocument, ...],
) -> ActorRefDigest | None:
    for document in reversed(documents):
        if document.actor_ref_digest is not None:
            return document.actor_ref_digest
    return None


def attempt_latencies(
    documents: tuple[RecoveryAuditEventDocument, ...],
) -> tuple[int, ...]:
    prepared_at: dict[str, datetime] = {}
    latencies: list[int] = []
    for document in documents:
        attempt_id = document.attempt_id
        if attempt_id is None:
            continue
        if is_prepared_kind(document.audit_kind):
            prepared_at[str(attempt_id)] = document.recorded_at
        elif is_outcome_kind(document.audit_kind):
            started = prepared_at.get(str(attempt_id))
            if started is not None:
                elapsed = document.recorded_at - started
                latencies.append(int(elapsed.total_seconds() * 1_000))
    return tuple(latencies)


def safe_reason_codes(
    documents: tuple[RecoveryAuditEventDocument, ...],
    failures: tuple[RecoveryAuditFailureDocument, ...],
) -> tuple[str, ...]:
    reasons = [
        document.reason_code
        for document in documents
        if document.reason_code is not None and document.audit_kind in _REASON_KINDS
    ]
    reasons.extend(item.failure_code.value for item in failures)
    return tuple(reasons)
