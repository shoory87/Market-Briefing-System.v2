from __future__ import annotations

from typing import TypeVar

from .telegram_recovery_events import CaseOpenedEvent
from .telegram_recovery_identities import AttemptId, EventSequence, TelegramMessageId
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_view import (
    CaseState,
    PartStatus,
    RecoveryFacts,
    RecoveryPartView,
    RecoveryView,
    RetryGateView,
)


def open_recovery(facts: RecoveryFacts, event: CaseOpenedEvent) -> RecoveryView:
    _validate_part_facts(facts)
    if event.occurred_at < facts.origin.original_send_started_at_utc:
        raise RecoveryTransitionError("case_opened_before_original_send")
    if len(event.outcomes) != len(facts.parts):
        raise RecoveryTransitionError("origin_outcome_count_mismatch")
    views: list[RecoveryPartView] = []
    attempt_ids: set[AttemptId] = set()
    message_ids: set[TelegramMessageId] = set()
    retry_gate: RetryGateView | None = None
    stopped = False
    sent_count = 0
    for fact, outcome in zip(facts.parts, event.outcomes, strict=True):
        if (
            outcome.part.part_id != fact.part_id
            or outcome.part.part_index != fact.part_index
        ):
            raise RecoveryTransitionError("origin_outcome_part_mismatch")
        action = outcome.outcome_type
        attempt_id = outcome.recorded_attempt_id
        if action == "SENT":
            if stopped:
                raise RecoveryTransitionError("attempt_after_first_stopped_part")
            message_id = outcome.recorded_message_id
            if attempt_id is None or message_id is None:
                raise RecoveryTransitionError("sent_identity_missing")
            _require_new(attempt_id, attempt_ids, "duplicate_attempt_id")
            _require_new(message_id, message_ids, "duplicate_telegram_message_id")
            sent_count += 1
            views.append(
                RecoveryPartView(outcome.part, PartStatus.SENT, attempt_id, message_id)
            )
            continue
        if action == "PROVEN_UNATTEMPTED":
            if not stopped:
                raise RecoveryTransitionError("unattempted_before_stopped_part")
            views.append(
                RecoveryPartView(
                    outcome.part,
                    PartStatus.PROVEN_UNATTEMPTED,
                    None,
                    None,
                )
            )
            continue
        _require_first_stop(stopped, sent_count)
        if attempt_id is None:
            raise RecoveryTransitionError("attempt_identity_missing")
        _require_new(attempt_id, attempt_ids, "duplicate_attempt_id")
        stopped = True
        part_status = {
            "RETRYABLE_DEFINITE_FAILURE": PartStatus.RETRYABLE_DEFINITE_FAILURE,
            "TERMINAL_DEFINITE_FAILURE": PartStatus.TERMINAL_DEFINITE_FAILURE,
            "UNKNOWN": PartStatus.UNKNOWN,
        }[action]
        not_before = outcome.retry_not_before
        if not_before is not None:
            if not_before <= event.occurred_at:
                raise RecoveryTransitionError("retry_gate_not_future")
            retry_gate = RetryGateView(outcome.part, not_before)
        views.append(RecoveryPartView(outcome.part, part_status, attempt_id, None))
    if not stopped:
        raise RecoveryTransitionError("partial_recovery_requires_stopped_part")
    return RecoveryView(
        facts=facts,
        logical_revision=EventSequence(0),
        last_occurred_at=event.occurred_at,
        state=CaseState.CLOSED,
        parts=tuple(views),
        approval=None,
        lease=None,
        prepared_attempt=None,
        reconciliation=None,
        retry_gate=retry_gate,
        close_code=None,
        event_ids=frozenset(),
        approval_ids=frozenset(),
        lease_ids=frozenset(),
        attempt_ids=frozenset(attempt_ids),
        reconciliation_ids=frozenset(),
        telegram_message_ids=frozenset(message_ids),
    )


def _validate_part_facts(facts: RecoveryFacts) -> None:
    expected_indexes = tuple(range(1, len(facts.parts) + 1))
    actual_indexes = tuple(int(part.part_index) for part in facts.parts)
    if actual_indexes != expected_indexes:
        raise RecoveryTransitionError("part_indexes_not_contiguous")
    if len({part.part_id for part in facts.parts}) != len(facts.parts):
        raise RecoveryTransitionError("duplicate_part_id")


def _require_first_stop(stopped: bool, sent_count: int) -> None:
    if stopped:
        raise RecoveryTransitionError("multiple_stopped_parts")
    if sent_count == 0:
        raise RecoveryTransitionError("sent_prefix_required")


_Identity = TypeVar("_Identity")


def _require_new(value: _Identity, seen: set[_Identity], code: str) -> None:
    if value in seen:
        raise RecoveryTransitionError(code)
    seen.add(value)
