from __future__ import annotations

from dataclasses import replace
from typing import TypeAlias

from .telegram_recovery_authority import current_part_index
from .telegram_recovery_events import (
    CaseClosedEvent,
    PartRetryableFailureEvent,
    PartSentEvent,
    PartTerminalFailureEvent,
    PartUnknownEvent,
    RemoteSentAttestedEvent,
)
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_view import (
    PartStatus,
    RecoveryPartView,
    RecoveryReconciliationView,
    RecoveryView,
    RetryGateView,
)


AttemptOutcomeEvent: TypeAlias = (
    PartSentEvent
    | PartRetryableFailureEvent
    | PartTerminalFailureEvent
    | PartUnknownEvent
)


def record_part_sent(view: RecoveryView, event: PartSentEvent) -> RecoveryView:
    index = _completion_index(view, event)
    if event.telegram_message_id in view.telegram_message_ids:
        raise RecoveryTransitionError("duplicate_telegram_message_id")
    updated = _replace_part(
        view,
        index,
        RecoveryPartView(
            event.part,
            PartStatus.SENT,
            event.attempt_id,
            event.telegram_message_id,
        ),
    )
    return replace(
        _clear_authority(updated),
        retry_gate=None,
        telegram_message_ids=view.telegram_message_ids | {event.telegram_message_id},
    )


def record_retryable_failure(
    view: RecoveryView,
    event: PartRetryableFailureEvent,
) -> RecoveryView:
    index = _completion_index(view, event)
    if event.not_before <= event.occurred_at:
        raise RecoveryTransitionError("retry_gate_not_future")
    updated = _replace_part(
        view,
        index,
        RecoveryPartView(
            event.part,
            PartStatus.RETRYABLE_DEFINITE_FAILURE,
            event.attempt_id,
            None,
        ),
    )
    return replace(
        _clear_authority(updated),
        retry_gate=RetryGateView(event.part, event.not_before),
    )


def record_terminal_failure(
    view: RecoveryView,
    event: PartTerminalFailureEvent,
) -> RecoveryView:
    index = _completion_index(view, event)
    updated = _replace_part(
        view,
        index,
        RecoveryPartView(
            event.part,
            PartStatus.TERMINAL_DEFINITE_FAILURE,
            event.attempt_id,
            None,
        ),
    )
    return replace(_clear_authority(updated), retry_gate=None)


def record_unknown(view: RecoveryView, event: PartUnknownEvent) -> RecoveryView:
    index = _completion_index(view, event)
    updated = _replace_part(
        view,
        index,
        RecoveryPartView(event.part, PartStatus.UNKNOWN, event.attempt_id, None),
    )
    return replace(_clear_authority(updated), retry_gate=None)


def record_attestation(
    view: RecoveryView,
    event: RemoteSentAttestedEvent,
) -> RecoveryView:
    if event.occurred_at >= view.facts.origin.case_deadline:
        raise RecoveryTransitionError("case_deadline_reached")
    if (
        view.approval is not None
        or view.lease is not None
        or view.prepared_attempt is not None
    ):
        raise RecoveryTransitionError("authority_active_during_reconciliation")
    if event.reconciliation_id in view.reconciliation_ids:
        raise RecoveryTransitionError("duplicate_reconciliation_id")
    if event.telegram_message_id in view.telegram_message_ids:
        raise RecoveryTransitionError("duplicate_telegram_message_id")
    index = current_part_index(view, event.part)
    part = view.parts[index]
    error_code = {
        PartStatus.UNKNOWN: None,
        PartStatus.SENT: "sent_part_is_terminal",
        PartStatus.RETRYABLE_DEFINITE_FAILURE: "only_unknown_can_be_reconciled",
        PartStatus.PROVEN_UNATTEMPTED: "only_unknown_can_be_reconciled",
        PartStatus.TERMINAL_DEFINITE_FAILURE: "terminal_failure_is_terminal",
    }[part.status]
    if error_code is not None:
        raise RecoveryTransitionError(error_code)
    if part.attempt_id != event.attempt_id:
        raise RecoveryTransitionError("reconciliation_attempt_mismatch")
    updated = _replace_part(
        view,
        index,
        RecoveryPartView(
            event.part,
            PartStatus.SENT,
            event.attempt_id,
            event.telegram_message_id,
        ),
    )
    return replace(
        updated,
        reconciliation=RecoveryReconciliationView(
            event.reconciliation_id,
            event.attempt_id,
            event.part,
            event.actor_ref_digest,
            event.telegram_message_id,
            event.occurred_at,
        ),
        reconciliation_ids=view.reconciliation_ids | {event.reconciliation_id},
        telegram_message_ids=view.telegram_message_ids | {event.telegram_message_id},
    )


def record_close(view: RecoveryView, event: CaseClosedEvent) -> RecoveryView:
    if view.prepared_attempt is not None:
        raise RecoveryTransitionError("prepared_attempt_requires_outcome")
    return replace(view, close_code=event.close_code)


def _completion_index(view: RecoveryView, event: AttemptOutcomeEvent) -> int:
    prepared = view.prepared_attempt
    approval = view.approval
    lease = view.lease
    if prepared is None:
        raise RecoveryTransitionError("prepared_attempt_required")
    if approval is None or lease is None:
        raise RecoveryTransitionError("prepared_authority_missing")
    if (
        prepared.attempt_id != event.attempt_id
        or prepared.approval_id != event.approval_id
        or prepared.lease_id != event.lease_id
        or prepared.part != event.part
        or approval.approval_id != event.approval_id
        or lease.lease_id != event.lease_id
    ):
        raise RecoveryTransitionError("attempt_outcome_mismatch")
    return current_part_index(view, event.part)


def _replace_part(
    view: RecoveryView,
    index: int,
    part: RecoveryPartView,
) -> RecoveryView:
    parts = (*view.parts[:index], part, *view.parts[index + 1 :])
    return replace(view, parts=parts)


def _clear_authority(view: RecoveryView) -> RecoveryView:
    return replace(view, approval=None, lease=None, prepared_attempt=None)
