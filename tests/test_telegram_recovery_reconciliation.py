from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from pydantic import ValidationError

from market_briefing.telegram_recovery_coordinator import RecoveryCoordinatorCheckpoint
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationStatus,
)
from market_briefing.telegram_recovery_transport import TelegramHttpResponse
from market_briefing.telegram_recovery_view import CaseState
from tests.telegram_recovery_coordinator_support import InjectedCoordinatorCrash
from tests.telegram_recovery_reconciliation_fault_cases import (
    TelegramRecoveryReconciliationFaultTests,
)
from tests.telegram_recovery_reconciliation_race_cases import (
    TelegramRecoveryReconciliationRaceTests,
)
from tests.telegram_recovery_reconciliation_support import ReconciliationRig


class TelegramRecoveryReconciliationTests(unittest.TestCase):
    def test_unknown_final_part_reconciles_to_recovered_without_transport(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_final_part_unknown()
        preview = rig.preview()
        assert preview is not None
        calls_before = len(rig.coordinator.transports.requests)

        # When
        result = rig.confirm(preview.token)

        # Then
        self.assertEqual(result.status, ReconciliationStatus.RECONCILED)
        self.assertEqual(result.case_state, CaseState.RECOVERED)
        self.assertIsNone(result.next_part)
        self.assertEqual(len(rig.coordinator.transports.requests), calls_before)
        self.assertEqual(rig.coordinator.view().telegram_message_ids, {101, 202, 303})

    def test_prepared_call_started_reconciles_and_exposes_only_next_part(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_prepared_with_call_started()
        preview = rig.preview()
        assert preview is not None
        calls_before = len(rig.coordinator.transports.requests)

        # When
        result = rig.confirm(preview.token)

        # Then
        self.assertEqual(result.status, ReconciliationStatus.RECONCILED)
        self.assertEqual(result.case_state, CaseState.ACTION_REQUIRED)
        assert result.next_part is not None
        self.assertEqual(int(result.next_part.part_index), 3)
        self.assertEqual(len(rig.coordinator.transports.requests), calls_before)
        self.assertEqual(
            tuple(event.event_type for event in rig.coordinator.store.batches[-1]),
            ("PART_UNKNOWN", "REMOTE_SENT_ATTESTED"),
        )

    def test_actor_mismatch_does_not_consume_intent_or_mutate_case(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_evidenced()
        preview = rig.preview("actor-1")
        assert preview is not None
        before = rig.coordinator.store.read_case(rig.coordinator.case_id)

        # When
        rejected = rig.confirm(preview.token, "actor-2")
        accepted = rig.confirm(preview.token, "actor-1")
        replayed = rig.confirm(preview.token, "actor-1")

        # Then
        self.assertEqual(rejected.status, ReconciliationStatus.REJECTED)
        self.assertEqual(accepted.status, ReconciliationStatus.RECONCILED)
        self.assertEqual(replayed.status, ReconciliationStatus.STALE)
        self.assertNotEqual(
            rig.coordinator.store.read_case(rig.coordinator.case_id),
            before,
        )

    def test_free_form_message_id_is_rejected_at_the_boundary(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_evidenced()
        preview = rig.preview()
        assert preview is not None
        invalid_values = (True, False, 0, -1, "202", 2.5)

        # When / Then
        for value in invalid_values:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                _ = ReconciliationConfirmRequest.model_validate(
                    {
                        "case_id": rig.coordinator.case_id,
                        "actor_subject": "actor-1",
                        "token": preview.token,
                        "evidence_reference": preview.evidence_reference,
                        "telegram_message_id": value,
                    }
                )

    def test_collision_stale_revision_and_deadline_equality_reject(self) -> None:
        # Given / When
        collision = ReconciliationRig()
        collision.make_part_two_evidenced()
        collision_preview = collision.preview()
        assert collision_preview is not None
        collision_result = collision.confirm(collision_preview.token)

        stale = ReconciliationRig()
        stale.make_part_two_evidenced()
        stale_preview = stale.preview()
        assert stale_preview is not None
        stale.coordinator.store.force_generation_drift()
        stale_result = stale.confirm(stale_preview.token)

        deadline = ReconciliationRig()
        deadline.make_part_two_evidenced()
        deadline.coordinator.clock.set(
            deadline.coordinator.view().facts.origin.case_deadline
        )
        deadline_preview = deadline.preview()

        # Then
        self.assertEqual(collision_result.status, ReconciliationStatus.RECONCILED)
        self.assertEqual(stale_result.status, ReconciliationStatus.UNAVAILABLE)
        self.assertIsNone(deadline_preview)
        self.assertEqual(len(collision.coordinator.transports.requests), 1)
        self.assertEqual(len(stale.coordinator.transports.requests), 1)

    def test_ineligible_aggregate_matrix_issues_no_preview(self) -> None:
        # Given
        untouched = ReconciliationRig()
        origin_unknown = ReconciliationRig()
        known_sent = ReconciliationRig()
        known_sent.coordinator.queue_response(202)
        _ = known_sent.coordinator.coordinator().confirm(
            known_sent.coordinator.request(known_sent.coordinator.issue())
        )
        terminal = ReconciliationRig()
        terminal.coordinator.transports.actions.append(
            TelegramHttpResponse(
                400,
                b'{"ok":false,"error_code":400,"description":"bad request"}',
            )
        )
        _ = terminal.coordinator.coordinator().confirm(
            terminal.coordinator.request(terminal.coordinator.issue())
        )
        missing = ReconciliationRig()

        # When
        results = (
            untouched.preview(),
            origin_unknown.preview(),
            known_sent.preview(),
            terminal.preview(),
            missing.preview(),
        )

        # Then
        self.assertEqual(results, (None, None, None, None, None))
        self.assertEqual(
            sum(
                len(rig.coordinator.transports.requests)
                for rig in (untouched, origin_unknown, missing)
            ),
            0,
        )

    def test_prepared_without_matching_call_start_has_no_preview(self) -> None:
        # Given
        rig = ReconciliationRig()
        token = rig.coordinator.issue()
        rig.coordinator.checkpoints.crash_at = (
            RecoveryCoordinatorCheckpoint.ATTEMPT_PREPARED
        )
        with self.assertRaises(InjectedCoordinatorCrash):
            _ = rig.coordinator.coordinator().confirm(rig.coordinator.request(token))

        # When
        preview = rig.preview()

        # Then
        self.assertIsNone(preview)
        self.assertEqual(len(rig.coordinator.transports.requests), 0)

    def test_mismatched_call_start_plan_has_no_preview(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_prepared_with_call_started()
        call_id, started = next(iter(rig.coordinator.audit.call_starts.items()))
        rig.coordinator.audit.call_starts[call_id] = started.model_copy(
            update={"request_id": "0" * 64}
        )

        # When
        preview = rig.preview()

        # Then
        self.assertIsNone(preview)
        self.assertEqual(len(rig.coordinator.transports.requests), 1)

    def test_duplicate_operators_have_one_reconciliation_winner(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_evidenced()
        first = rig.preview("actor-1")
        second = rig.preview("actor-2")
        assert first is not None and second is not None
        previews = (first, second)
        rig.coordinator.store.update_barrier = Barrier(2)

        # When
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = tuple(
                pool.submit(
                    rig.confirm,
                    previews[index].token,
                    f"actor-{index + 1}",
                )
                for index in range(2)
            )
            statuses = tuple(future.result(timeout=2).status for future in futures)

        # Then
        self.assertEqual(statuses.count(ReconciliationStatus.RECONCILED), 1)
        self.assertEqual(len(rig.coordinator.view().telegram_message_ids), 2)
        self.assertEqual(len(rig.coordinator.transports.requests), 1)


__all__ = [
    "TelegramRecoveryReconciliationFaultTests",
    "TelegramRecoveryReconciliationRaceTests",
    "TelegramRecoveryReconciliationTests",
]


if __name__ == "__main__":
    _ = unittest.main()
