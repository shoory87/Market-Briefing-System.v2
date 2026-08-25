from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from .telegram_recovery_audit import RecoveryPreCallAuditEvent
from .telegram_recovery_confirmation import RecoveryConfirmationIntent
from .telegram_recovery_coordinator_plan import RecoveryExecutionPlan
from .telegram_recovery_events import (
    ApprovalGrantedEvent,
    ApprovalRequestedEvent,
    AttemptPreparedEvent,
    CaseClosedEvent,
    LeaseAcquiredEvent,
    RecoveryEvent,
)
from .telegram_recovery_identities import (
    ActorRefDigest,
    ApprovalId,
    AttemptId,
    EventId,
    EventSequence,
    LeaseId,
)
from .telegram_recovery_origin import PartReference
from .telegram_recovery_store import StoredRecoveryCase

_LEASE_TTL: Final = timedelta(seconds=120)


@dataclass(frozen=True, slots=True)
class RecoveryAttemptAuthority:
    confirmation_digest: str
    actor_ref_digest: ActorRefDigest
    approval_id: ApprovalId
    lease_id: LeaseId
    attempt_id: AttemptId
    part: PartReference
    audit_at: datetime


@dataclass(frozen=True, slots=True)
class RecoveryAuthorityEventContext:
    plan: RecoveryExecutionPlan
    authority: RecoveryAttemptAuthority
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class RecoveryAttemptEventContext:
    stored: StoredRecoveryCase
    authority: RecoveryAttemptAuthority
    occurred_at: datetime


def authority_from_intent(
    intent: RecoveryConfirmationIntent,
) -> RecoveryAttemptAuthority:
    digest = intent.token_digest
    suffix = digest[:32]
    actor_digest = ActorRefDigest(
        hashlib.sha256(intent.actor_subject.encode()).hexdigest()
    )
    return RecoveryAttemptAuthority(
        confirmation_digest=digest,
        actor_ref_digest=actor_digest,
        approval_id=ApprovalId(f"approval-{suffix}"),
        lease_id=LeaseId(f"lease-{suffix}"),
        attempt_id=AttemptId(f"attempt-{suffix}"),
        part=intent.binding.part,
        audit_at=intent.issued_at,
    )


def build_pre_call_audit(
    context: RecoveryAuthorityEventContext,
) -> RecoveryPreCallAuditEvent:
    plan = context.plan
    authority = context.authority
    audit_id = hashlib.sha256(
        f"audit:{authority.confirmation_digest}".encode()
    ).hexdigest()
    return RecoveryPreCallAuditEvent(
        schema_version="telegram_recovery_pre_call_audit.v1",
        audit_id=audit_id,
        created_at=authority.audit_at,
        case_id=plan.binding.case_id,
        origin_id=plan.binding.origin_id,
        actor_ref_digest=authority.actor_ref_digest,
        confirmation_digest=authority.confirmation_digest,
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
        request_id=plan.binding.request_id,
        plan_digest=plan.binding.plan_digest,
    )


def build_authority_events(
    context: RecoveryAuthorityEventContext,
) -> tuple[RecoveryEvent, ...]:
    plan = context.plan
    authority = context.authority
    envelope = plan.stored_case.envelope
    first = int(envelope.logical_revision) + 1
    lease_end = min(
        context.occurred_at + _LEASE_TTL,
        envelope.origin.case_deadline,
    )
    suffix = authority.confirmation_digest[:32]
    requested = ApprovalRequestedEvent(
        event_type="APPROVAL_REQUESTED",
        event_id=EventId(f"approval-requested-{suffix}"),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(first),
        occurred_at=context.occurred_at,
        approval_id=authority.approval_id,
        part=authority.part,
        actor_ref_digest=authority.actor_ref_digest,
    )
    granted = ApprovalGrantedEvent(
        event_type="APPROVAL_GRANTED",
        event_id=EventId(f"approval-granted-{suffix}"),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(first + 1),
        occurred_at=context.occurred_at,
        approval_id=authority.approval_id,
        part=authority.part,
        actor_ref_digest=authority.actor_ref_digest,
    )
    lease = LeaseAcquiredEvent(
        event_type="LEASE_ACQUIRED",
        event_id=EventId(f"lease-acquired-{suffix}"),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(first + 2),
        occurred_at=context.occurred_at,
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        part=authority.part,
        lease_expires_at=lease_end,
    )
    return requested, granted, lease


def build_attempt_prepared(
    context: RecoveryAttemptEventContext,
) -> AttemptPreparedEvent:
    envelope = context.stored.envelope
    authority = context.authority
    return AttemptPreparedEvent(
        event_type="ATTEMPT_PREPARED",
        event_id=EventId(f"attempt-prepared-{authority.confirmation_digest[:32]}"),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(int(envelope.logical_revision) + 1),
        occurred_at=context.occurred_at,
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
    )


def build_target_drift_close(
    stored: StoredRecoveryCase,
    occurred_at: datetime,
) -> CaseClosedEvent:
    envelope = stored.envelope
    sequence = EventSequence(int(envelope.logical_revision) + 1)
    return CaseClosedEvent(
        event_type="CASE_CLOSED",
        event_id=EventId(f"target-drift-closed-{int(sequence)}"),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=sequence,
        occurred_at=occurred_at,
        close_code="wire_target_drift",
    )
