from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationStore
from market_briefing.telegram_recovery_coordinator import (
    RecoveryCoordinatorCheckpoint,
    RecoveryCoordinatorStatus,
)
from market_briefing.telegram_recovery_coordinator_store import RecoveryCaseUpdate
from market_briefing.telegram_recovery_events import (
    PartSentEvent,
    PartUnknownEvent,
    RecoveryEvent,
    RemoteSentAttestedEvent,
)
from market_briefing.telegram_recovery_identities import (
    ActorRefDigest,
    EventId,
    EventSequence,
    ReconciliationId,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_store import RecoveryStoreConflictError
from market_briefing.telegram_recovery_view import PartStatus, PreparedAttemptView
from tests.telegram_recovery_coordinator_store_support import UpdateAction
from tests.telegram_recovery_coordinator_support import (
    CoordinatorRig,
    InjectedCoordinatorCrash,
)


class TelegramRecoveryCoordinatorCallStartedTests(unittest.TestCase):
    def test_call_started_write_or_verify_failure_never_invokes_transport(self) -> None:
        # Given / When / Then
        for phase in ("write", "verify"):
            with self.subTest(phase=phase):
                rig = CoordinatorRig()
                token = rig.issue()
                rig.queue_response(202)
                if phase == "write":
                    rig.audit.call_start_write_outages = 1
                if phase == "verify":
                    rig.audit.call_start_read_outages = 1
                result = rig.coordinator().confirm(rig.request(token))
                self.assertEqual(
                    result.status,
                    RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                )
                self.assertIsNotNone(rig.view().prepared_attempt)
                self.assertEqual(len(rig.transports.requests), 0)

    def test_crash_after_call_started_is_durable_unknown_without_call(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.queue_response(202)
        rig.checkpoints.crash_at = RecoveryCoordinatorCheckpoint.TRANSPORT_CALL_STARTED

        # When
        with self.assertRaises(InjectedCoordinatorCrash):
            _ = rig.coordinator().confirm(rig.request(token))
        rig.checkpoints.crash_at = None
        restarted = rig.coordinator().confirm(rig.request(token))

        # Then
        self.assertEqual(
            restarted.status,
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
        )
        self.assertEqual(len(rig.audit.call_starts), 1)
        self.assertIsNotNone(rig.view().prepared_attempt)
        self.assertEqual(len(rig.transports.requests), 0)

    def test_prepared_without_call_started_is_not_transport_unknown_proof(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.queue_response(202)
        rig.checkpoints.crash_at = RecoveryCoordinatorCheckpoint.ATTEMPT_PREPARED

        # When
        with self.assertRaises(InjectedCoordinatorCrash):
            _ = rig.coordinator().confirm(rig.request(token))

        # Then
        self.assertIsNotNone(rig.view().prepared_attempt)
        self.assertEqual(len(rig.audit.call_starts), 0)
        self.assertEqual(len(rig.transports.requests), 0)

    def test_outcome_store_outage_keeps_exact_call_started_unknown_proof(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.queue_response(202)
        rig.store.actions[3] = UpdateAction.OUTAGE
        rig.store.actions[4] = UpdateAction.OUTAGE

        # When
        result = rig.coordinator().confirm(rig.request(token))
        restarted = rig.coordinator().confirm(rig.request(token))

        # Then
        self.assertEqual(
            result.status,
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
        )
        self.assertFalse(result.next_authority_available)
        self.assertEqual(
            restarted.status,
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
        )
        self.assertEqual(len(rig.audit.call_starts), 1)
        call_started = next(iter(rig.audit.call_starts.values()))
        prepared = rig.view().prepared_attempt
        assert prepared is not None
        self.assertEqual(call_started.attempt_id, prepared.attempt_id)
        self.assertEqual(call_started.lease_id, prepared.lease_id)
        self.assertEqual(call_started.part, prepared.part)
        self.assertEqual(len(rig.transports.requests), 1)

    def test_duplicate_token_issuance_is_rejected_create_only(self) -> None:
        # Given
        rig = CoordinatorRig()
        rig.confirmations = RecoveryConfirmationStore(
            rig.intents,
            token_factory=lambda: "duplicate-task9-token",
        )

        # When
        first = rig.issue()

        # Then
        with self.assertRaisesRegex(AssertionError, "fixture must issue"):
            _ = rig.issue()
        rig.queue_response(202)
        result = rig.coordinator().confirm(rig.request(first))
        self.assertEqual(result.status, RecoveryCoordinatorStatus.ADVANCED)
        self.assertEqual(len(rig.transports.requests), 1)

    def test_outcome_and_attestation_batches_race_at_same_generation(self) -> None:
        # Given / When / Then
        for order in (("outcome", "attestation"), ("attestation", "outcome")):
            with self.subTest(order=order):
                rig = CoordinatorRig()
                token = rig.issue()
                rig.queue_response(202)
                rig.checkpoints.crash_at = (
                    RecoveryCoordinatorCheckpoint.TRANSPORT_RETURNED
                )
                with self.assertRaises(InjectedCoordinatorCrash):
                    _ = rig.coordinator().confirm(rig.request(token))
                self.assertEqual(len(rig.audit.call_starts), 1)
                prepared = rig.store.read_case(rig.case_id)
                attempt = rig.view().prepared_attempt
                assert attempt is not None
                sequence = int(prepared.envelope.logical_revision) + 1
                outcome = _sent_outcome(rig, attempt, sequence)
                attestation = _attestation_batch(rig, attempt, sequence)
                candidates = {
                    "outcome": (outcome,),
                    "attestation": attestation,
                }
                rig.store.update_barrier = Barrier(2)
                contended_store = rig.store
                contended_current = prepared

                def contend(events: tuple[RecoveryEvent, ...]) -> str:
                    try:
                        _ = contended_store.compare_and_swap_events(
                            RecoveryCaseUpdate(contended_current, events)
                        )
                    except RecoveryStoreConflictError:
                        return "lost"
                    return "won"

                with ThreadPoolExecutor(max_workers=2) as pool:
                    futures = tuple(
                        pool.submit(contend, candidates[name]) for name in order
                    )
                    results = tuple(future.result(timeout=2) for future in futures)
                rig.store.update_barrier = None
                self.assertEqual(results.count("won"), 1)
                self.assertEqual(results.count("lost"), 1)
                self.assertEqual(rig.view().parts[1].status, PartStatus.SENT)
                self.assertEqual(rig.view().telegram_message_ids, {101, 202})
                self.assertEqual(len(rig.transports.requests), 1)


def _sent_outcome(
    rig: CoordinatorRig,
    attempt: PreparedAttemptView,
    sequence: int,
) -> PartSentEvent:
    envelope = rig.store.read_case(rig.case_id).envelope
    return PartSentEvent(
        event_type="PART_SENT",
        event_id=EventId("barrier-late-outcome"),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(sequence),
        occurred_at=rig.clock(),
        approval_id=attempt.approval_id,
        lease_id=attempt.lease_id,
        attempt_id=attempt.attempt_id,
        part=attempt.part,
        telegram_message_id=TelegramMessageId(202),
    )


def _attestation_batch(
    rig: CoordinatorRig,
    attempt: PreparedAttemptView,
    sequence: int,
) -> tuple[RecoveryEvent, ...]:
    envelope = rig.store.read_case(rig.case_id).envelope
    unknown = PartUnknownEvent(
        event_type="PART_UNKNOWN",
        event_id=EventId("barrier-unknown"),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(sequence),
        occurred_at=rig.clock(),
        approval_id=attempt.approval_id,
        lease_id=attempt.lease_id,
        attempt_id=attempt.attempt_id,
        part=attempt.part,
        uncertainty_code="outcome_store_unavailable",
    )
    attested = RemoteSentAttestedEvent(
        event_type="REMOTE_SENT_ATTESTED",
        event_id=EventId("barrier-attested"),
        case_id=envelope.case_id,
        origin_id=envelope.origin.origin_id,
        sequence=EventSequence(sequence + 1),
        occurred_at=rig.clock(),
        reconciliation_id=ReconciliationId("barrier-reconciliation"),
        attempt_id=attempt.attempt_id,
        part=attempt.part,
        actor_ref_digest=ActorRefDigest("a" * 64),
        telegram_message_id=TelegramMessageId(202),
    )
    return unknown, attested
