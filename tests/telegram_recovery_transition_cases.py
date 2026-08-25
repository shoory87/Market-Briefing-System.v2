from __future__ import annotations

from datetime import timedelta
import unittest

from pydantic import ValidationError

from market_briefing.telegram_recovery_events import (
    ApprovalRequestedEvent,
    OriginPartSent,
    PartSentEvent,
)
from market_briefing.telegram_recovery_identities import (
    AttemptId,
    EventId,
    PartId,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_reducer import (
    RecoverySnapshot,
    RecoveryTransitionError,
    append_recovery_event,
    replay_recovery,
)
from market_briefing.telegram_recovery_view import CaseState, PartStatus
from tests.telegram_recovery_test_support import (
    DEADLINE,
    GATE,
    LEASE_EXPIRES,
    PART_TWO_AUTHORITY,
    approval_granted,
    approval_requested,
    attempt_prepared,
    attested,
    case_closed,
    lease_acquired,
    legal_recovery_events,
    part_ref,
    part_sent,
    recovery_envelope,
    retryable_opened_event,
    terminal_opened_event,
    unknown_opened_event,
)


class TelegramRecoveryTransitionTests(unittest.TestCase):
    def test_incremental_reduction_equals_full_replay_after_every_legal_event(
        self,
    ) -> None:
        events = legal_recovery_events()
        envelope = recovery_envelope(events[:1])
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))

        for event in events[1:]:
            snapshot = append_recovery_event(snapshot, event)
            self.assertEqual(snapshot.view, replay_recovery(snapshot.envelope))
            self.assertEqual(snapshot.envelope.logical_revision, event.sequence)

        self.assertEqual(snapshot.view.state, CaseState.RECOVERED)

    def test_contract_has_exact_part_statuses_and_case_states(self) -> None:
        self.assertEqual(
            {status.value for status in PartStatus},
            {
                "SENT",
                "RETRYABLE_DEFINITE_FAILURE",
                "TERMINAL_DEFINITE_FAILURE",
                "PROVEN_UNATTEMPTED",
                "UNKNOWN",
            },
        )
        self.assertEqual(
            {state.value for state in CaseState},
            {
                "ACTION_REQUIRED",
                "APPROVAL_PENDING",
                "EXECUTING",
                "RETRY_WAIT",
                "RECONCILIATION_REQUIRED",
                "RECOVERED",
                "CLOSED",
            },
        )

    def test_new_authority_is_rejected_at_deadline_equality(self) -> None:
        envelope = recovery_envelope((retryable_opened_event(),))
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        event = approval_requested(2, PART_TWO_AUTHORITY).model_copy(
            update={"occurred_at": DEADLINE}
        )

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, event)

    def test_preparation_is_rejected_at_lease_expiry_equality(self) -> None:
        events = (
            retryable_opened_event(),
            approval_requested(2, PART_TWO_AUTHORITY),
            approval_granted(3, PART_TWO_AUTHORITY),
            lease_acquired(4, PART_TWO_AUTHORITY),
        )
        envelope = recovery_envelope(events)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(
                snapshot, attempt_prepared(5, PART_TWO_AUTHORITY, LEASE_EXPIRES)
            )

    def test_event_after_explicit_close_is_rejected(self) -> None:
        events = (retryable_opened_event(), case_closed(2))
        envelope = recovery_envelope(events)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(
                snapshot, approval_requested(3, PART_TWO_AUTHORITY)
            )

    def test_second_preparation_for_active_slot_is_rejected(self) -> None:
        events = legal_recovery_events()[:5]
        envelope = recovery_envelope(events)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        second = attempt_prepared(6, PART_TWO_AUTHORITY).model_copy(
            update={
                "event_id": EventId("second-prepared"),
                "attempt_id": "attempt-other",
            }
        )

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, second)

    def test_second_outcome_for_completed_attempt_is_rejected(self) -> None:
        events = legal_recovery_events()[:6]
        envelope = recovery_envelope(events)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        second = part_sent(7, PART_TWO_AUTHORITY, 204)

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, second)

    def test_attempt_after_first_stopped_part_is_rejected(self) -> None:
        opened = retryable_opened_event()
        outcomes = list(opened.outcomes)
        outcomes[2] = OriginPartSent(
            outcome_type="SENT",
            part=part_ref(3),
            attempt_id=AttemptId("origin-attempt-3"),
            telegram_message_id=TelegramMessageId(303),
        )
        malformed = opened.model_copy(update={"outcomes": tuple(outcomes)})
        envelope = recovery_envelope((opened,)).model_copy(
            update={"events": (malformed,)}
        )

        with self.assertRaises(RecoveryTransitionError):
            _ = replay_recovery(envelope)

    def test_duplicate_message_id_is_rejected(self) -> None:
        events = legal_recovery_events()[:5]
        envelope = recovery_envelope(events)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, part_sent(6, PART_TWO_AUTHORITY, 101))

    def test_wrong_part_identity_is_rejected(self) -> None:
        envelope = recovery_envelope((retryable_opened_event(),))
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        wrong = approval_requested(2, PART_TWO_AUTHORITY).model_copy(
            update={"part": part_ref(2).model_copy(update={"part_id": PartId("wrong")})}
        )

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, wrong)

    def test_duplicate_event_id_is_rejected(self) -> None:
        envelope = recovery_envelope((retryable_opened_event(),))
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        duplicate = approval_requested(2, PART_TWO_AUTHORITY).model_copy(
            update={"event_id": EventId("event-1")}
        )

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, duplicate)

    def test_terminal_failure_closes_and_cannot_retry(self) -> None:
        envelope = recovery_envelope((terminal_opened_event(),))
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        self.assertEqual(snapshot.view.state, CaseState.CLOSED)

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(
                snapshot, approval_requested(2, PART_TWO_AUTHORITY)
            )

    def test_unknown_blocks_send_authority_but_accepts_positive_reconciliation(
        self,
    ) -> None:
        envelope = recovery_envelope((unknown_opened_event(),))
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        self.assertEqual(snapshot.view.state, CaseState.RECONCILIATION_REQUIRED)
        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(
                snapshot, approval_requested(2, PART_TWO_AUTHORITY)
            )

        reconciled = append_recovery_event(snapshot, attested(2))
        self.assertEqual(reconciled.view.state, CaseState.ACTION_REQUIRED)

    def test_sent_part_is_terminal_for_later_authority(self) -> None:
        events = legal_recovery_events()[:6]
        envelope = recovery_envelope(events)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        stale = approval_requested(7, PART_TWO_AUTHORITY)

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, stale)

    def test_retry_gate_opens_at_not_before_equality(self) -> None:
        envelope = recovery_envelope((retryable_opened_event(),))
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        early = approval_requested(2, PART_TWO_AUTHORITY).model_copy(
            update={"occurred_at": GATE - timedelta(microseconds=1)}
        )
        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, early)

        at_gate = approval_requested(2, PART_TWO_AUTHORITY).model_copy(
            update={"occurred_at": GATE}
        )
        self.assertEqual(
            append_recovery_event(snapshot, at_gate).view.state,
            CaseState.APPROVAL_PENDING,
        )

    def test_boolean_and_nonpositive_message_ids_are_rejected(self) -> None:
        valid = part_sent(6, PART_TWO_AUTHORITY, 202).model_dump(mode="python")
        for invalid in (True, 0, -1):
            with self.subTest(message_id=invalid), self.assertRaises(ValidationError):
                _ = PartSentEvent.model_validate(
                    {**valid, "telegram_message_id": invalid}
                )

    def test_duplicate_or_wrong_references_do_not_parse_as_authority(self) -> None:
        valid = approval_requested(2, PART_TWO_AUTHORITY).model_dump(mode="python")
        malformed = {**valid, "sequence": 0}

        with self.assertRaises(ValidationError):
            _ = ApprovalRequestedEvent.model_validate(malformed)
