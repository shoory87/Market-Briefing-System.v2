from __future__ import annotations

import unittest

from market_briefing.telegram_recovery_coordinator import (
    RecoveryCoordinatorCheckpoint,
)
from market_briefing.telegram_recovery_coordinator_store import RecoveryCaseUpdate
from market_briefing.telegram_recovery_events import (
    PartSentEvent,
    PartUnknownEvent,
    RemoteSentAttestedEvent,
)
from market_briefing.telegram_recovery_identities import (
    ActorRefDigest,
    EventId,
    EventSequence,
    ReconciliationId,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_reducer_error import RecoveryTransitionError
from market_briefing.telegram_recovery_view import PartStatus
from tests.telegram_recovery_coordinator_support import (
    CoordinatorRig,
    InjectedCoordinatorCrash,
)


class TelegramRecoveryCoordinatorAttestationTests(unittest.TestCase):
    def test_task10_attestation_model_linearizes_before_late_outcome(self) -> None:
        # Given: a call returned, then its worker crashed before outcome CAS
        rig = CoordinatorRig()
        token = rig.issue()
        rig.queue_response(202)
        rig.checkpoints.crash_at = RecoveryCoordinatorCheckpoint.TRANSPORT_RETURNED
        with self.assertRaises(InjectedCoordinatorCrash):
            _ = rig.coordinator().confirm(rig.request(token))
        prepared = rig.store.read_case(rig.case_id)
        attempt = rig.view().prepared_attempt
        assert attempt is not None
        sequence = int(prepared.envelope.logical_revision) + 1
        unknown = PartUnknownEvent(
            event_type="PART_UNKNOWN",
            event_id=EventId("task10-unknown"),
            case_id=prepared.envelope.case_id,
            origin_id=prepared.envelope.origin.origin_id,
            sequence=EventSequence(sequence),
            occurred_at=rig.clock(),
            approval_id=attempt.approval_id,
            lease_id=attempt.lease_id,
            attempt_id=attempt.attempt_id,
            part=attempt.part,
            uncertainty_code="outcome_store_unavailable",
        )
        stored_unknown = rig.store.compare_and_swap_events(
            RecoveryCaseUpdate(prepared, (unknown,))
        )
        attested = RemoteSentAttestedEvent(
            event_type="REMOTE_SENT_ATTESTED",
            event_id=EventId("task10-attested"),
            case_id=prepared.envelope.case_id,
            origin_id=prepared.envelope.origin.origin_id,
            sequence=EventSequence(sequence + 1),
            occurred_at=rig.clock(),
            reconciliation_id=ReconciliationId("task10-reconciliation"),
            attempt_id=attempt.attempt_id,
            part=attempt.part,
            actor_ref_digest=ActorRefDigest("a" * 64),
            telegram_message_id=TelegramMessageId(202),
        )
        stored_attested = rig.store.compare_and_swap_events(
            RecoveryCaseUpdate(stored_unknown, (attested,))
        )
        late = PartSentEvent(
            event_type="PART_SENT",
            event_id=EventId("task10-late-outcome"),
            case_id=prepared.envelope.case_id,
            origin_id=prepared.envelope.origin.origin_id,
            sequence=EventSequence(sequence + 2),
            occurred_at=rig.clock(),
            approval_id=attempt.approval_id,
            lease_id=attempt.lease_id,
            attempt_id=attempt.attempt_id,
            part=attempt.part,
            telegram_message_id=TelegramMessageId(202),
        )

        # When / Then: Task 10 wins; the late worker cannot overwrite or call again
        with self.assertRaises(RecoveryTransitionError):
            _ = rig.store.compare_and_swap_events(
                RecoveryCaseUpdate(stored_attested, (late,))
            )
        self.assertEqual(rig.view().parts[1].status, PartStatus.SENT)
        self.assertEqual(len(rig.transports.requests), 1)
