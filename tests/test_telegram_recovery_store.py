from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
import hashlib
from threading import Barrier, Lock
import unittest

from market_briefing.telegram_recovery_envelope import TelegramRecoveryEnvelope
from market_briefing.telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
    OriginId,
)
from market_briefing.telegram_recovery_store import (
    InMemoryTelegramRecoveryStore,
    RecoveryCatalogCase,
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreOperation,
    RecoveryStoreUnavailableError,
    StorageGeneration,
    recovery_event_object_key,
)
from tests.telegram_recovery_test_support import (
    legal_recovery_events,
    recovery_envelope,
    retryable_opened_event,
)


_CASE_GENERATIONS = tuple(
    StorageGeneration(value) for value in ("7", "42", "9001", "next-case")
)
_CATALOG_GENERATIONS = tuple(
    StorageGeneration(value) for value in ("catalog-7", "catalog-42", "catalog-9001")
)


def _store() -> InMemoryTelegramRecoveryStore:
    return InMemoryTelegramRecoveryStore(
        case_generations=_CASE_GENERATIONS,
        catalog_generations=_CATALOG_GENERATIONS,
    )


def _revision(revision: int) -> TelegramRecoveryEnvelope:
    return recovery_envelope(legal_recovery_events()[:revision])


def _identity_envelope(
    case_id: CaseId,
    origin_id: OriginId,
    digest: IdempotencyKeyDigest,
) -> TelegramRecoveryEnvelope:
    opened = retryable_opened_event().model_copy(
        update={"case_id": case_id, "origin_id": origin_id}
    )
    origin = recovery_envelope((retryable_opened_event(),)).origin.model_copy(
        update={"origin_id": origin_id, "idempotency_key_digest": digest}
    )
    return TelegramRecoveryEnvelope(
        schema_version="telegram_partial_recovery.v1",
        case_id=case_id,
        origin=origin,
        parts=recovery_envelope((retryable_opened_event(),)).parts,
        events=(opened,),
        logical_revision=EventSequence(1),
    )


class TelegramRecoveryStoreTests(unittest.TestCase):
    def test_cas_reports_typed_not_found_when_case_does_not_exist(self) -> None:
        # Given
        store = _store()

        # When / Then
        with self.assertRaises(RecoveryStoreNotFoundError):
            _ = store.compare_and_swap_case(
                _revision(2),
                expected_generation=StorageGeneration("7"),
            )

    def test_create_point_read_owner_catalog_and_event_are_exact(self) -> None:
        # Given
        store = _store()
        initial_catalog = store.read_catalog()
        original_key = "scheduled:2026-08-23:execution-1"
        digest = IdempotencyKeyDigest(
            hashlib.sha256(original_key.encode("utf-8")).hexdigest()
        )
        envelope = _identity_envelope(
            CaseId("case-hash"), OriginId("origin-hash"), digest
        )

        # When
        created = store.create_case(
            envelope,
            expected_catalog_generation=initial_catalog.generation,
        )

        # Then
        self.assertEqual(created.generation, StorageGeneration("7"))
        self.assertEqual(store.read_case(envelope.case_id), created)
        self.assertEqual(store.read_owner(digest).case_id, envelope.case_id)
        catalog = store.read_catalog()
        self.assertEqual(
            catalog.catalog.cases, (RecoveryCatalogCase(envelope.case_id),)
        )
        self.assertEqual(catalog.generation, StorageGeneration("catalog-42"))
        event = store.read_event(envelope.case_id, EventSequence(1))
        self.assertEqual(event.event, envelope.events[0])
        self.assertEqual(
            event.object_key,
            recovery_event_object_key(envelope.case_id, EventSequence(1)),
        )

    def test_create_is_case_owner_and_catalog_generation_guarded(self) -> None:
        # Given
        store = _store()
        first = _revision(1)
        initial_catalog = store.read_catalog()
        _ = store.create_case(
            first, expected_catalog_generation=initial_catalog.generation
        )
        other = _identity_envelope(
            CaseId("case-2"),
            OriginId("origin-2"),
            first.origin.idempotency_key_digest,
        )

        # When / Then
        with self.assertRaises(RecoveryStoreConflictError):
            _ = store.create_case(
                first, expected_catalog_generation=store.read_catalog().generation
            )
        with self.assertRaises(RecoveryStoreConflictError):
            _ = store.create_case(
                other, expected_catalog_generation=store.read_catalog().generation
            )
        self.assertEqual(len(store.read_catalog().catalog.cases), 1)

    def test_stale_catalog_rejects_create_without_partial_mutation(self) -> None:
        # Given
        store = _store()
        stale_catalog_generation = store.read_catalog().generation
        first = _revision(1)
        _ = store.create_case(
            first, expected_catalog_generation=stale_catalog_generation
        )
        second = _identity_envelope(
            CaseId("case-2"), OriginId("origin-2"), IdempotencyKeyDigest("e" * 64)
        )

        # When / Then
        with self.assertRaises(RecoveryStoreConflictError):
            _ = store.create_case(
                second, expected_catalog_generation=stale_catalog_generation
            )
        with self.assertRaises(RecoveryStoreNotFoundError):
            _ = store.read_case(second.case_id)
        with self.assertRaises(RecoveryStoreNotFoundError):
            _ = store.read_owner(second.origin.idempotency_key_digest)

    def test_cas_accepts_one_event_and_roundtrips_opaque_generations(self) -> None:
        # Given
        store = _store()
        catalog_generation = store.read_catalog().generation
        created = store.create_case(
            _revision(1), expected_catalog_generation=catalog_generation
        )

        # When
        second = store.compare_and_swap_case(
            _revision(2), expected_generation=created.generation
        )
        third = store.compare_and_swap_case(
            _revision(3), expected_generation=second.generation
        )

        # Then
        self.assertEqual(
            (created.generation, second.generation, third.generation),
            tuple(StorageGeneration(value) for value in ("7", "42", "9001")),
        )
        self.assertEqual(int(third.envelope.logical_revision), 3)
        self.assertEqual(
            store.read_event(third.envelope.case_id, EventSequence(3)).event,
            third.envelope.events[2],
        )

    def test_cas_rejects_stale_generation_revision_jump_and_cross_origin(self) -> None:
        # Given
        store = _store()
        created = store.create_case(
            _revision(1), expected_catalog_generation=store.read_catalog().generation
        )
        second = store.compare_and_swap_case(
            _revision(2), expected_generation=created.generation
        )
        wrong_origin = _identity_envelope(
            second.envelope.case_id,
            OriginId("other-origin"),
            second.envelope.origin.idempotency_key_digest,
        )

        # When / Then
        for candidate, generation in (
            (_revision(3), created.generation),
            (_revision(4), second.generation),
            (wrong_origin, second.generation),
        ):
            with self.assertRaises(RecoveryStoreConflictError):
                _ = store.compare_and_swap_case(
                    candidate, expected_generation=generation
                )
        self.assertEqual(store.read_case(second.envelope.case_id), second)
        with self.assertRaises(RecoveryStoreNotFoundError):
            _ = store.read_event(second.envelope.case_id, EventSequence(3))

    def test_catalog_reference_cannot_stand_in_for_authoritative_case(self) -> None:
        # Given
        store = _store()
        envelope = _revision(1)
        _ = store.create_case(
            envelope, expected_catalog_generation=store.read_catalog().generation
        )

        # When
        discovered = store.read_catalog().catalog.cases[0]

        # Then
        self.assertEqual(discovered.case_id, envelope.case_id)
        self.assertEqual(
            tuple(field.name for field in fields(discovered)), ("case_id",)
        )
        authoritative = store.read_case(discovered.case_id)
        self.assertEqual(authoritative.envelope.origin, envelope.origin)

    def test_injected_cas_outage_leaves_case_and_event_objects_unchanged(self) -> None:
        # Given
        store = _store()
        created = store.create_case(
            _revision(1), expected_catalog_generation=store.read_catalog().generation
        )
        store.inject_outage(RecoveryStoreOperation.COMPARE_AND_SWAP_CASE)

        # When / Then
        with self.assertRaises(RecoveryStoreUnavailableError):
            _ = store.compare_and_swap_case(
                _revision(2), expected_generation=created.generation
            )
        self.assertEqual(store.read_case(created.envelope.case_id), created)
        with self.assertRaises(RecoveryStoreNotFoundError):
            _ = store.read_event(created.envelope.case_id, EventSequence(2))

    def test_read_outage_fails_closed_without_local_fallback(self) -> None:
        # Given
        store = _store()
        store.inject_outage(RecoveryStoreOperation.READ_CATALOG)

        # When / Then
        with self.assertRaises(RecoveryStoreUnavailableError):
            _ = store.read_catalog()

    def test_barrier_race_has_exactly_one_cas_winner(self) -> None:
        # Given
        store = _store()
        created = store.create_case(
            _revision(1), expected_catalog_generation=store.read_catalog().generation
        )
        barrier = Barrier(3)
        result_lock = Lock()
        outcomes: list[str] = []

        def contender() -> None:
            observed = store.read_case(created.envelope.case_id)
            _ = barrier.wait()
            try:
                _ = store.compare_and_swap_case(
                    _revision(2), expected_generation=observed.generation
                )
                outcome = "winner"
            except RecoveryStoreConflictError:
                outcome = "conflict"
            with result_lock:
                outcomes.append(outcome)

        # When
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = (pool.submit(contender), pool.submit(contender))
            _ = barrier.wait()
            for future in futures:
                future.result(timeout=2)

        # Then
        self.assertEqual(sorted(outcomes), ["conflict", "winner"])
        self.assertEqual(
            int(store.read_case(created.envelope.case_id).envelope.logical_revision), 2
        )


if __name__ == "__main__":
    _ = unittest.main()
