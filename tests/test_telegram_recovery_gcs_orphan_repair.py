from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from google.api_core.exceptions import ServiceUnavailable

from market_briefing.telegram_recovery_coordinator_gcs import (
    GcsRecoveryCoordinatorStore,
)
from market_briefing.telegram_recovery_coordinator_store import RecoveryCaseUpdate
from market_briefing.telegram_recovery_gcs_store import GcsTelegramRecoveryStore
from market_briefing.telegram_recovery_identities import ActorRefDigest, EventId
from market_briefing.telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreUnavailableError,
)
from tests.telegram_recovery_gcs_test_support import configured_created_store
from tests.telegram_recovery_test_support import (
    legal_recovery_events,
    recovery_envelope,
)

_CASE_KEY = "telegram_recovery/cases/case-1.json"
_EVENT_TWO_KEY = "telegram_recovery/cases/case-1/events/00000002.json"


class TelegramRecoveryGcsOrphanRepairTests(unittest.TestCase):
    def test_direct_reviewer_case_adopts_event_after_aggregate_cas_outage(self) -> None:
        # Given
        store, client, created = configured_created_store()
        candidate = recovery_envelope(legal_recovery_events()[:2])
        client.failure = ServiceUnavailable("aggregate unavailable")
        client.failure_at = ("upload", _CASE_KEY)

        # When
        with self.assertRaises(RecoveryStoreUnavailableError):
            _ = store.compare_and_swap_case(
                candidate,
                expected_generation=created.generation,
            )
        staged = client.objects[_EVENT_TWO_KEY]
        restarted = GcsTelegramRecoveryStore(client, "briefing-artifacts")
        recovered = restarted.compare_and_swap_case(
            candidate,
            expected_generation=created.generation,
        )

        # Then
        self.assertEqual(int(recovered.envelope.logical_revision), 2)
        self.assertEqual(recovered.envelope.events[-1], candidate.events[-1])
        self.assertEqual(client.objects[_EVENT_TWO_KEY], staged)

    def test_restart_adopts_canonical_staged_authority_despite_metadata_drift(
        self,
    ) -> None:
        # Given
        _, client, created = configured_created_store()
        coordinator = GcsRecoveryCoordinatorStore(
            client,
            "briefing-artifacts",
            prefix="telegram_recovery/",
        )
        intended = legal_recovery_events()[1]
        client.failure = ServiceUnavailable("aggregate unavailable")
        client.failure_at = ("upload", _CASE_KEY)
        with self.assertRaises(RecoveryStoreUnavailableError):
            _ = coordinator.compare_and_swap_events(
                RecoveryCaseUpdate(created, (intended,))
            )
        staged = client.objects[_EVENT_TWO_KEY]
        retry = intended.model_copy(
            update={"occurred_at": intended.occurred_at + timedelta(seconds=1)}
        )

        # When
        restarted = GcsRecoveryCoordinatorStore(
            client,
            "briefing-artifacts",
            prefix="telegram_recovery/",
        )
        recovered = restarted.compare_and_swap_events(
            RecoveryCaseUpdate(created, (retry,))
        )

        # Then
        self.assertEqual(recovered.envelope.events[-1], intended)
        self.assertEqual(client.objects[_EVENT_TWO_KEY], staged)

    def test_batch_restart_adopts_each_staged_authority_event_atomically(self) -> None:
        # Given
        _, client, created = configured_created_store()
        coordinator = GcsRecoveryCoordinatorStore(
            client, "briefing-artifacts", prefix="telegram_recovery/"
        )
        authority = legal_recovery_events()[1:4]
        client.failure = ServiceUnavailable("aggregate unavailable")
        client.failure_at = ("upload", _CASE_KEY)
        with self.assertRaises(RecoveryStoreUnavailableError):
            _ = coordinator.compare_and_swap_events(
                RecoveryCaseUpdate(created, authority)
            )
        staged = tuple(
            client.objects[f"telegram_recovery/cases/case-1/events/{sequence:08d}.json"]
            for sequence in range(2, 5)
        )
        retries = tuple(
            event.model_copy(
                update={"occurred_at": event.occurred_at + timedelta(seconds=1)}
            )
            for event in authority
        )

        # When
        recovered = GcsRecoveryCoordinatorStore(
            client, "briefing-artifacts", prefix="telegram_recovery/"
        ).compare_and_swap_events(RecoveryCaseUpdate(created, retries))

        # Then
        self.assertEqual(recovered.envelope.events[1:], authority)
        self.assertEqual(
            tuple(
                client.objects[
                    f"telegram_recovery/cases/case-1/events/{sequence:08d}.json"
                ]
                for sequence in range(2, 5)
            ),
            staged,
        )

    def test_foreign_or_noncanonical_staged_event_is_never_adopted(self) -> None:
        # Given / When / Then
        for attack in ("foreign_authority", "foreign_identity", "noncanonical"):
            with self.subTest(attack=attack):
                _, client, created = configured_created_store()
                coordinator = GcsRecoveryCoordinatorStore(
                    client,
                    "briefing-artifacts",
                    prefix="telegram_recovery/",
                )
                intended = legal_recovery_events()[1]
                client.failure = ServiceUnavailable("aggregate unavailable")
                client.failure_at = ("upload", _CASE_KEY)
                with self.assertRaises(RecoveryStoreUnavailableError):
                    _ = coordinator.compare_and_swap_events(
                        RecoveryCaseUpdate(created, (intended,))
                    )
                if attack == "noncanonical":
                    stored = client.objects[_EVENT_TWO_KEY]
                    client.objects[_EVENT_TWO_KEY] = stored.__class__(
                        stored.payload + b" ", stored.generation
                    )
                    retry = intended
                elif attack == "foreign_authority":
                    retry = intended.model_copy(
                        update={"actor_ref_digest": ActorRefDigest("f" * 64)}
                    )
                else:
                    retry = intended.model_copy(
                        update={"event_id": EventId("foreign-event-id")}
                    )
                with self.assertRaises(RecoveryStoreConflictError):
                    _ = coordinator.compare_and_swap_events(
                        RecoveryCaseUpdate(created, (retry,))
                    )
                self.assertEqual(
                    int(
                        coordinator.read_case(
                            created.envelope.case_id
                        ).envelope.logical_revision
                    ),
                    1,
                )

    def test_concurrent_restart_retry_advances_aggregate_exactly_once(self) -> None:
        # Given
        _, client, created = configured_created_store()
        intended = legal_recovery_events()[1]
        first = GcsRecoveryCoordinatorStore(
            client, "briefing-artifacts", prefix="telegram_recovery/"
        )
        client.failure = ServiceUnavailable("aggregate unavailable")
        client.failure_at = ("upload", _CASE_KEY)
        with self.assertRaises(RecoveryStoreUnavailableError):
            _ = first.compare_and_swap_events(RecoveryCaseUpdate(created, (intended,)))

        barrier = Barrier(3)

        def retry() -> str:
            store = GcsRecoveryCoordinatorStore(
                client, "briefing-artifacts", prefix="telegram_recovery/"
            )
            _ = barrier.wait(timeout=2)
            try:
                _ = store.compare_and_swap_events(
                    RecoveryCaseUpdate(created, (intended,))
                )
            except RecoveryStoreConflictError:
                return "conflict"
            return "advanced"

        # When
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = (pool.submit(retry), pool.submit(retry))
            _ = barrier.wait(timeout=2)
            outcomes = sorted(future.result(timeout=2) for future in futures)

        # Then
        self.assertEqual(outcomes, ["advanced", "conflict"])
        self.assertEqual(
            int(first.read_case(created.envelope.case_id).envelope.logical_revision), 2
        )

    def test_every_state_transition_recovers_without_rewriting_staged_event(
        self,
    ) -> None:
        # Given / When / Then
        events = legal_recovery_events()
        for target_revision in range(2, len(events) + 1):
            with self.subTest(target_revision=target_revision):
                store, client, current = configured_created_store()
                for revision in range(2, target_revision):
                    current = store.compare_and_swap_case(
                        recovery_envelope(events[:revision]),
                        expected_generation=current.generation,
                    )
                candidate = recovery_envelope(events[:target_revision])
                event_key = (
                    f"telegram_recovery/cases/case-1/events/{target_revision:08d}.json"
                )
                client.failure = ServiceUnavailable("aggregate unavailable")
                client.failure_at = ("upload", _CASE_KEY)
                with self.assertRaises(RecoveryStoreUnavailableError):
                    _ = store.compare_and_swap_case(
                        candidate,
                        expected_generation=current.generation,
                    )
                staged = client.objects[event_key]
                retry_event = events[target_revision - 1].model_copy(
                    update={
                        "occurred_at": events[target_revision - 1].occurred_at
                        + timedelta(seconds=1)
                    }
                )
                retry = candidate.model_copy(
                    update={"events": (*candidate.events[:-1], retry_event)}
                )
                recovered = GcsTelegramRecoveryStore(
                    client, "briefing-artifacts"
                ).compare_and_swap_case(
                    retry,
                    expected_generation=current.generation,
                )
                self.assertEqual(
                    recovered.envelope.events[-1], events[target_revision - 1]
                )
                self.assertEqual(client.objects[event_key], staged)

    def test_generation_drift_and_already_advanced_aggregate_fail_closed(self) -> None:
        # Given
        store, client, created = configured_created_store()
        candidate = recovery_envelope(legal_recovery_events()[:2])
        client.failure = ServiceUnavailable("aggregate unavailable")
        client.failure_at = ("upload", _CASE_KEY)
        with self.assertRaises(RecoveryStoreUnavailableError):
            _ = store.compare_and_swap_case(
                candidate, expected_generation=created.generation
            )
        staged = client.objects[_EVENT_TWO_KEY]
        drifted = client.objects[_CASE_KEY]
        client.objects[_CASE_KEY] = drifted.__class__(drifted.payload, "drifted")

        # When / Then
        with self.assertRaises(RecoveryStoreConflictError):
            _ = store.compare_and_swap_case(
                candidate, expected_generation=created.generation
            )
        client.objects[_CASE_KEY] = drifted.__class__(
            candidate.model_dump_json().encode(), "advanced"
        )
        with self.assertRaises(RecoveryStoreConflictError):
            _ = store.compare_and_swap_case(
                candidate, expected_generation=created.generation
            )
        self.assertEqual(client.objects[_EVENT_TWO_KEY], staged)


if __name__ == "__main__":
    _ = unittest.main()
