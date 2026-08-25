from __future__ import annotations

import traceback
import unittest
from collections.abc import Callable

from google.api_core.exceptions import ServiceUnavailable

from market_briefing.telegram_recovery_gcs_store import GcsTelegramRecoveryStore
from market_briefing.telegram_recovery_identities import (
    IdempotencyKeyDigest,
    OriginId,
)
from market_briefing.telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)
from tests.telegram_recovery_gcs_test_support import (
    FakeStorageClient,
    configured_store,
)
from tests.telegram_recovery_test_support import (
    legal_recovery_events,
    recovery_envelope,
)


def _initial_envelope():
    return recovery_envelope(legal_recovery_events()[:1])


class TelegramRecoveryGcsStoreRepairTests(unittest.TestCase):
    def _assert_provider_failure_redacted(
        self,
        action: Callable[[], None],
        marker: str,
    ) -> None:
        try:
            action()
        except RecoveryStoreUnavailableError as caught:
            rendered = "".join(
                (
                    str(caught),
                    repr(caught),
                    repr(caught.__cause__),
                    repr(caught.__context__),
                    "".join(
                        traceback.format_exception(
                            type(caught), caught, caught.__traceback__
                        )
                    ),
                )
            )
            retains_cause = caught.__cause__ is not None
            retains_context = caught.__context__ is not None
        else:
            self.fail("provider outage must fail closed")
        self.assertNotIn(marker, rendered)
        self.assertFalse(retains_cause)
        self.assertFalse(retains_context)

    def test_read_provider_failure_retains_no_raw_exception_surface(self) -> None:
        # Given
        store, client = configured_store()
        marker = "RAW_PROVIDER_READ_SECRET"
        client.failure = ServiceUnavailable(marker)

        def read() -> None:
            _ = store.read_catalog()

        # When / Then
        self._assert_provider_failure_redacted(read, marker)

    def test_write_provider_failure_retains_no_raw_exception_surface(self) -> None:
        # Given
        store, client = configured_store()
        marker = "RAW_PROVIDER_WRITE_SECRET"
        owner_key = "telegram_recovery/owners/" + "d" * 64 + ".json"
        catalog_generation = store.read_catalog().generation
        client.failure = ServiceUnavailable(marker)
        client.failure_at = ("upload", owner_key)

        def create() -> None:
            _ = store.create_case(
                _initial_envelope(),
                expected_catalog_generation=catalog_generation,
            )

        # When / Then
        self._assert_provider_failure_redacted(create, marker)

    def test_duplicate_case_with_fresh_owner_creates_zero_remnants(self) -> None:
        # Given
        store, client = configured_store()
        initial = _initial_envelope()
        _ = store.create_case(
            initial, expected_catalog_generation=store.read_catalog().generation
        )
        fresh_digest = IdempotencyKeyDigest("e" * 64)
        fresh_origin = OriginId("origin-fresh")
        duplicate = initial.model_copy(
            update={
                "origin": initial.origin.model_copy(
                    update={
                        "idempotency_key_digest": fresh_digest,
                        "origin_id": fresh_origin,
                    }
                ),
                "events": (
                    initial.events[0].model_copy(update={"origin_id": fresh_origin}),
                ),
            }
        )
        fresh_owner_key = f"telegram_recovery/owners/{fresh_digest}.json"
        client.queue(fresh_owner_key, "owner-fresh")
        before = dict(client.objects)

        # When / Then
        with self.assertRaises(RecoveryStoreConflictError):
            _ = store.create_case(
                duplicate,
                expected_catalog_generation=store.read_catalog().generation,
            )
        self.assertEqual(client.objects, before)
        self.assertNotIn(fresh_owner_key, client.objects)

    def test_bucket_validation_rejects_full_unsafe_matrix(self) -> None:
        # Given
        client = FakeStorageClient()
        invalid_names = (
            "ab",
            "a" * 64,
            "Uppercase",
            "-abc",
            "abc-",
            "abc;secret",
            "192.168.1.1",
            "ab..cd",
            "ab.-cd",
            "ab-.cd",
            f"{'a' * 64}.bcd",
        )
        valid_names = (
            "abc",
            "ab_cd",
            "ab.cd-ef",
            ".".join(("a" * 63, "b" * 63, "c" * 63, "d" * 30)),
        )

        # When / Then
        for bucket_name in invalid_names:
            with self.subTest(bucket_name=bucket_name), self.assertRaises(ValueError):
                _ = GcsTelegramRecoveryStore(client, bucket_name)
        for bucket_name in valid_names:
            with self.subTest(bucket_name=bucket_name):
                _ = GcsTelegramRecoveryStore(client, bucket_name)

    def test_create_interruption_matrix_never_commits_case_authority(self) -> None:
        # Given
        initial = _initial_envelope()
        owner_key = "telegram_recovery/owners/" + "d" * 64 + ".json"
        interrupted_keys = (
            owner_key,
            "telegram_recovery/cases/case-1/events/00000001.json",
            "telegram_recovery/catalog.json",
            "telegram_recovery/cases/case-1.json",
        )

        # When / Then
        for interrupted_key in interrupted_keys:
            with self.subTest(interrupted_key=interrupted_key):
                store, client = configured_store()
                generation = store.read_catalog().generation
                client.failure = ServiceUnavailable("interrupted create")
                client.failure_at = ("upload", interrupted_key)
                with self.assertRaises(RecoveryStoreUnavailableError):
                    _ = store.create_case(
                        initial,
                        expected_catalog_generation=generation,
                    )
                with self.assertRaises(RecoveryStoreNotFoundError):
                    _ = store.read_case(initial.case_id)

    def test_update_interruption_matrix_never_changes_case_authority(self) -> None:
        # Given
        interrupted_keys = (
            "telegram_recovery/cases/case-1/events/00000002.json",
            "telegram_recovery/cases/case-1.json",
        )

        # When / Then
        for interrupted_key in interrupted_keys:
            with self.subTest(interrupted_key=interrupted_key):
                store, client = configured_store()
                created = store.create_case(
                    _initial_envelope(),
                    expected_catalog_generation=store.read_catalog().generation,
                )
                client.failure = ServiceUnavailable("interrupted update")
                client.failure_at = ("upload", interrupted_key)
                with self.assertRaises(RecoveryStoreUnavailableError):
                    _ = store.compare_and_swap_case(
                        recovery_envelope(legal_recovery_events()[:2]),
                        expected_generation=created.generation,
                    )
                self.assertEqual(store.read_case(created.envelope.case_id), created)
                with self.assertRaises(RecoveryStoreNotFoundError):
                    _ = store.read_event(
                        created.envelope.case_id, legal_recovery_events()[1].sequence
                    )


if __name__ == "__main__":
    _ = unittest.main()
