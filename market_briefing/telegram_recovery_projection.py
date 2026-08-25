from __future__ import annotations

from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_view import CaseState, PartStatus, RecoveryView


def derive_case_state(view: RecoveryView) -> CaseState:
    if view.close_code is not None:
        return CaseState.CLOSED
    current = next(
        (part for part in view.parts if part.status is not PartStatus.SENT),
        None,
    )
    if current is None:
        return CaseState.RECOVERED
    terminal_state = {
        PartStatus.TERMINAL_DEFINITE_FAILURE: CaseState.CLOSED,
        PartStatus.UNKNOWN: CaseState.RECONCILIATION_REQUIRED,
        PartStatus.RETRYABLE_DEFINITE_FAILURE: None,
        PartStatus.PROVEN_UNATTEMPTED: None,
        PartStatus.SENT: None,
    }[current.status]
    if terminal_state is not None:
        return terminal_state
    if current.status is PartStatus.SENT:
        raise RecoveryTransitionError("sent_selected_as_current_part")
    if view.prepared_attempt is not None or view.lease is not None:
        return CaseState.EXECUTING
    if view.approval is not None:
        return CaseState.APPROVAL_PENDING
    return {
        PartStatus.RETRYABLE_DEFINITE_FAILURE: CaseState.RETRY_WAIT,
        PartStatus.PROVEN_UNATTEMPTED: CaseState.ACTION_REQUIRED,
    }[current.status]
