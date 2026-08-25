from __future__ import annotations

import unittest
from datetime import UTC, datetime

from google.api_core.exceptions import ServiceUnavailable

from market_briefing.telegram_recovery_identities import (
    AttemptId,
    CaseId,
    OriginId,
    PartId,
    PartIndex,
    PayloadDigest,
    TargetFingerprint,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_origin import PartReference
from market_briefing.telegram_recovery_response_evidence import (
    TransportResponseEvidence,
    TransportResponseEvidenceConflictError,
    TransportResponseEvidenceIdentity,
    TransportResponseEvidenceUnavailableError,
)
from market_briefing.telegram_recovery_response_evidence_gcs import (
    GcsTransportResponseEvidenceStore,
    evidence_object_key,
)
from market_briefing.telegram_recovery_store import StorageGeneration
from tests.telegram_recovery_gcs_test_support import FakeStorageClient


def _evidence(message_id: int = 202) -> TransportResponseEvidence:
    return TransportResponseEvidence(
        identity=TransportResponseEvidenceIdentity(
            case_id=CaseId("case-1"),
            attempt_id=AttemptId("attempt-2"),
            part=PartReference(part_id=PartId("part-2"), part_index=PartIndex(2)),
        ),
        telegram_message_id=TelegramMessageId(message_id),
        target_fingerprint=TargetFingerprint("a" * 64),
        payload_digest=PayloadDigest("b" * 64),
        options_digest="c" * 64,
        origin_id=OriginId("origin-1"),
        pinned_objects_digest="d" * 64,
        prepared_case_generation=StorageGeneration("case-9"),
        created_at=datetime(2026, 8, 24, 1, 2, tzinfo=UTC),
    )


class TelegramRecoveryResponseEvidenceGcsTests(unittest.TestCase):
    def test_create_point_read_and_exact_duplicate_are_idempotent(self) -> None:
        # Given
        client = FakeStorageClient()
        evidence = _evidence()
        key = evidence_object_key(evidence.identity)
        client.queue(key, "evidence-1")
        store = GcsTransportResponseEvidenceStore(client, "briefing-artifacts")

        # When
        created = store.create(evidence)
        duplicate = store.create(evidence)
        observed = store.read(evidence.identity)

        # Then
        self.assertEqual(created, duplicate)
        self.assertEqual(observed, created)
        self.assertEqual(client.list_calls, 0)
        self.assertEqual(client.calls[0], ("upload", key, 0))
        self.assertEqual(client.calls[1], ("upload", key, 0))
        self.assertTrue(all(call[1] == key for call in client.calls))

    def test_different_bytes_conflict_without_update(self) -> None:
        # Given
        client = FakeStorageClient()
        evidence = _evidence()
        key = evidence_object_key(evidence.identity)
        client.queue(key, "evidence-1")
        store = GcsTransportResponseEvidenceStore(client, "briefing-artifacts")
        _ = store.create(evidence)

        # When / Then
        with self.assertRaises(TransportResponseEvidenceConflictError):
            _ = store.create(_evidence(303))
        self.assertEqual(
            client.objects[key].payload, evidence.model_dump_json().encode()
        )

    def test_create_outage_is_post_call_ambiguity(self) -> None:
        # Given
        client = FakeStorageClient()
        evidence = _evidence()
        key = evidence_object_key(evidence.identity)
        client.failure = ServiceUnavailable("unavailable")
        client.failure_at = ("upload", key)
        store = GcsTransportResponseEvidenceStore(client, "briefing-artifacts")

        # When / Then
        with self.assertRaises(TransportResponseEvidenceUnavailableError):
            _ = store.create(evidence)
        self.assertEqual(client.list_calls, 0)


if __name__ == "__main__":
    _ = unittest.main()
