from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum, unique
from typing import Final

from .telegram_recovery_audit_models import AuditFailureCode
from .telegram_recovery_audit_projection import (
    AuditIntegrity,
    RecoveryCaseProjection,
    SafeRecoveryHistoryItem,
)
from .telegram_recovery_audit_summary import AttemptCertainty, RecoveryNextAction
from .telegram_recovery_identities import ActorRefDigest, CaseId, TelegramMessageId
from .telegram_recovery_view import CaseState


@unique
class DashboardRecoveryState(StrEnum):
    ACTION_REQUIRED = "ACTION_REQUIRED"
    EXECUTING = "EXECUTING"
    RETRY_WAIT = "RETRY_WAIT"
    RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"
    RECOVERED = "RECOVERED"
    CLOSED = "CLOSED"


_DASHBOARD_STATES: Final = {
    CaseState.ACTION_REQUIRED: DashboardRecoveryState.ACTION_REQUIRED,
    CaseState.APPROVAL_PENDING: DashboardRecoveryState.ACTION_REQUIRED,
    CaseState.EXECUTING: DashboardRecoveryState.EXECUTING,
    CaseState.RETRY_WAIT: DashboardRecoveryState.RETRY_WAIT,
    CaseState.RECONCILIATION_REQUIRED: DashboardRecoveryState.RECONCILIATION_REQUIRED,
    CaseState.RECOVERED: DashboardRecoveryState.RECOVERED,
    CaseState.CLOSED: DashboardRecoveryState.CLOSED,
}


@dataclass(frozen=True, slots=True)
class DashboardRecoveryStatus:
    case_id: CaseId
    integrity: AuditIntegrity
    state: DashboardRecoveryState | None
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
    actor_pseudonym: str | None
    attempt_latencies_ms: tuple[int, ...]
    reason_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RecoveryReasonCount:
    code: str
    count: int


@dataclass(frozen=True, slots=True)
class DashboardRecoveryMetrics:
    action_required: int
    executing: int
    retry_wait: int
    reconciliation_required: int
    recovered: int
    closed: int
    integrity_unavailable: int
    attempts: int
    confirmations: int
    unknowns: int
    stale_reasons: int
    conflict_reasons: int
    outage_reasons: int
    api_call_cases: int
    attempt_latency_ms_total: int
    reason_counts: tuple[RecoveryReasonCount, ...]


def build_dashboard_recovery_status(
    projection: RecoveryCaseProjection,
) -> DashboardRecoveryStatus:
    actor = projection.actor_ref_digest
    return DashboardRecoveryStatus(
        case_id=projection.case_id,
        integrity=projection.integrity,
        state=_dashboard_state(projection.state),
        next_action=projection.next_action,
        attempt_certainty=projection.attempt_certainty,
        history=projection.history,
        attempt_count=projection.attempt_count,
        confirmation_count=projection.confirmation_count,
        unknown_count=projection.unknown_count,
        api_call_performed=projection.api_call_performed,
        message_ids=projection.message_ids,
        retry_at=projection.retry_at,
        actor_ref_digest=actor,
        actor_pseudonym=None if actor is None else f"actor-{actor[:12]}",
        attempt_latencies_ms=projection.attempt_latencies_ms,
        reason_codes=projection.reason_codes,
    )


def summarize_dashboard_recovery_statuses(
    statuses: tuple[DashboardRecoveryStatus, ...],
) -> DashboardRecoveryMetrics:
    states: Counter[DashboardRecoveryState] = Counter()
    reasons: Counter[str] = Counter()
    integrity_unavailable = 0
    attempts = 0
    confirmations = 0
    unknowns = 0
    api_call_cases = 0
    latency_total = 0
    for status in statuses:
        if status.integrity is AuditIntegrity.UNAVAILABLE:
            integrity_unavailable += 1
        if status.state is not None:
            states[status.state] += 1
        attempts += status.attempt_count
        confirmations += status.confirmation_count
        unknowns += status.unknown_count
        api_call_cases += int(status.api_call_performed)
        latency_total += sum(status.attempt_latencies_ms)
        reasons.update(status.reason_codes)
    return DashboardRecoveryMetrics(
        action_required=states[DashboardRecoveryState.ACTION_REQUIRED],
        executing=states[DashboardRecoveryState.EXECUTING],
        retry_wait=states[DashboardRecoveryState.RETRY_WAIT],
        reconciliation_required=states[DashboardRecoveryState.RECONCILIATION_REQUIRED],
        recovered=states[DashboardRecoveryState.RECOVERED],
        closed=states[DashboardRecoveryState.CLOSED],
        integrity_unavailable=integrity_unavailable,
        attempts=attempts,
        confirmations=confirmations,
        unknowns=unknowns,
        stale_reasons=reasons[AuditFailureCode.STALE_INTENT.value],
        conflict_reasons=reasons[AuditFailureCode.APPEND_CONFLICT.value],
        outage_reasons=reasons[AuditFailureCode.STORE_OUTAGE.value],
        api_call_cases=api_call_cases,
        attempt_latency_ms_total=latency_total,
        reason_counts=tuple(
            RecoveryReasonCount(code, count)
            for code, count in sorted(reasons.items())
            if code not in {item.value for item in AuditFailureCode}
        ),
    )


def _dashboard_state(state: CaseState | None) -> DashboardRecoveryState | None:
    if state is None:
        return None
    return _DASHBOARD_STATES[state]
