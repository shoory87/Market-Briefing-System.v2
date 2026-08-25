from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Final

from market_briefing.telegram_recovery_events import (
    CaseOpenedEvent,
    OriginPartOutcome,
    OriginPartRetryableFailure,
    OriginPartSent,
    OriginPartTerminalFailure,
    OriginPartUnattempted,
    OriginPartUnknown,
)
from market_briefing.telegram_recovery_identities import (
    ActorRefDigest,
    AttemptId,
    CaseId,
    EventId,
    EventSequence,
    ExecutionId,
    IdempotencyKeyDigest,
    OriginId,
    PartId,
    PartIndex,
    PayloadDigest,
    TargetFingerprint,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_origin import (
    PartReference,
    RecoveryOrigin,
    RecoveryPartFact,
)


START: Final = datetime(2026, 8, 23, 9, 0, tzinfo=timezone.utc)
DEADLINE: Final = START + timedelta(minutes=30)
GATE: Final = START + timedelta(minutes=1)
LEASE_EXPIRES: Final = START + timedelta(minutes=20)
CASE_ID: Final = CaseId("case-1")
ORIGIN_ID: Final = OriginId("origin-1")
ACTOR_DIGEST: Final = ActorRefDigest("a" * 64)


def _part(index: int) -> RecoveryPartFact:
    return RecoveryPartFact(
        part_id=PartId(f"part-{index}"),
        part_index=PartIndex(index),
        payload_digest=PayloadDigest(str(index) * 64),
    )


PARTS: Final = (_part(1), _part(2), _part(3))


def part_ref(index: int) -> PartReference:
    part = PARTS[index - 1]
    return PartReference(part_id=part.part_id, part_index=part.part_index)


def recovery_origin() -> RecoveryOrigin:
    return RecoveryOrigin(
        origin_id=ORIGIN_ID,
        execution_id=ExecutionId("execution-1"),
        idempotency_key_digest=IdempotencyKeyDigest("d" * 64),
        target_fingerprint=TargetFingerprint("f" * 64),
        original_send_started_at_utc=START,
        case_deadline=DEADLINE,
    )


def event_time(sequence: int) -> datetime:
    return START + timedelta(minutes=2, seconds=sequence)


def _origin_outcomes(stopped: OriginPartOutcome) -> tuple[OriginPartOutcome, ...]:
    return (
        OriginPartSent(
            outcome_type="SENT",
            part=part_ref(1),
            attempt_id=AttemptId("origin-attempt-1"),
            telegram_message_id=TelegramMessageId(101),
        ),
        stopped,
        OriginPartUnattempted(
            outcome_type="PROVEN_UNATTEMPTED",
            part=part_ref(3),
        ),
    )


def retryable_opened_event() -> CaseOpenedEvent:
    return CaseOpenedEvent(
        event_type="CASE_OPENED",
        event_id=EventId("event-1"),
        case_id=CASE_ID,
        origin_id=ORIGIN_ID,
        sequence=EventSequence(1),
        occurred_at=START + timedelta(seconds=10),
        outcomes=_origin_outcomes(
            OriginPartRetryableFailure(
                outcome_type="RETRYABLE_DEFINITE_FAILURE",
                part=part_ref(2),
                attempt_id=AttemptId("origin-attempt-2"),
                not_before=GATE,
            )
        ),
    )


def unknown_opened_event() -> CaseOpenedEvent:
    return retryable_opened_event().model_copy(
        update={
            "outcomes": _origin_outcomes(
                OriginPartUnknown(
                    outcome_type="UNKNOWN",
                    part=part_ref(2),
                    attempt_id=AttemptId("origin-attempt-2"),
                    uncertainty_code="response_lost",
                )
            )
        }
    )


def terminal_opened_event() -> CaseOpenedEvent:
    return retryable_opened_event().model_copy(
        update={
            "outcomes": _origin_outcomes(
                OriginPartTerminalFailure(
                    outcome_type="TERMINAL_DEFINITE_FAILURE",
                    part=part_ref(2),
                    attempt_id=AttemptId("origin-attempt-2"),
                    failure_code="telegram_rejected",
                )
            )
        }
    )
