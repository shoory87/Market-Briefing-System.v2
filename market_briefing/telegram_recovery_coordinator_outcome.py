from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .telegram_recovery_coordinator_events import (
    RecoveryAttemptAuthority,
    RecoveryAttemptEventContext,
)
from .telegram_recovery_coordinator_models import (
    RecoveryCoordinatorResult,
    RecoveryCoordinatorStatus,
)
from .telegram_recovery_coordinator_outcome_events import build_attempt_outcome
from .telegram_recovery_coordinator_store import (
    RecoveryCaseUpdate,
    RecoveryCoordinatorStore,
)
from .telegram_recovery_identities import CaseId
from .telegram_recovery_reducer import replay_recovery
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
    StoredRecoveryCase,
)
from .telegram_recovery_target_capture import RecoveryTargetCapture
from .telegram_recovery_transport import TelegramRecoveryTransportResult
from .telegram_recovery_view import CaseState, PartStatus, RecoveryView


@dataclass(frozen=True, slots=True)
class RecoveryOutcomeCommit:
    authority: RecoveryAttemptAuthority
    result: TelegramRecoveryTransportResult
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class RecoveryPreparedWindow:
    authority: RecoveryAttemptAuthority
    target: RecoveryTargetCapture
    now: datetime


def persist_recovery_outcome(
    store: RecoveryCoordinatorStore,
    prepared: StoredRecoveryCase,
    commit: RecoveryOutcomeCommit,
) -> StoredRecoveryCase | None:
    event = build_attempt_outcome(
        RecoveryAttemptEventContext(prepared, commit.authority, commit.occurred_at),
        commit.result,
    )
    try:
        return store.compare_and_swap_events(RecoveryCaseUpdate(prepared, (event,)))
    except (RecoveryStoreNotFoundError, RecoveryStoreUnavailableError):
        return None
    except RecoveryStoreConflictError:
        return _rebase_recovery_outcome(store, prepared, commit)


def _rebase_recovery_outcome(
    store: RecoveryCoordinatorStore,
    prepared: StoredRecoveryCase,
    commit: RecoveryOutcomeCommit,
) -> StoredRecoveryCase | None:
    try:
        current = store.read_case(prepared.envelope.case_id)
        view = replay_recovery(current.envelope)
    except (
        RecoveryStoreNotFoundError,
        RecoveryStoreUnavailableError,
        RecoveryTransitionError,
    ):
        return None
    active = view.prepared_attempt
    if active is None or active.attempt_id != commit.authority.attempt_id:
        return current
    rebased = build_attempt_outcome(
        RecoveryAttemptEventContext(current, commit.authority, commit.occurred_at),
        commit.result,
    )
    try:
        return store.compare_and_swap_events(RecoveryCaseUpdate(current, (rebased,)))
    except (
        RecoveryStoreConflictError,
        RecoveryStoreNotFoundError,
        RecoveryStoreUnavailableError,
    ):
        return None


def result_from_stored(
    stored: StoredRecoveryCase,
    call_performed: bool,
    now: datetime,
) -> RecoveryCoordinatorResult:
    view = replay_recovery(stored.envelope)
    status, safe_code, next_authority_candidate = {
        CaseState.ACTION_REQUIRED: (
            RecoveryCoordinatorStatus.ADVANCED,
            "part_sent",
            True,
        ),
        CaseState.RECOVERED: (
            RecoveryCoordinatorStatus.RECOVERED,
            "case_recovered",
            False,
        ),
        CaseState.RETRY_WAIT: (
            RecoveryCoordinatorStatus.RETRY_WAIT,
            "retry_gate_persisted",
            False,
        ),
        CaseState.CLOSED: (
            RecoveryCoordinatorStatus.CLOSED,
            "case_closed",
            False,
        ),
        CaseState.RECONCILIATION_REQUIRED: (
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
            "positive_reconciliation_required",
            False,
        ),
        CaseState.EXECUTING: (
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
            "positive_reconciliation_required",
            False,
        ),
        CaseState.APPROVAL_PENDING: (
            RecoveryCoordinatorStatus.STALE,
            "approval_pending",
            False,
        ),
    }[view.state]
    return RecoveryCoordinatorResult(
        status,
        call_performed,
        next_authority_candidate and now < view.facts.origin.case_deadline,
        safe_code,
    )


def plan_failure_result(
    store: RecoveryCoordinatorStore,
    case_id: CaseId,
) -> RecoveryCoordinatorResult:
    try:
        view = replay_recovery(store.read_case(case_id).envelope)
    except (
        RecoveryStoreNotFoundError,
        RecoveryStoreUnavailableError,
        RecoveryTransitionError,
    ):
        return RecoveryCoordinatorResult(
            RecoveryCoordinatorStatus.REJECTED,
            False,
            False,
            "case_not_executable",
        )
    status = {
        CaseState.CLOSED: RecoveryCoordinatorStatus.CLOSED,
        CaseState.RECOVERED: RecoveryCoordinatorStatus.RECOVERED,
        CaseState.EXECUTING: RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
        CaseState.RECONCILIATION_REQUIRED: (
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED
        ),
        CaseState.ACTION_REQUIRED: RecoveryCoordinatorStatus.REJECTED,
        CaseState.APPROVAL_PENDING: RecoveryCoordinatorStatus.REJECTED,
        CaseState.RETRY_WAIT: RecoveryCoordinatorStatus.REJECTED,
    }[view.state]
    return RecoveryCoordinatorResult(status, False, False, "case_not_executable")


def authority_window_allows(
    view: RecoveryView,
    target: RecoveryTargetCapture,
    now: datetime,
) -> bool:
    if now < view.last_occurred_at or now >= view.facts.origin.case_deadline:
        return False
    gate = view.retry_gate
    if gate is not None and now < gate.not_before:
        return False
    lease_end = min(
        now.timestamp() + 120,
        view.facts.origin.case_deadline.timestamp(),
    )
    return float(target.timeout) < lease_end - now.timestamp()


def prepared_window_allows(
    stored: StoredRecoveryCase,
    window: RecoveryPreparedWindow,
) -> bool:
    view = replay_recovery(stored.envelope)
    lease = view.lease
    if lease is None or lease.lease_id != window.authority.lease_id:
        return False
    current = next(
        (part for part in view.parts if part.status is not PartStatus.SENT),
        None,
    )
    if current is None or lease.part != current.part:
        return False
    if window.now < view.last_occurred_at or window.now >= lease.expires_at:
        return False
    if window.now >= view.facts.origin.case_deadline:
        return False
    budget = min(lease.expires_at, view.facts.origin.case_deadline) - window.now
    return float(window.target.timeout) < budget.total_seconds()
