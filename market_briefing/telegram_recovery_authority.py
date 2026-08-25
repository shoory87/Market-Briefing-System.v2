from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from .telegram_recovery_events import (
    ApprovalGrantedEvent,
    ApprovalRequestedEvent,
    AttemptPreparedEvent,
    LeaseAcquiredEvent,
)
from .telegram_recovery_origin import PartReference
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_view import (
    ApprovalStatus,
    PartStatus,
    PreparedAttemptView,
    RecoveryApprovalView,
    RecoveryLeaseView,
    RecoveryPartView,
    RecoveryView,
)


def request_approval(
    view: RecoveryView,
    event: ApprovalRequestedEvent,
) -> RecoveryView:
    _require_before_deadline(view, event.occurred_at)
    if (
        view.approval is not None
        or view.lease is not None
        or view.prepared_attempt is not None
    ):
        raise RecoveryTransitionError("authority_already_active")
    if event.approval_id in view.approval_ids:
        raise RecoveryTransitionError("duplicate_approval_id")
    part = _current_part(view, event.part)
    requires_retry_gate, error_code = {
        PartStatus.RETRYABLE_DEFINITE_FAILURE: (True, None),
        PartStatus.PROVEN_UNATTEMPTED: (False, None),
        PartStatus.SENT: (False, "sent_part_is_terminal"),
        PartStatus.TERMINAL_DEFINITE_FAILURE: (
            False,
            "terminal_failure_is_terminal",
        ),
        PartStatus.UNKNOWN: (False, "unknown_requires_reconciliation"),
    }[part.status]
    if error_code is not None:
        raise RecoveryTransitionError(error_code)
    if requires_retry_gate:
        gate = view.retry_gate
        if gate is None or gate.part != event.part:
            raise RecoveryTransitionError("retry_gate_missing")
        if event.occurred_at < gate.not_before:
            raise RecoveryTransitionError("retry_gate_closed")
    approval = RecoveryApprovalView(
        event.approval_id,
        event.part,
        event.actor_ref_digest,
        ApprovalStatus.REQUESTED,
        event.occurred_at,
        None,
    )
    return replace(
        view,
        approval=approval,
        approval_ids=view.approval_ids | {event.approval_id},
    )


def grant_approval(view: RecoveryView, event: ApprovalGrantedEvent) -> RecoveryView:
    _require_before_deadline(view, event.occurred_at)
    approval = view.approval
    if approval is None:
        raise RecoveryTransitionError("approval_request_missing")
    error_code = {
        ApprovalStatus.REQUESTED: None,
        ApprovalStatus.GRANTED: "approval_grant_mismatch",
        ApprovalStatus.CONSUMED: "approval_grant_mismatch",
    }[approval.status]
    if error_code is not None:
        raise RecoveryTransitionError(error_code)
    if (
        approval.approval_id != event.approval_id
        or approval.part != event.part
        or approval.actor_ref_digest != event.actor_ref_digest
    ):
        raise RecoveryTransitionError("approval_grant_mismatch")
    return replace(
        view,
        approval=replace(
            approval,
            status=ApprovalStatus.GRANTED,
            granted_at=event.occurred_at,
        ),
    )


def acquire_lease(view: RecoveryView, event: LeaseAcquiredEvent) -> RecoveryView:
    _require_before_deadline(view, event.occurred_at)
    approval = view.approval
    if approval is None:
        raise RecoveryTransitionError("granted_approval_required")
    error_code = {
        ApprovalStatus.REQUESTED: "granted_approval_required",
        ApprovalStatus.GRANTED: None,
        ApprovalStatus.CONSUMED: "granted_approval_required",
    }[approval.status]
    if error_code is not None:
        raise RecoveryTransitionError(error_code)
    if approval.approval_id != event.approval_id or approval.part != event.part:
        raise RecoveryTransitionError("lease_approval_mismatch")
    if view.lease is not None or view.prepared_attempt is not None:
        raise RecoveryTransitionError("lease_already_active")
    if event.lease_id in view.lease_ids:
        raise RecoveryTransitionError("duplicate_lease_id")
    if event.lease_expires_at <= event.occurred_at:
        raise RecoveryTransitionError("lease_expiry_not_future")
    if event.lease_expires_at > view.facts.origin.case_deadline:
        raise RecoveryTransitionError("lease_exceeds_case_deadline")
    return replace(
        view,
        approval=replace(approval, status=ApprovalStatus.CONSUMED),
        lease=RecoveryLeaseView(
            event.lease_id,
            event.approval_id,
            event.part,
            event.occurred_at,
            event.lease_expires_at,
        ),
        lease_ids=view.lease_ids | {event.lease_id},
    )


def prepare_attempt(view: RecoveryView, event: AttemptPreparedEvent) -> RecoveryView:
    _require_before_deadline(view, event.occurred_at)
    approval = view.approval
    lease = view.lease
    if approval is None:
        raise RecoveryTransitionError("consumed_approval_required")
    error_code = {
        ApprovalStatus.REQUESTED: "consumed_approval_required",
        ApprovalStatus.GRANTED: "consumed_approval_required",
        ApprovalStatus.CONSUMED: None,
    }[approval.status]
    if error_code is not None:
        raise RecoveryTransitionError(error_code)
    if lease is None:
        raise RecoveryTransitionError("active_lease_required")
    if event.occurred_at >= lease.expires_at:
        raise RecoveryTransitionError("lease_expired")
    if (
        approval.approval_id != event.approval_id
        or lease.approval_id != event.approval_id
        or lease.lease_id != event.lease_id
        or approval.part != event.part
        or lease.part != event.part
    ):
        raise RecoveryTransitionError("prepared_authority_mismatch")
    if view.prepared_attempt is not None:
        raise RecoveryTransitionError("prepared_slot_already_used")
    if event.attempt_id in view.attempt_ids:
        raise RecoveryTransitionError("duplicate_attempt_id")
    part = _current_part(view, event.part)
    error_code = {
        PartStatus.RETRYABLE_DEFINITE_FAILURE: None,
        PartStatus.PROVEN_UNATTEMPTED: None,
        PartStatus.UNKNOWN: "unknown_requires_reconciliation",
        PartStatus.SENT: "sent_part_is_terminal",
        PartStatus.TERMINAL_DEFINITE_FAILURE: "terminal_failure_is_terminal",
    }[part.status]
    if error_code is not None:
        raise RecoveryTransitionError(error_code)
    return replace(
        view,
        prepared_attempt=PreparedAttemptView(
            event.attempt_id,
            event.approval_id,
            event.lease_id,
            event.part,
            event.occurred_at,
        ),
        attempt_ids=view.attempt_ids | {event.attempt_id},
    )


def current_part_index(view: RecoveryView, reference: PartReference) -> int:
    current = next(
        (
            index
            for index, part in enumerate(view.parts)
            if part.status is not PartStatus.SENT
        ),
        None,
    )
    if current is None:
        raise RecoveryTransitionError("case_already_recovered")
    _require_part_reference(view, current, reference)
    return current


def _current_part(view: RecoveryView, reference: PartReference) -> RecoveryPartView:
    return view.parts[current_part_index(view, reference)]


def _require_part_reference(
    view: RecoveryView,
    index: int,
    reference: PartReference,
) -> None:
    fact = view.facts.parts[index]
    if fact.part_id != reference.part_id or fact.part_index != reference.part_index:
        raise RecoveryTransitionError("part_reference_mismatch")
    if view.parts[index].part != reference:
        raise RecoveryTransitionError("derived_part_reference_mismatch")


def _require_before_deadline(view: RecoveryView, occurred_at: datetime) -> None:
    if occurred_at >= view.facts.origin.case_deadline:
        raise RecoveryTransitionError("case_deadline_reached")
