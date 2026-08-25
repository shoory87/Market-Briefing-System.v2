from __future__ import annotations

import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from market_briefing.durable_idempotency import FileIdempotencyStore
from market_briefing.telegram_recovery_memory_store import OriginStoreCounts
from market_briefing.telegram_recovery_origin_evidence import (
    OriginExecution,
    PostPersistenceOriginCapture,
)
from market_briefing.telegram_recovery_reducer import replay_recovery
from market_briefing.telegram_recovery_store import (
    RecoveryStoreOperation,
)
from market_briefing.telegram_recovery_view import CaseState, PartStatus
from market_briefing.telegram_sender_models import TelegramSendResult
from tests.telegram_recovery_origin_failure_cases import (
    TelegramRecoveryOriginFailureTests,
)
from tests.telegram_recovery_origin_support import (
    START,
    ConsistencyScenario,
    consistency_input,
    origin_input,
    pin_writer,
    recovery_store,
)
from tests.telegram_sender_test_support import OrderedRecoveryStore


from tests.telegram_recovery_origin_evidence_consistency import (
    capture_post_persistence_origin as capture_post_persistence_origin,
    consistency_driver_lines as consistency_driver_lines,
)


class TelegramRecoveryOriginEvidenceTests(unittest.TestCase):
    def test_final_consistency_pass_precedes_every_recovery_store_call(self) -> None:
        # Given
        value, durable_reader, idempotency_reader, events = consistency_input()
        store = OrderedRecoveryStore(events)

        # When
        captured = capture_post_persistence_origin(value, store)

        # Then
        if captured is None:
            self.fail("stable evidence was rejected")
        self.assertEqual(durable_reader.first_read_count, 7)
        self.assertEqual(durable_reader.second_read_count, 7)
        self.assertEqual(idempotency_reader.read_count, 2)
        first = [index for index, event in enumerate(events) if ":1" in event]
        second = [index for index, event in enumerate(events) if ":2" in event]
        recovery = [
            index for index, event in enumerate(events) if event.startswith("recovery:")
        ]
        self.assertLess(max(first), min(second))
        self.assertLess(max(second), min(recovery))

    def test_mutation_after_all_seven_first_reads_grants_no_authority(self) -> None:
        # Given
        names = tuple(
            item.relative_path for item in origin_input().durable.pinned_objects
        )
        value, durable_reader, idempotency_reader, events = consistency_input(
            ConsistencyScenario(mutate_after_first=names)
        )
        store = OrderedRecoveryStore(events)
        self.assertEqual(durable_reader.current_mismatches(), 7)

        # When
        captured = capture_post_persistence_origin(value, store)

        # Then
        self.assertIsNone(captured)
        self.assertEqual(durable_reader.second_read_count, 7)
        self.assertEqual(idempotency_reader.read_count, 2)
        self.assertEqual(store.resource_counts(), OriginStoreCounts(0, 0, 0, 0))
        self.assertFalse(any(event.startswith("recovery:") for event in events))

    def test_mutation_during_second_pass_before_later_read_is_detected(self) -> None:
        # Given
        names = tuple(
            item.relative_path for item in origin_input().durable.pinned_objects
        )
        value, _, _, events = consistency_input(
            ConsistencyScenario(mutate_during_second=(1, names[4]))
        )
        store = OrderedRecoveryStore(events)

        # When
        captured = capture_post_persistence_origin(value, store)

        # Then
        self.assertIsNone(captured)
        self.assertEqual(store.resource_counts(), OriginStoreCounts(0, 0, 0, 0))
        self.assertFalse(any(event.startswith("recovery:") for event in events))

    def test_second_pass_missing_extra_and_outages_fail_closed(self) -> None:
        scenarios = (
            ConsistencyScenario(durable_failure=(4, "outage")),
            ConsistencyScenario(durable_failure=(4, "missing")),
            ConsistencyScenario(durable_failure=(4, "extra")),
            ConsistencyScenario(idempotency_outage_on_second=True),
            ConsistencyScenario(mutate_idempotency_after_first=True),
        )
        for scenario in scenarios:
            with self.subTest(scenario=scenario):
                # Given
                value, _, _, events = consistency_input(scenario)
                store = OrderedRecoveryStore(events)

                # When
                captured = capture_post_persistence_origin(value, store)

                # Then
                self.assertIsNone(captured)
                self.assertEqual(store.resource_counts(), OriginStoreCounts(0, 0, 0, 0))
                self.assertFalse(any(event.startswith("recovery:") for event in events))

    def test_explicit_hook_point_reads_terminal_idempotency_after_final_persistence(
        self,
    ) -> None:
        # Given
        value = origin_input()
        with TemporaryDirectory() as temp_dir:
            idempotency_store = FileIdempotencyStore(Path(temp_dir))
            write = idempotency_store.update(
                value.original.idempotency_key,
                value.idempotency.record,
            )
            recovery = recovery_store()
            hook = PostPersistenceOriginCapture(
                telegram=TelegramSendResult(
                    manifest={"dispatch_status": "partial_sent"},
                    manifest_path=Path("telegram_send_manifest.json"),
                    original_send_started_at_utc=value.original.started_at_utc,
                    origin_context=value.original,
                    idempotency_store=idempotency_store,
                    idempotency_write=write,
                ),
                recovery_store=recovery,
                pin_documents=pin_writer(),
                execution=OriginExecution(
                    execution_id=value.execution_id,
                    k_service=value.k_service,
                    run_dir=value.run_dir,
                ),
                now_utc=lambda: value.now_utc,
            )

            # When
            hook(value.durable)

        # Then
        catalog = recovery.read_catalog().catalog.cases
        self.assertEqual(len(catalog), 1)
        self.assertEqual(
            recovery.read_case(
                catalog[0].case_id
            ).envelope.origin.original_send_started_at_utc,
            value.original.started_at_utc,
        )

    def test_complete_post_final_evidence_creates_one_authoritative_case(self) -> None:
        # Given
        value = origin_input()
        store = recovery_store()

        # When
        captured = capture_post_persistence_origin(value, store)

        # Then
        if captured is None:
            self.fail("complete evidence did not create a recovery case")
        stored = store.read_case(captured.case_id)
        view = replay_recovery(stored.envelope)
        self.assertEqual(view.parts[0].status, PartStatus.SENT)
        self.assertEqual(view.parts[1].status, PartStatus.RETRYABLE_DEFINITE_FAILURE)
        self.assertEqual(view.parts[2].status, PartStatus.PROVEN_UNATTEMPTED)
        self.assertEqual(len(store.read_catalog().catalog.cases), 1)
        self.assertEqual(
            store.read_owner(captured.origin.idempotency_key_digest).case_id,
            captured.case_id,
        )

    def test_deadline_equality_is_created_atomically_closed_at_revision_two(
        self,
    ) -> None:
        # Given
        deadline = START + timedelta(minutes=30)
        value = origin_input(now_utc=deadline)
        store = recovery_store()
        store.inject_outage(RecoveryStoreOperation.COMPARE_AND_SWAP_CASE)

        # When
        captured = capture_post_persistence_origin(value, store)

        # Then
        if captured is None:
            self.fail("deadline evidence was not retained closed")
        stored = store.read_case(captured.case_id)
        self.assertEqual(int(stored.envelope.logical_revision), 2)
        self.assertEqual(
            tuple(event.event_type for event in stored.envelope.events),
            ("CASE_OPENED", "CASE_CLOSED"),
        )
        self.assertEqual(replay_recovery(stored.envelope).state, CaseState.CLOSED)

    def test_next_kst_midnight_caps_case_deadline(self) -> None:
        # Given
        start = datetime(2026, 8, 23, 14, 50, tzinfo=UTC)
        value = origin_input(now_utc=start + timedelta(minutes=1), started_at=start)

        # When
        captured = capture_post_persistence_origin(value, recovery_store())

        # Then
        if captured is None:
            self.fail("valid pre-midnight evidence was rejected")
        self.assertEqual(
            captured.origin.case_deadline,
            datetime(2026, 8, 23, 15, 0, tzinfo=UTC),
        )


__all__ = [
    "TelegramRecoveryOriginEvidenceTests",
    "TelegramRecoveryOriginFailureTests",
]
