from __future__ import annotations

import unittest

from market_briefing.telegram_recovery_identities import CaseId
from market_briefing.telegram_recovery_reconciliation import (
    TelegramRecoveryReconciliationService,
)
from market_briefing.telegram_recovery_reconciliation_candidate import (
    ReconciliationCandidateStatus,
    TelegramRecoveryReconciliationCandidateService,
)
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
)
from tests.telegram_recovery_coordinator_support import changed_target
from tests.telegram_recovery_reconciliation_support import ReconciliationRig


class Task17ATransportResponseEvidenceTests(unittest.TestCase):
    def test_unbacked_positive_message_id_cannot_reconcile(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_unknown()

        # When
        candidate = TelegramRecoveryReconciliationCandidateService(rig.sources()).read(
            rig.coordinator.case_id, rig.coordinator.clock()
        )
        preview = rig.preview()

        # Then
        self.assertEqual(candidate.status, ReconciliationCandidateStatus.ABSENT)
        self.assertIsNone(preview)

    def test_definite_response_is_evidence_backed_before_outcome_failure(self) -> None:
        # Given
        rig = ReconciliationRig()

        # When
        rig.make_part_two_prepared_with_call_started()
        candidate = TelegramRecoveryReconciliationCandidateService(rig.sources()).read(
            rig.coordinator.case_id, rig.coordinator.clock()
        )
        preview = rig.preview()
        if preview is None:
            raise AssertionError("durable evidence must authorize preview")
        result = rig.confirm(preview.token)

        # Then
        self.assertEqual(candidate.status, ReconciliationCandidateStatus.CANDIDATE)
        self.assertEqual(result.status, "RECONCILED")
        self.assertEqual(rig.coordinator.transports.create_calls, 1)
        self.assertEqual(result.telegram_call_performed, False)
        self.assertIn(202, rig.coordinator.view().telegram_message_ids)

    def test_target_drift_invalidates_candidate_without_transport(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_evidenced()
        calls = rig.coordinator.transports.create_calls
        rig.coordinator.resolver.target = changed_target("chat_id")

        # When
        candidate = TelegramRecoveryReconciliationCandidateService(rig.sources()).read(
            rig.coordinator.case_id, rig.coordinator.clock()
        )

        # Then
        self.assertEqual(
            candidate.status,
            ReconciliationCandidateStatus.INTEGRITY_FAILED,
        )
        self.assertEqual(rig.coordinator.transports.create_calls, calls)

    def test_foreign_evidence_reference_fails_before_state_mutation(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_evidenced()
        preview = rig.preview()
        if preview is None:
            raise AssertionError("fixture must expose evidence")
        foreign = preview.evidence_reference.model_copy(
            update={
                "identity": preview.evidence_reference.identity.model_copy(
                    update={"case_id": CaseId("foreign-case")}
                )
            }
        )
        before = rig.coordinator.store.read_case(rig.coordinator.case_id)

        # When
        result = TelegramRecoveryReconciliationService(
            rig.sources(), rig.intents, rig.controls
        ).confirm(
            ReconciliationConfirmRequest(
                case_id=rig.coordinator.case_id,
                actor_subject="actor-1",
                token=preview.token,
                evidence_reference=foreign,
            )
        )

        # Then
        self.assertNotEqual(result.status, "RECONCILED")
        self.assertEqual(
            rig.coordinator.store.read_case(rig.coordinator.case_id),
            before,
        )
        self.assertEqual(rig.coordinator.transports.create_calls, 1)

    def test_evidence_store_outage_has_safe_unavailable_candidate(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_evidenced()
        rig.coordinator.response_evidence.read_outage = True

        # When
        candidate = TelegramRecoveryReconciliationCandidateService(rig.sources()).read(
            rig.coordinator.case_id, rig.coordinator.clock()
        )

        # Then
        self.assertEqual(
            candidate.status,
            ReconciliationCandidateStatus.UNAVAILABLE,
        )
        self.assertEqual(rig.coordinator.transports.create_calls, 1)

    def test_evidence_write_failure_blocks_outcome_and_later_calls(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.coordinator.response_evidence.create_outage = True
        rig.coordinator.queue_response(202)
        token = rig.coordinator.issue()

        # When
        first = rig.coordinator.coordinator().confirm(rig.coordinator.request(token))
        second = rig.coordinator.coordinator().confirm(rig.coordinator.request(token))

        # Then
        self.assertEqual(first.status, "RECONCILIATION_REQUIRED")
        self.assertEqual(second.status, "RECONCILIATION_REQUIRED")
        self.assertEqual(rig.coordinator.transports.create_calls, 1)
        self.assertIsNone(rig.preview())


if __name__ == "__main__":
    _ = unittest.main()
