from __future__ import annotations

from datetime import timedelta
import unittest

from pydantic import ValidationError

from market_briefing.telegram_recovery_envelope import TelegramRecoveryEnvelope
from market_briefing.telegram_recovery_events import (
    OriginPartSent,
    RemoteSentAttestedEvent,
)
from market_briefing.telegram_recovery_identities import (
    ApprovalId,
    AttemptId,
    LeaseId,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_reducer import (
    RecoverySnapshot,
    RecoveryTransitionError,
    append_recovery_event,
    replay_recovery,
)
from market_briefing.telegram_recovery_view import CaseState
from tests.telegram_recovery_test_support import (
    DEADLINE,
    LEASE_EXPIRES,
    START,
    Authority,
    PART_TWO_AUTHORITY,
    approval_granted,
    approval_requested,
    attempt_prepared,
    attested,
    case_closed,
    lease_acquired,
    legal_recovery_events,
    part_ref,
    part_retryable,
    part_sent,
    recovery_envelope,
    retryable_opened_event,
    unknown_opened_event,
)


class TelegramRecoveryAdversarialTests(unittest.TestCase):
    def test_case_open_cannot_precede_original_send(self) -> None:
        opened = retryable_opened_event().model_copy(
            update={"occurred_at": START - timedelta(microseconds=1)}
        )
        envelope = recovery_envelope((retryable_opened_event(),)).model_copy(
            update={"events": (opened,)}
        )

        with self.assertRaises(RecoveryTransitionError):
            _ = replay_recovery(envelope)

    def test_prepared_attempt_cannot_be_closed_before_outcome(self) -> None:
        events = legal_recovery_events()[:5]
        envelope = recovery_envelope(events)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, case_closed(6))

    def test_started_outcome_can_be_recorded_at_deadline(self) -> None:
        events = legal_recovery_events()[:5]
        envelope = recovery_envelope(events)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        late = part_sent(6, PART_TWO_AUTHORITY, 202).model_copy(
            update={"occurred_at": DEADLINE}
        )

        recovered_part = append_recovery_event(snapshot, late)

        self.assertEqual(recovered_part.view.state, CaseState.ACTION_REQUIRED)

    def test_reconciliation_is_rejected_at_deadline_equality(self) -> None:
        envelope = recovery_envelope((unknown_opened_event(),))
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        late = attested(2).model_copy(update={"occurred_at": DEADLINE})

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, late)

    def test_retryable_outcome_requires_fresh_authority_then_can_send(self) -> None:
        first_round = legal_recovery_events()[:5]
        envelope = recovery_envelope(first_round)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        not_before = START + timedelta(minutes=5)
        snapshot = append_recovery_event(
            snapshot,
            part_retryable(6, PART_TWO_AUTHORITY, not_before),
        )
        fresh = Authority(
            part_ref(2),
            ApprovalId("approval-2b"),
            LeaseId("lease-2b"),
            AttemptId("attempt-2b"),
        )
        events = (
            approval_requested(7, fresh).model_copy(update={"occurred_at": not_before}),
            approval_granted(8, fresh).model_copy(
                update={"occurred_at": not_before + timedelta(seconds=1)}
            ),
            lease_acquired(9, fresh, LEASE_EXPIRES).model_copy(
                update={"occurred_at": not_before + timedelta(seconds=2)}
            ),
            attempt_prepared(10, fresh).model_copy(
                update={"occurred_at": not_before + timedelta(seconds=3)}
            ),
            part_sent(11, fresh, 202).model_copy(
                update={"occurred_at": not_before + timedelta(seconds=4)}
            ),
        )

        for event in events:
            snapshot = append_recovery_event(snapshot, event)

        self.assertEqual(snapshot.view.state, CaseState.ACTION_REQUIRED)

    def test_outcome_with_wrong_lease_id_is_rejected(self) -> None:
        events = legal_recovery_events()[:5]
        envelope = recovery_envelope(events)
        snapshot = RecoverySnapshot(envelope, replay_recovery(envelope))
        wrong = part_sent(6, PART_TWO_AUTHORITY, 202).model_copy(
            update={"lease_id": LeaseId("wrong-lease")}
        )

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(snapshot, wrong)

    def test_every_message_id_source_rejects_boolean(self) -> None:
        original = OriginPartSent(
            outcome_type="SENT",
            part=part_ref(1),
            attempt_id=AttemptId("attempt-x"),
            telegram_message_id=TelegramMessageId(101),
        ).model_dump(mode="python")
        attestation = attested(2).model_dump(mode="python")

        with self.assertRaises(ValidationError):
            _ = OriginPartSent.model_validate({**original, "telegram_message_id": True})
        with self.assertRaises(ValidationError):
            _ = RemoteSentAttestedEvent.model_validate(
                {**attestation, "telegram_message_id": True}
            )

    def test_event_rejects_raw_response_field(self) -> None:
        payload = part_sent(6, PART_TWO_AUTHORITY, 202).model_dump(mode="python")

        with self.assertRaises(ValidationError):
            _ = type(part_sent(6, PART_TWO_AUTHORITY, 202)).model_validate(
                {**payload, "response": "raw"}
            )

    def test_envelope_rejects_raw_sensitive_fields(self) -> None:
        payload = recovery_envelope((retryable_opened_event(),)).model_dump(
            mode="python"
        )

        for field in (
            "target",
            "token",
            "payload",
            "response",
            "header",
            "exception",
            "confirmation_token",
        ):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                _ = TelegramRecoveryEnvelope.model_validate({**payload, field: "raw"})
