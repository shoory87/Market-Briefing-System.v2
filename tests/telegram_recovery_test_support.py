from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Final

from market_briefing.telegram_recovery_envelope import TelegramRecoveryEnvelope
from market_briefing.telegram_recovery_events import (
    ApprovalGrantedEvent,
    ApprovalRequestedEvent,
    AttemptPreparedEvent,
    CaseClosedEvent,
    LeaseAcquiredEvent,
    PartRetryableFailureEvent,
    PartSentEvent,
    PartTerminalFailureEvent,
    PartUnknownEvent,
    RecoveryEvent,
    RemoteSentAttestedEvent,
)
from market_briefing.telegram_recovery_identities import (
    ApprovalId,
    AttemptId,
    EventId,
    EventSequence,
    LeaseId,
    ReconciliationId,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_origin import (
    PartReference,
)


from tests import telegram_recovery_fixture_support as fixtures

ACTOR_DIGEST = fixtures.ACTOR_DIGEST
CASE_ID = fixtures.CASE_ID
DEADLINE = fixtures.DEADLINE
GATE = fixtures.GATE
LEASE_EXPIRES = fixtures.LEASE_EXPIRES
ORIGIN_ID = fixtures.ORIGIN_ID
PARTS = fixtures.PARTS
START = fixtures.START
event_time = fixtures.event_time
part_ref = fixtures.part_ref
recovery_origin = fixtures.recovery_origin
retryable_opened_event = fixtures.retryable_opened_event
terminal_opened_event = fixtures.terminal_opened_event
unknown_opened_event = fixtures.unknown_opened_event


@dataclass(frozen=True, slots=True)
class Authority:
    part: PartReference
    approval_id: ApprovalId
    lease_id: LeaseId
    attempt_id: AttemptId


PART_TWO_AUTHORITY: Final = Authority(
    part_ref(2), ApprovalId("approval-2"), LeaseId("lease-2"), AttemptId("attempt-2")
)
PART_THREE_AUTHORITY: Final = Authority(
    part_ref(3), ApprovalId("approval-3"), LeaseId("lease-3"), AttemptId("attempt-3")
)


def approval_requested(sequence: int, authority: Authority) -> ApprovalRequestedEvent:
    return ApprovalRequestedEvent(
        event_type="APPROVAL_REQUESTED",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=event_time(sequence),
        approval_id=authority.approval_id,
        part=authority.part,
        actor_ref_digest=ACTOR_DIGEST,
    )


def approval_granted(sequence: int, authority: Authority) -> ApprovalGrantedEvent:
    return ApprovalGrantedEvent(
        event_type="APPROVAL_GRANTED",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=event_time(sequence),
        approval_id=authority.approval_id,
        part=authority.part,
        actor_ref_digest=ACTOR_DIGEST,
    )


def lease_acquired(
    sequence: int,
    authority: Authority,
    expires_at: datetime = LEASE_EXPIRES,
) -> LeaseAcquiredEvent:
    return LeaseAcquiredEvent(
        event_type="LEASE_ACQUIRED",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=event_time(sequence),
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        part=authority.part,
        lease_expires_at=expires_at,
    )


def attempt_prepared(
    sequence: int,
    authority: Authority,
    occurred_at: datetime | None = None,
) -> AttemptPreparedEvent:
    return AttemptPreparedEvent(
        event_type="ATTEMPT_PREPARED",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=occurred_at or event_time(sequence),
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
    )


def part_sent(
    sequence: int,
    authority: Authority,
    message_id: int,
) -> PartSentEvent:
    return PartSentEvent(
        event_type="PART_SENT",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=event_time(sequence),
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
        telegram_message_id=TelegramMessageId(message_id),
    )


def part_retryable(
    sequence: int,
    authority: Authority,
    not_before: datetime,
) -> PartRetryableFailureEvent:
    return PartRetryableFailureEvent(
        event_type="PART_RETRYABLE_FAILURE",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=event_time(sequence),
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
        not_before=not_before,
    )


def part_terminal(sequence: int, authority: Authority) -> PartTerminalFailureEvent:
    return PartTerminalFailureEvent(
        event_type="PART_TERMINAL_FAILURE",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=event_time(sequence),
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
        failure_code="telegram_rejected",
    )


def part_unknown(sequence: int, authority: Authority) -> PartUnknownEvent:
    return PartUnknownEvent(
        event_type="PART_UNKNOWN",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=event_time(sequence),
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
        uncertainty_code="response_lost",
    )


def attested(sequence: int, message_id: int = 202) -> RemoteSentAttestedEvent:
    return RemoteSentAttestedEvent(
        event_type="REMOTE_SENT_ATTESTED",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=event_time(sequence),
        reconciliation_id=ReconciliationId("recon-2"),
        attempt_id=AttemptId("origin-attempt-2"),
        part=part_ref(2),
        actor_ref_digest=ACTOR_DIGEST,
        telegram_message_id=TelegramMessageId(message_id),
    )


def case_closed(sequence: int) -> CaseClosedEvent:
    return CaseClosedEvent(
        event_type="CASE_CLOSED",
        event_id=EventId(f"event-{sequence}"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(sequence),
        occurred_at=event_time(sequence),
        close_code="operator_closed",
    )


def recovery_envelope(
    events: tuple[RecoveryEvent, ...],
    revision: int | None = None,
) -> TelegramRecoveryEnvelope:
    return TelegramRecoveryEnvelope(
        schema_version="telegram_partial_recovery.v1",
        case_id=CASE_ID,
        origin=recovery_origin(),
        parts=PARTS,
        events=events,
        logical_revision=EventSequence(len(events) if revision is None else revision),
    )


def legal_recovery_events() -> tuple[RecoveryEvent, ...]:
    return (
        retryable_opened_event(),
        approval_requested(2, PART_TWO_AUTHORITY),
        approval_granted(3, PART_TWO_AUTHORITY),
        lease_acquired(4, PART_TWO_AUTHORITY),
        attempt_prepared(5, PART_TWO_AUTHORITY),
        part_sent(6, PART_TWO_AUTHORITY, 202),
        approval_requested(7, PART_THREE_AUTHORITY),
        approval_granted(8, PART_THREE_AUTHORITY),
        lease_acquired(9, PART_THREE_AUTHORITY),
        attempt_prepared(10, PART_THREE_AUTHORITY),
        part_sent(11, PART_THREE_AUTHORITY, 203),
    )
