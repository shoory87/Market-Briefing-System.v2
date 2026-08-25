from __future__ import annotations

import unittest
from datetime import timedelta

from google.api_core.exceptions import ServiceUnavailable

from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationStore
from market_briefing.telegram_recovery_evidence_gcs import (
    GcsRecoveryEvidencePointReader,
    GcsRecoveryPinDocumentWriter,
    RecoveryEvidenceError,
    build_pin_document,
    pin_document_object_key,
)
from market_briefing.telegram_recovery_identities import (
    CaseId,
    OriginId,
    TargetFingerprint,
)
from market_briefing.telegram_recovery_identity_inputs import PinnedObject
from market_briefing.telegram_recovery_origin_builder import build_origin_envelope
from market_briefing.telegram_recovery_origin_evidence import (
    capture_post_persistence_origin,
)
from market_briefing.telegram_recovery_preview import (
    RecoveryPreviewRequest,
    TelegramRecoveryPreviewService,
)
from market_briefing.telegram_recovery_store import (
    InMemoryTelegramRecoveryStore,
    StorageGeneration,
)
from tests.telegram_recovery_gcs_test_support import FakeStorageClient, FakeStoredObject
from tests.telegram_recovery_origin_support import CAPTURED_AT, origin_input
from tests.telegram_recovery_preview_support import MemoryIntentRepository


class TelegramRecoveryEvidenceReaderTests(unittest.TestCase):
    def test_task6_writer_and_independent_task8_reader_share_exact_document(
        self,
    ) -> None:
        # Given
        client, store, case_id, _, target = persisted_case_fixture()
        reader = GcsRecoveryEvidencePointReader(client, "briefing-artifacts")
        intents = MemoryIntentRepository()

        # When
        preview = TelegramRecoveryPreviewService(
            store,
            reader,
            RecoveryConfirmationStore(intents, token_factory=lambda: "shared-token"),
        ).preview(
            RecoveryPreviewRequest(
                case_id,
                "actor-shared",
                target,
                CAPTURED_AT + timedelta(minutes=2),
            )
        )

        # Then
        self.assertIsNotNone(preview)
        self.assertEqual(intents.create_calls, 1)
        self.assertEqual(client.list_calls, 0)
        key = pin_document_object_key(case_id)
        self.assertIn(("upload", key, 0), client.calls)
        self.assertEqual(client.requested_keys.count(key), 3)

    def test_isolated_bucket_and_remnant_without_case_grant_no_authority(self) -> None:
        # Given
        source, empty_store, case_id, origin_id, target = persisted_case_fixture(
            create_case=False
        )
        isolated = FakeStorageClient()
        reader = GcsRecoveryEvidencePointReader(isolated, "briefing-artifacts")
        intents = MemoryIntentRepository()

        # When
        with self.assertRaises(RecoveryEvidenceError) as caught:
            _ = reader.read_pins(case_id, origin_id)
        remnant_preview = TelegramRecoveryPreviewService(
            empty_store,
            GcsRecoveryEvidencePointReader(source, "briefing-artifacts"),
            RecoveryConfirmationStore(intents, token_factory=lambda: "remnant-token"),
        ).preview(
            RecoveryPreviewRequest(
                case_id,
                "actor",
                target,
                CAPTURED_AT + timedelta(minutes=2),
            )
        )

        # Then
        self.assertEqual(str(caught.exception), "pin_document_not_found")
        self.assertNotIn("SECRET", repr(caught.exception))
        self.assertIsNone(remnant_preview)
        self.assertEqual(intents.create_calls, 0)
        self.assertIn(pin_document_object_key(case_id), source.objects)
        self.assertEqual(isolated.list_calls, 0)

    def test_pin_collision_preserves_document_and_creates_no_case(self) -> None:
        # Given
        client, store, case_id, _, _ = persisted_case_fixture(create_case=False)
        key = pin_document_object_key(case_id)
        before = client.objects[key]

        # When
        captured = capture_post_persistence_origin(
            origin_input(),
            store,
            GcsRecoveryPinDocumentWriter(client, "briefing-artifacts"),
        )

        # Then
        self.assertIsNone(captured)
        self.assertEqual(client.objects[key], before)
        self.assertEqual(store.read_catalog().catalog.cases, ())
        self.assertEqual(client.list_calls, 0)

    def test_provider_outage_is_typed_and_redacted(self) -> None:
        # Given
        client = FakeStorageClient()
        client.failure = ServiceUnavailable("raw provider token=SECRET")
        reader = GcsRecoveryEvidencePointReader(client, "briefing-artifacts")

        # When
        with self.assertRaises(RecoveryEvidenceError) as caught:
            _ = reader.read_pins(CaseId("case-1"), OriginId("origin-1"))

        # Then
        self.assertEqual(str(caught.exception), "pin_document_unavailable")
        self.assertNotIn("SECRET", repr(caught.exception))
        self.assertIsNone(caught.exception.__cause__)
        self.assertEqual(client.list_calls, 0)

    def test_corrupt_pin_document_and_mutated_pin_issue_no_token(self) -> None:
        # Given
        scenarios: list[
            tuple[
                FakeStorageClient,
                InMemoryTelegramRecoveryStore,
                CaseId,
                TargetFingerprint,
            ]
        ] = []
        for mode in ("corrupt", "mutated"):
            client, store, case_id, _, target = persisted_case_fixture()
            key = pin_document_object_key(case_id)
            if mode == "corrupt":
                stored = client.objects[key]
                client.objects[key] = FakeStoredObject(
                    b'{"schema_version":"bad"}', stored.generation
                )
            else:
                final_name = next(
                    name
                    for name in client.objects
                    if name.endswith("final_briefing.json")
                )
                current = client.objects[final_name]
                client.objects[final_name] = FakeStoredObject(
                    current.payload + b"mutation",
                    current.generation,
                )
            scenarios.append((client, store, case_id, target))

        # When
        token_counts: list[int] = []
        for client, store, case_id, target in scenarios:
            intents = MemoryIntentRepository()
            result = TelegramRecoveryPreviewService(
                store,
                GcsRecoveryEvidencePointReader(client, "briefing-artifacts"),
                RecoveryConfirmationStore(
                    intents, token_factory=lambda: "closed-token"
                ),
            ).preview(
                RecoveryPreviewRequest(
                    case_id,
                    "actor",
                    target,
                    CAPTURED_AT + timedelta(minutes=2),
                )
            )
            self.assertIsNone(result)
            token_counts.append(intents.create_calls)

        # Then
        self.assertEqual(token_counts, [0, 0])
        self.assertTrue(all(client.list_calls == 0 for client, _, _, _ in scenarios))


def persisted_case_fixture(
    *,
    create_case: bool = True,
) -> tuple[
    FakeStorageClient,
    InMemoryTelegramRecoveryStore,
    CaseId,
    OriginId,
    TargetFingerprint,
]:
    value = origin_input()
    envelope = build_origin_envelope(value)
    if envelope is None:
        raise AssertionError("fixture origin must be recoverable")
    client = FakeStorageClient()
    pins = tuple(
        PinnedObject(
            object_name=item.object_name,
            generation=item.generation,
            byte_sha256=item.byte_sha256,
        )
        for item in value.durable.pinned_objects
    ) + (
        PinnedObject(
            object_name=value.idempotency.object_name,
            generation=value.idempotency.generation,
            byte_sha256=value.idempotency.byte_sha256,
        ),
    )
    document = build_pin_document(envelope.case_id, envelope.origin.origin_id, pins)
    key = pin_document_object_key(envelope.case_id)
    client.queue(key, "pin-generation-1")
    writer = GcsRecoveryPinDocumentWriter(client, "briefing-artifacts")
    for item in value.durable.pinned_objects:
        client.objects[item.object_name] = FakeStoredObject(
            item.payload, item.generation
        )
    client.objects[value.idempotency.object_name] = FakeStoredObject(
        value.idempotency.payload,
        value.idempotency.generation,
    )
    store = InMemoryTelegramRecoveryStore(
        case_generations=(StorageGeneration("case-generation-1"),),
        catalog_generations=(
            StorageGeneration("catalog-generation-1"),
            StorageGeneration("catalog-generation-2"),
        ),
    )
    if create_case:
        captured = capture_post_persistence_origin(value, store, writer)
        if captured is None:
            raise AssertionError("Task 6 capture did not persist evidence and case")
    else:
        writer.create(document)
    return (
        client,
        store,
        envelope.case_id,
        envelope.origin.origin_id,
        envelope.origin.target_fingerprint,
    )


if __name__ == "__main__":
    _ = unittest.main()
