from __future__ import annotations

from typing_extensions import override
from dataclasses import dataclass
from collections.abc import Callable

from .telegram_recovery_coordinator_events import RecoveryAttemptEventContext
from .telegram_recovery_events import (
    PartRetryableFailureEvent,
    PartSentEvent,
    PartTerminalFailureEvent,
    PartUnknownEvent,
    RecoveryEvent,
)
from .telegram_recovery_identities import EventId, EventSequence
from .telegram_recovery_transport import (
    SendCertainty,
    TelegramRecoveryTransportResult,
)


@dataclass(frozen=True, slots=True)
class RecoveryCoordinatorEventError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def build_attempt_outcome(
    context: RecoveryAttemptEventContext,
    result: TelegramRecoveryTransportResult,
) -> RecoveryEvent:
    definite_handler = (
        _retryable_event
        if result.retryable and result.not_before is not None
        else _terminal_event
    )
    handler: Callable[
        [RecoveryAttemptEventContext, TelegramRecoveryTransportResult],
        RecoveryEvent,
    ] = {
        SendCertainty.SENT: _sent_event,
        SendCertainty.DEFINITELY_NOT_SENT: definite_handler,
        SendCertainty.UNKNOWN: _unknown_event,
    }[result.certainty]
    return handler(context, result)


def _sent_event(
    context: RecoveryAttemptEventContext,
    result: TelegramRecoveryTransportResult,
) -> PartSentEvent:
    message_id = result.telegram_message_id
    if message_id is None:
        raise RecoveryCoordinatorEventError("sent_message_id_missing")
    envelope = context.stored.envelope
    authority = context.authority
    return PartSentEvent(
        event_type="PART_SENT",
        event_id=_outcome_event_id(context),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(int(envelope.logical_revision) + 1),
        occurred_at=context.occurred_at,
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
        telegram_message_id=message_id,
    )


def _retryable_event(
    context: RecoveryAttemptEventContext,
    result: TelegramRecoveryTransportResult,
) -> PartRetryableFailureEvent:
    not_before = result.not_before
    if not_before is None:
        raise RecoveryCoordinatorEventError("retry_gate_missing")
    envelope = context.stored.envelope
    authority = context.authority
    return PartRetryableFailureEvent(
        event_type="PART_RETRYABLE_FAILURE",
        event_id=_outcome_event_id(context),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(int(envelope.logical_revision) + 1),
        occurred_at=context.occurred_at,
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
        not_before=not_before,
    )


def _terminal_event(
    context: RecoveryAttemptEventContext,
    result: TelegramRecoveryTransportResult,
) -> PartTerminalFailureEvent:
    envelope = context.stored.envelope
    authority = context.authority
    return PartTerminalFailureEvent(
        event_type="PART_TERMINAL_FAILURE",
        event_id=_outcome_event_id(context),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(int(envelope.logical_revision) + 1),
        occurred_at=context.occurred_at,
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
        failure_code=result.classification_code,
    )


def _unknown_event(
    context: RecoveryAttemptEventContext,
    result: TelegramRecoveryTransportResult,
) -> PartUnknownEvent:
    envelope = context.stored.envelope
    authority = context.authority
    return PartUnknownEvent(
        event_type="PART_UNKNOWN",
        event_id=_outcome_event_id(context),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(int(envelope.logical_revision) + 1),
        occurred_at=context.occurred_at,
        approval_id=authority.approval_id,
        lease_id=authority.lease_id,
        attempt_id=authority.attempt_id,
        part=authority.part,
        uncertainty_code=result.classification_code,
    )


def _outcome_event_id(context: RecoveryAttemptEventContext) -> EventId:
    return EventId(f"attempt-outcome-{context.authority.confirmation_digest[:32]}")
