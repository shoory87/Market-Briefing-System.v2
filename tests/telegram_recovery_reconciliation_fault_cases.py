from __future__ import annotations

import unittest

from market_briefing.telegram_recovery_identities import (
    ApprovalId,
    AttemptId,
    EventSequence,
    LeaseId,
)
from market_briefing.telegram_recovery_reconciliation import (
    TelegramRecoveryReconciliationService,
)
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationControls,
    ReconciliationStatus,
)
from market_briefing.telegram_recovery_view import PartStatus
from tests.telegram_recovery_coordinator_store_support import UpdateAction
from tests.telegram_recovery_reconciliation_support import ReconciliationRig


class TelegramRecoveryReconciliationFaultTests(unittest.TestCase):
    def test_wrong_call_start_attempt_fence_part_and_revision_issue_no_preview(
        self,
    ) -> None:
        # Given / When / Then
        rigs = tuple(ReconciliationRig() for _ in range(4))
        for rig in rigs:
            rig.make_part_two_prepared_with_call_started()
        records = tuple(
            next(iter(rig.coordinator.audit.call_starts.items())) for rig in rigs
        )
        updates = (
            {"attempt_id": AttemptId("wrong-attempt")},
            {
                "approval_id": ApprovalId("wrong-approval"),
                "lease_id": LeaseId("wrong-lease"),
            },
            {"part": rigs[2].coordinator.view().parts[2].part},
            {
                "logical_revision": EventSequence(
                    int(records[3][1].logical_revision) + 1
                )
            },
        )
        for rig, (call_id, started), update in zip(rigs, records, updates, strict=True):
            rig.coordinator.audit.call_starts[call_id] = started.model_copy(
                update=update
            )
            calls = len(rig.coordinator.transports.requests)
            self.assertIsNone(rig.preview())
            self.assertEqual(len(rig.coordinator.transports.requests), calls)

    def test_call_start_read_outage_issues_no_preview(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_prepared_with_call_started()
        rig.coordinator.audit.call_start_read_outages = 1
        calls = len(rig.coordinator.transports.requests)

        # When
        preview = rig.preview()

        # Then
        self.assertIsNone(preview)
        self.assertEqual(len(rig.coordinator.transports.requests), calls)

    def test_reconciliation_cas_outage_mutates_nothing_and_can_retry(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_evidenced()
        preview = rig.preview()
        assert preview is not None
        before = rig.coordinator.store.read_case(rig.coordinator.case_id)
        next_update = rig.coordinator.store.update_calls + 1
        rig.coordinator.store.actions[next_update] = UpdateAction.OUTAGE
        calls = len(rig.coordinator.transports.requests)

        # When
        unavailable = rig.confirm(preview.token)
        after_outage = rig.coordinator.store.read_case(rig.coordinator.case_id)
        recovered = rig.confirm(preview.token)

        # Then
        self.assertEqual(unavailable.status, ReconciliationStatus.UNAVAILABLE)
        self.assertEqual(after_outage, before)
        self.assertEqual(recovered.status, ReconciliationStatus.RECONCILED)
        self.assertNotEqual(
            rig.coordinator.store.read_case(rig.coordinator.case_id), before
        )
        self.assertEqual(len(rig.coordinator.transports.requests), calls)

    def test_corrupt_authoritative_unknown_proof_issues_no_preview(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_evidenced()
        sequence = rig.coordinator.store.read_case(
            rig.coordinator.case_id
        ).envelope.logical_revision
        rig.coordinator.store.corrupt_authoritative_event(sequence)

        # When
        preview = rig.preview()

        # Then
        self.assertIsNone(preview)
        self.assertEqual(len(rig.intents.values), 0)

    def test_reconciliation_id_collision_fails_without_partial_batch(self) -> None:
        # Given
        rig = ReconciliationRig()
        rig.make_part_two_evidenced()
        first = rig.preview()
        assert first is not None
        accepted = rig.confirm(first.token)
        self.assertEqual(accepted.status, ReconciliationStatus.RECONCILED)
        existing = rig.coordinator.view().reconciliation
        assert existing is not None
        rig.coordinator.store.actions[7] = UpdateAction.OUTAGE
        rig.coordinator.queue_response(303)
        _ = rig.coordinator.coordinator().confirm(
            rig.coordinator.request(rig.coordinator.issue())
        )
        final = rig.preview()
        assert final is not None
        before = rig.coordinator.store.read_case(rig.coordinator.case_id)
        controls = ReconciliationControls(
            clock=rig.controls.clock,
            token_factory=rig.controls.token_factory,
            event_id_factory=rig.controls.event_id_factory,
            reconciliation_id_factory=lambda: existing.reconciliation_id,
        )
        request = ReconciliationConfirmRequest.model_validate(
            {
                "case_id": rig.coordinator.case_id,
                "actor_subject": "actor-1",
                "token": final.token,
                "evidence_reference": final.evidence_reference,
            }
        )

        # When
        result = TelegramRecoveryReconciliationService(
            rig.sources(), rig.intents, controls
        ).confirm(request)

        # Then
        self.assertEqual(result.status, ReconciliationStatus.UNAVAILABLE)
        self.assertEqual(
            rig.coordinator.store.read_case(rig.coordinator.case_id), before
        )
        self.assertEqual(
            rig.coordinator.view().parts[2].status,
            PartStatus.PROVEN_UNATTEMPTED,
        )
        self.assertIsNotNone(rig.coordinator.view().prepared_attempt)
