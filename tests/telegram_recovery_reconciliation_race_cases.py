from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Barrier

from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationToken
from market_briefing.telegram_recovery_coordinator import RecoveryCoordinatorCheckpoint
from market_briefing.telegram_recovery_coordinator_store import RecoveryCaseUpdate
from market_briefing.telegram_recovery_events import PartSentEvent
from market_briefing.telegram_recovery_identities import (
    EventId,
    EventSequence,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationPreview,
    ReconciliationStatus,
)
from market_briefing.telegram_recovery_reducer import replay_recovery
from market_briefing.telegram_recovery_store import (
    RecoveryStoreConflictError,
    StoredRecoveryCase,
)
from market_briefing.telegram_recovery_view import CaseState
from tests.telegram_recovery_coordinator_support import InjectedCoordinatorCrash
from tests.telegram_recovery_reconciliation_support import ReconciliationRig


@dataclass(frozen=True, slots=True)
class PreparedRace:
    rig: ReconciliationRig
    token: RecoveryConfirmationToken
    preview: ReconciliationPreview
    prepared: StoredRecoveryCase
    outcome: PartSentEvent


def prepared_race() -> PreparedRace:
    rig = ReconciliationRig()
    token = rig.coordinator.issue()
    rig.coordinator.queue_response(202)
    rig.coordinator.checkpoints.crash_at = (
        RecoveryCoordinatorCheckpoint.RESPONSE_EVIDENCE_COMMITTED
    )
    crashed = False
    try:
        _ = rig.coordinator.coordinator().confirm(rig.coordinator.request(token))
    except InjectedCoordinatorCrash:
        crashed = True
    if not crashed:
        raise AssertionError("fixture must crash after the transport returns")
    prepared = rig.coordinator.store.read_case(rig.coordinator.case_id)
    attempt = replay_recovery(prepared.envelope).prepared_attempt
    if attempt is None:
        raise AssertionError("fixture must retain the prepared attempt")
    preview = rig.preview()
    if preview is None:
        raise AssertionError("matching CALL_STARTED must permit reconciliation")
    outcome = PartSentEvent(
        event_type="PART_SENT",
        event_id=EventId("task10-racing-outcome"),
        case_id=prepared.envelope.case_id,
        origin_id=prepared.envelope.origin.origin_id,
        sequence=EventSequence(int(prepared.envelope.logical_revision) + 1),
        occurred_at=rig.coordinator.clock(),
        approval_id=attempt.approval_id,
        lease_id=attempt.lease_id,
        attempt_id=attempt.attempt_id,
        part=attempt.part,
        telegram_message_id=TelegramMessageId(202),
    )
    return PreparedRace(rig, token, preview, prepared, outcome)


class TelegramRecoveryReconciliationRaceTests(unittest.TestCase):
    def test_barrier_race_has_exactly_one_durable_winner(self) -> None:
        # Given
        race = prepared_race()
        race.rig.coordinator.store.update_barrier = Barrier(2)

        # When
        with ThreadPoolExecutor(max_workers=2) as pool:
            attestation = pool.submit(race.rig.confirm, race.preview.token)
            late_outcome = pool.submit(
                race.rig.coordinator.store.compare_and_swap_events,
                RecoveryCaseUpdate(race.prepared, (race.outcome,)),
            )
            attestation_result = attestation.result(timeout=2)
            try:
                _ = late_outcome.result(timeout=2)
                outcome_won = True
            except RecoveryStoreConflictError:
                outcome_won = False

        # Then
        winners = int(
            attestation_result.status is ReconciliationStatus.RECONCILED
        ) + int(outcome_won)
        self.assertEqual(winners, 1)
        self.assertEqual(race.rig.coordinator.view().telegram_message_ids, {101, 202})
        self.assertEqual(len(race.rig.coordinator.transports.requests), 1)

    def test_durable_outcome_before_attestation_rejects_stale_intent(self) -> None:
        # Given
        race = prepared_race()

        # When
        _ = race.rig.coordinator.store.compare_and_swap_events(
            RecoveryCaseUpdate(race.prepared, (race.outcome,))
        )
        attestation = race.rig.confirm(race.preview.token)

        # Then
        self.assertEqual(attestation.status, ReconciliationStatus.STALE)
        self.assertEqual(race.rig.coordinator.view().state, CaseState.ACTION_REQUIRED)
        self.assertEqual(race.rig.coordinator.view().telegram_message_ids, {101, 202})

    def test_attestation_before_late_outcome_rejects_outcome_cas(self) -> None:
        # Given
        race = prepared_race()

        # When
        attestation = race.rig.confirm(race.preview.token)

        # Then
        self.assertEqual(attestation.status, ReconciliationStatus.RECONCILED)
        with self.assertRaises(RecoveryStoreConflictError):
            _ = race.rig.coordinator.store.compare_and_swap_events(
                RecoveryCaseUpdate(race.prepared, (race.outcome,))
            )
        self.assertEqual(race.rig.coordinator.view().state, CaseState.ACTION_REQUIRED)
        self.assertEqual(race.rig.coordinator.view().telegram_message_ids, {101, 202})
