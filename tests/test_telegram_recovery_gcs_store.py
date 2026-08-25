from __future__ import annotations

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from google.api_core.exceptions import ServiceUnavailable

from market_briefing.telegram_recovery_gcs_store import GcsTelegramRecoveryStore
from market_briefing.telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
    OriginId,
)
from market_briefing.telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
    StorageGeneration,
)
from tests.telegram_recovery_gcs_test_support import (
    FakeStorageClient,
    FakeStoredObject,
    configured_store,
)
from tests.telegram_recovery_test_support import (
    legal_recovery_events,
    recovery_envelope,
)


def _revision(number: int):
    return recovery_envelope(legal_recovery_events()[:number])


class TelegramRecoveryGcsStoreTests(unittest.TestCase):
    def test_roundtrip_uses_exact_paths_create_preconditions_and_opaque_generations(
        self,
    ) -> None:
        # Given
        store, client = configured_store()
        catalog = store.read_catalog()

        # When
        first = store.create_case(
            _revision(1), expected_catalog_generation=catalog.generation
        )
        second = store.compare_and_swap_case(
            _revision(2), expected_generation=first.generation
        )
        third = store.compare_and_swap_case(
            _revision(3), expected_generation=second.generation
        )

        # Then
        self.assertEqual(
            (first.generation, second.generation, third.generation), ("7", "42", "9001")
        )
        self.assertEqual(store.read_case(CaseId("case-1")), third)
        self.assertEqual(
            store.read_event(CaseId("case-1"), EventSequence(3)).event,
            third.envelope.events[2],
        )
        self.assertEqual(
            store.read_owner(IdempotencyKeyDigest("d" * 64)).origin_id,
            OriginId("origin-1"),
        )
        self.assertEqual(
            store.read_catalog().catalog.cases[0].case_id, CaseId("case-1")
        )
        creates = {
            (key, condition)
            for method, key, condition in client.calls
            if method == "upload" and condition == 0
        }
        self.assertTrue(
            {
                ("telegram_recovery/cases/case-1.json", 0),
                ("telegram_recovery/owners/" + "d" * 64 + ".json", 0),
                ("telegram_recovery/cases/case-1/events/00000001.json", 0),
            }.issubset(creates)
        )
        self.assertIn(
            ("upload", "telegram_recovery/catalog.json", "catalog-7"), client.calls
        )
        self.assertIn(
            ("upload", "telegram_recovery/cases/case-1.json", "42"), client.calls
        )
        self.assertEqual(client.list_calls, 0)

    def test_stale_update_maps_412_to_conflict_without_replacing_case(self) -> None:
        # Given
        store, client = configured_store()
        first = store.create_case(
            _revision(1), expected_catalog_generation=store.read_catalog().generation
        )
        before = client.objects["telegram_recovery/cases/case-1.json"].payload

        # When / Then
        with self.assertRaises(RecoveryStoreConflictError) as caught:
            _ = store.compare_and_swap_case(
                _revision(2), expected_generation=StorageGeneration("stale")
            )
        self.assertEqual(
            client.objects["telegram_recovery/cases/case-1.json"].payload, before
        )
        self.assertNotIn("SECRET", str(caught.exception))
        self.assertEqual(first.generation, StorageGeneration("7"))

    def test_failed_case_cas_keeps_staged_event_non_authoritative(self) -> None:
        # Given
        store, client = configured_store()
        created = store.create_case(
            _revision(1), expected_catalog_generation=store.read_catalog().generation
        )
        client.generations["telegram_recovery/cases/case-1.json"].clear()

        # When / Then
        with self.assertRaises(RecoveryStoreUnavailableError):
            _ = store.compare_and_swap_case(
                _revision(2), expected_generation=created.generation
            )
        self.assertEqual(store.read_case(CaseId("case-1")), created)
        with self.assertRaises(RecoveryStoreNotFoundError):
            _ = store.read_event(CaseId("case-1"), EventSequence(2))

    def test_create_conflict_wrong_owner_and_missing_objects_fail_closed(self) -> None:
        # Given
        store, client = configured_store()
        generation = store.read_catalog().generation
        _ = store.create_case(_revision(1), expected_catalog_generation=generation)
        before = dict(client.objects)

        # When / Then
        with self.assertRaises(RecoveryStoreConflictError):
            _ = store.create_case(
                _revision(1),
                expected_catalog_generation=store.read_catalog().generation,
            )
        self.assertEqual(client.objects, before)
        with self.assertRaises(RecoveryStoreNotFoundError):
            _ = store.read_case(CaseId("missing"))

    def test_wrong_owner_conflict_creates_no_second_case_or_event(self) -> None:
        # Given
        store, client = configured_store()
        _ = store.create_case(
            _revision(1), expected_catalog_generation=store.read_catalog().generation
        )
        first = _revision(1)
        other_case_id = CaseId("case-2")
        other_origin_id = OriginId("origin-2")
        other = first.model_copy(
            update={
                "case_id": other_case_id,
                "origin": first.origin.model_copy(
                    update={"origin_id": other_origin_id}
                ),
                "events": (
                    first.events[0].model_copy(
                        update={"case_id": other_case_id, "origin_id": other_origin_id}
                    ),
                ),
            }
        )

        # When / Then
        with self.assertRaises(RecoveryStoreConflictError):
            _ = store.create_case(
                other, expected_catalog_generation=store.read_catalog().generation
            )
        self.assertNotIn("telegram_recovery/cases/case-2.json", client.objects)
        self.assertNotIn(
            "telegram_recovery/cases/case-2/events/00000001.json", client.objects
        )

    def test_concurrent_cas_has_one_winner_and_no_partial_replacement(self) -> None:
        # Given
        store, _ = configured_store()
        created = store.create_case(
            _revision(1), expected_catalog_generation=store.read_catalog().generation
        )
        barrier = Barrier(3)

        def contender() -> str:
            _ = barrier.wait()
            try:
                _ = store.compare_and_swap_case(
                    _revision(2), expected_generation=created.generation
                )
            except RecoveryStoreConflictError:
                return "conflict"
            return "winner"

        # When
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = (pool.submit(contender), pool.submit(contender))
            _ = barrier.wait()
            outcomes = sorted(future.result(timeout=2) for future in futures)

        # Then
        self.assertEqual(outcomes, ["conflict", "winner"])
        self.assertEqual(
            int(store.read_case(CaseId("case-1")).envelope.logical_revision), 2
        )

    def test_cloud_outage_is_redacted_and_never_falls_back_or_mutates(self) -> None:
        # Given
        store, client = configured_store()
        before = dict(client.objects)
        client.failure = ServiceUnavailable("raw API response token=SECRET")

        # When / Then
        with self.assertRaises(RecoveryStoreUnavailableError) as caught:
            _ = store.read_catalog()
        self.assertNotIn("SECRET", str(caught.exception))
        self.assertEqual(client.objects, before)
        self.assertEqual(client.list_calls, 0)

    def test_default_credentials_binds_the_validated_project(self) -> None:
        # Given
        client = FakeStorageClient()

        # When
        with patch("google.cloud.storage.Client", return_value=client) as factory:
            store = GcsTelegramRecoveryStore.from_default_credentials(
                "briefing-artifacts", project_id="marketsignalnote-v2"
            )

        # Then
        self.assertEqual(store.read_catalog().generation, "catalog-7")
        factory.assert_called_once_with(project="marketsignalnote-v2")
        self.assertEqual(client.bucket_names, ["briefing-artifacts"])

    def test_constructor_rejects_unsafe_names_and_prefixes(self) -> None:
        # Given
        client = FakeStorageClient()

        # When / Then
        with self.assertRaises(ValueError):
            _ = GcsTelegramRecoveryStore.from_default_credentials(
                "briefing-artifacts", project_id="../SECRET"
            )
        for bucket, prefix in (
            ("bucket;secret", "telegram_recovery/"),
            ("briefing-artifacts", "../telegram_recovery/"),
            ("briefing-artifacts", "other/"),
        ):
            with self.assertRaises(ValueError):
                _ = GcsTelegramRecoveryStore(client, bucket, prefix=prefix)

    def test_point_reads_reject_traversal_before_requesting_an_object(self) -> None:
        # Given
        store, client = configured_store()

        # When / Then
        with self.assertRaises(ValueError):
            _ = store.read_case(CaseId("../SECRET"))
        with self.assertRaises(ValueError):
            _ = store.read_owner(IdempotencyKeyDigest("../SECRET"))
        with self.assertRaises(ValueError):
            _ = store.read_event(CaseId("case-1"), EventSequence(0))
        self.assertEqual(client.requested_keys, [])

    def test_corrupt_cloud_payload_is_safe_unavailable(self) -> None:
        # Given
        store, client = configured_store()
        client.objects["telegram_recovery/catalog.json"] = FakeStoredObject(
            json.dumps({"cases": [{"case_id": "../SECRET"}]}).encode(),
            "catalog-7",
        )

        # When / Then
        with self.assertRaises(RecoveryStoreUnavailableError) as caught:
            _ = store.read_catalog()
        self.assertNotIn("SECRET", str(caught.exception))


if __name__ == "__main__":
    _ = unittest.main()
