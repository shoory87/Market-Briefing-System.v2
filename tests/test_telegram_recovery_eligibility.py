from __future__ import annotations

import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from market_briefing.telegram_recovery_eligibility import (
    RecoveryEligible,
    RecoveryIneligible,
    evaluate_recovery_eligibility,
)
from market_briefing.telegram_recovery_identities import (
    ActorRefDigest,
    ApprovalId,
    AttemptId,
    PartIndex,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_origin import RecoveryOrigin
from market_briefing.telegram_recovery_reducer import replay_recovery
from market_briefing.telegram_recovery_view import (
    ApprovalStatus,
    PartStatus,
    RecoveryApprovalView,
)
from tests.telegram_recovery_test_support import (
    GATE,
    START,
    attested,
    part_ref,
    recovery_envelope,
    recovery_origin,
    retryable_opened_event,
    terminal_opened_event,
    unknown_opened_event,
)


class TelegramRecoveryEligibilityTests(unittest.TestCase):
    def test_suffix_is_eligible_when_retry_gate_equals_now(self) -> None:
        # Given
        view = replay_recovery(recovery_envelope((retryable_opened_event(),)))

        # When
        result = evaluate_recovery_eligibility(view, GATE)

        # Then
        self.assertIsInstance(result, RecoveryEligible)
        assert isinstance(result, RecoveryEligible)
        self.assertEqual(tuple(part.part_index for part in result.suffix), (2, 3))
        self.assertEqual(result.authorized_part.part_index, 2)

    def test_retry_gate_rejects_one_microsecond_before_not_before(self) -> None:
        # Given
        view = replay_recovery(recovery_envelope((retryable_opened_event(),)))

        # When
        result = evaluate_recovery_eligibility(view, GATE - timedelta(microseconds=1))

        # Then
        self.assertEqual(result, RecoveryIneligible("INELIGIBLE", "retry_not_before"))

    def test_deadline_is_strict_and_one_microsecond_before_is_eligible(self) -> None:
        # Given
        view = replay_recovery(recovery_envelope((retryable_opened_event(),)))

        # When
        before = evaluate_recovery_eligibility(
            view, view.facts.origin.case_deadline - timedelta(microseconds=1)
        )
        equality = evaluate_recovery_eligibility(view, view.facts.origin.case_deadline)

        # Then
        self.assertIsInstance(before, RecoveryEligible)
        self.assertEqual(equality, RecoveryIneligible("INELIGIBLE", "case_deadline"))

    def test_kst_rollover_closes_even_before_a_permissive_deadline(self) -> None:
        # Given
        start = datetime(2026, 8, 23, 14, 50, tzinfo=UTC)
        origin = RecoveryOrigin(
            origin_id=recovery_origin().origin_id,
            execution_id=recovery_origin().execution_id,
            idempotency_key_digest=recovery_origin().idempotency_key_digest,
            target_fingerprint=recovery_origin().target_fingerprint,
            original_send_started_at_utc=start,
            case_deadline=start + timedelta(minutes=30),
        )
        current = replay_recovery(recovery_envelope((retryable_opened_event(),)))
        view = replace(current, facts=replace(current.facts, origin=origin))

        # When
        result = evaluate_recovery_eligibility(view, start + timedelta(minutes=10))

        # Then
        self.assertEqual(result, RecoveryIneligible("INELIGIBLE", "kst_date_changed"))

    def test_proven_unattempted_can_be_the_lowest_authorized_part(self) -> None:
        # Given
        current = replay_recovery(recovery_envelope((retryable_opened_event(),)))
        view = replace(
            current,
            parts=(
                current.parts[0],
                replace(
                    current.parts[1],
                    status=PartStatus.PROVEN_UNATTEMPTED,
                    attempt_id=None,
                ),
                current.parts[2],
            ),
            retry_gate=None,
        )

        # When
        result = evaluate_recovery_eligibility(view, START + timedelta(minutes=2))

        # Then
        self.assertIsInstance(result, RecoveryEligible)
        assert isinstance(result, RecoveryEligible)
        self.assertEqual(result.authorized_part.part_index, PartIndex(2))

    def test_positive_reconciliation_exposes_only_the_following_part(self) -> None:
        # Given
        envelope = recovery_envelope((unknown_opened_event(), attested(2)), revision=2)
        view = replay_recovery(envelope)

        # When
        result = evaluate_recovery_eligibility(view, START + timedelta(minutes=3))

        # Then
        self.assertIsInstance(result, RecoveryEligible)
        assert isinstance(result, RecoveryEligible)
        self.assertEqual(tuple(part.part_index for part in result.suffix), (3,))
        self.assertEqual(result.authorized_part.part_index, 3)

    def test_terminal_unknown_and_active_authority_are_closed(self) -> None:
        # Given
        retry_view = replay_recovery(recovery_envelope((retryable_opened_event(),)))
        active = replace(
            retry_view,
            approval=RecoveryApprovalView(
                ApprovalId("approval-active"),
                part_ref(2),
                ActorRefDigest("a" * 64),
                ApprovalStatus.REQUESTED,
                START + timedelta(minutes=2),
                None,
            ),
        )
        scenarios = (
            replay_recovery(recovery_envelope((terminal_opened_event(),))),
            replay_recovery(recovery_envelope((unknown_opened_event(),))),
            active,
        )

        # When
        results = tuple(
            evaluate_recovery_eligibility(view, START + timedelta(minutes=2))
            for view in scenarios
        )

        # Then
        self.assertTrue(
            all(isinstance(result, RecoveryIneligible) for result in results)
        )

    def test_duplicate_sent_message_ids_are_closed(self) -> None:
        # Given
        view = replay_recovery(recovery_envelope((retryable_opened_event(),)))
        duplicate = replace(
            view,
            parts=(
                view.parts[0],
                replace(view.parts[0], part=part_ref(2)),
                view.parts[2],
            ),
            telegram_message_ids=frozenset(),
        )

        # When
        result = evaluate_recovery_eligibility(duplicate, START + timedelta(minutes=2))

        # Then
        self.assertEqual(
            result, RecoveryIneligible("INELIGIBLE", "message_ids_invalid")
        )

    def test_interleaving_and_attempt_after_gap_are_closed(self) -> None:
        # Given
        view = replay_recovery(recovery_envelope((retryable_opened_event(),)))
        interleaved = replace(
            view,
            parts=(
                view.parts[0],
                view.parts[1],
                replace(
                    view.parts[2],
                    status=PartStatus.SENT,
                    attempt_id=AttemptId("late-attempt"),
                    telegram_message_id=TelegramMessageId(303),
                ),
            ),
            telegram_message_ids=view.telegram_message_ids | {TelegramMessageId(303)},
        )
        attempted_later = replace(
            view,
            parts=(
                view.parts[0],
                view.parts[1],
                replace(view.parts[2], attempt_id=AttemptId("forbidden-attempt")),
            ),
        )

        # When
        results = tuple(
            evaluate_recovery_eligibility(candidate, START + timedelta(minutes=2))
            for candidate in (interleaved, attempted_later)
        )

        # Then
        self.assertTrue(
            all(isinstance(result, RecoveryIneligible) for result in results)
        )

    def test_untrusted_clock_is_closed(self) -> None:
        # Given
        view = replay_recovery(recovery_envelope((retryable_opened_event(),)))

        # When
        result = evaluate_recovery_eligibility(view, START.replace(tzinfo=None))

        # Then
        self.assertEqual(result, RecoveryIneligible("INELIGIBLE", "clock_not_utc"))


if __name__ == "__main__":
    _ = unittest.main()
