from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from threading import Lock

from .telegram_recovery_coordinator_events import build_target_drift_close
from .telegram_recovery_coordinator_models import (
    RecoveryCoordinatorResult,
    RecoveryCoordinatorStatus,
)
from .telegram_recovery_coordinator_outcome import result_from_stored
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
from .telegram_recovery_view import CaseState


class RecoveryTargetDriftClosure:
    """Latch target drift until the authoritative case is durably closed."""

    def __init__(
        self,
        store: RecoveryCoordinatorStore,
        clock: Callable[[], datetime],
    ) -> None:
        self._store: RecoveryCoordinatorStore = store
        self._clock: Callable[[], datetime] = clock
        self._pending: set[CaseId] = set()
        self._lock: Lock = Lock()

    def is_pending(self, case_id: CaseId) -> bool:
        with self._lock:
            return case_id in self._pending

    def mark(self, case_id: CaseId) -> None:
        with self._lock:
            self._pending.add(case_id)

    def close(
        self,
        case_id: CaseId,
        observed: StoredRecoveryCase | None = None,
    ) -> RecoveryCoordinatorResult:
        try:
            current = observed or self._store.read_case(case_id)
            view = replay_recovery(current.envelope)
        except (
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
            RecoveryTransitionError,
        ):
            return _unavailable("target_drift_close_unavailable")
        terminal = {
            CaseState.CLOSED: (
                RecoveryCoordinatorStatus.CLOSED,
                "target_drift_closed",
            ),
            CaseState.RECOVERED: (
                RecoveryCoordinatorStatus.RECOVERED,
                "case_already_recovered",
            ),
            CaseState.ACTION_REQUIRED: None,
            CaseState.APPROVAL_PENDING: None,
            CaseState.EXECUTING: None,
            CaseState.RETRY_WAIT: None,
            CaseState.RECONCILIATION_REQUIRED: None,
        }[view.state]
        if terminal is not None:
            return RecoveryCoordinatorResult(terminal[0], False, False, terminal[1])
        if view.state is CaseState.EXECUTING and view.prepared_attempt is not None:
            return RecoveryCoordinatorResult(
                RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                False,
                False,
                "prepared_attempt_unresolved",
            )
        now = self._clock()
        if now < view.last_occurred_at:
            return _unavailable("target_drift_clock_regression")
        try:
            closed = self._store.compare_and_swap_events(
                RecoveryCaseUpdate(
                    current,
                    (build_target_drift_close(current, now),),
                )
            )
        except RecoveryStoreConflictError:
            return _unavailable("target_drift_close_conflict")
        except (RecoveryStoreNotFoundError, RecoveryStoreUnavailableError):
            return _unavailable("target_drift_close_unavailable")
        return result_from_stored(closed, False, now)


def _unavailable(code: str) -> RecoveryCoordinatorResult:
    return RecoveryCoordinatorResult(
        RecoveryCoordinatorStatus.UNAVAILABLE,
        False,
        False,
        code,
    )
