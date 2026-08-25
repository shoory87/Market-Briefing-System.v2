from __future__ import annotations

import hashlib
import unittest

from google.api_core.exceptions import ServiceUnavailable

from market_briefing.telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
    audit_repair_candidate_reference,
)
from market_briefing.telegram_recovery_audit_repair_gcs import (
    AUDIT_REPAIR_CLAIM_PREFIX,
    AUDIT_REPAIR_INTENT_PREFIX,
    AuditRepairRepositoryError,
    GcsAuditRepairIntentRepository,
)
from market_briefing.telegram_recovery_audit_repair_models import (
    AuditRepairConfirmRequest,
    AuditRepairControls,
    AuditRepairReceipt,
)
from market_briefing.telegram_recovery_audit_repair_receipt_gcs import (
    AUDIT_REPAIR_RECEIPT_MAX_BYTES,
    AUDIT_REPAIR_RECEIPT_PREFIX,
    GcsAuditRepairReceiptStore,
)
from market_briefing.telegram_recovery_audit_repair_service import (
    TelegramRecoveryAuditRepairService,
)
from tests.telegram_recovery_audit_repair_support import (
    ACTOR,
    CASE_ID,
    NOW,
    TOKEN,
    MemoryAuditRepairBackend,
    MemoryEventStore,
)
from tests.telegram_recovery_gcs_test_support import FakeStorageClient, FakeStoredObject

_BUCKET = "briefing-artifacts"


class AuditRepairGcsTests(unittest.TestCase):
    def test_intent_claim_and_receipt_use_create_only_exact_point_paths(self) -> None:
        # Given
        client = FakeStorageClient()
        intents = GcsAuditRepairIntentRepository(client, _BUCKET)
        receipts = GcsAuditRepairReceiptStore(client, _BUCKET)
        backend = MemoryAuditRepairBackend()
        candidates = TelegramRecoveryAuditRepairCandidateService(backend)
        candidate = candidates.read(CASE_ID).candidate
        assert candidate is not None
        client.queue(
            AUDIT_REPAIR_INTENT_PREFIX + "unused.json",
            "unused",
        )
        service = TelegramRecoveryAuditRepairService(
            candidates,
            intents,
            MemoryEventStore(backend),
            receipts,
            AuditRepairControls(lambda: NOW, lambda: TOKEN),
        )
        reference = audit_repair_candidate_reference(candidate.binding)
        token_digest = hashlib.sha256(TOKEN.encode()).hexdigest()
        intent_key = f"{AUDIT_REPAIR_INTENT_PREFIX}{token_digest}.json"
        claim_key = f"{AUDIT_REPAIR_CLAIM_PREFIX}{token_digest}.json"
        receipt_key = (
            f"{AUDIT_REPAIR_RECEIPT_PREFIX}{candidate.binding.receipt_id}.json"
        )
        client.queue(intent_key, "intent-1")
        client.queue(claim_key, "claim-1")
        client.queue(receipt_key, "receipt-1")

        # When
        preview = service.preview(CASE_ID, ACTOR, reference)
        assert preview is not None
        result = service.confirm(
            AuditRepairConfirmRequest(
                case_id=CASE_ID,
                actor_subject=ACTOR,
                candidate_reference=reference,
                token=preview.confirmation_token,
            )
        )

        # Then
        self.assertEqual(result.status.value, "REPAIRED")
        self.assertIn(("upload", intent_key, 0), client.calls)
        self.assertIn(("upload", claim_key, 0), client.calls)
        self.assertIn(("upload", receipt_key, 0), client.calls)
        self.assertEqual(client.list_calls, 0)

    def test_oversized_otherwise_valid_receipt_fails_closed(self) -> None:
        # Given
        client = FakeStorageClient()
        receipts = GcsAuditRepairReceiptStore(client, _BUCKET)
        receipt = _receipt()
        key = f"{AUDIT_REPAIR_RECEIPT_PREFIX}{receipt.receipt_id}.json"
        canonical = receipt.model_dump_json().encode()
        self.assertLess(len(canonical), AUDIT_REPAIR_RECEIPT_MAX_BYTES // 2)
        oversized = canonical[:-1] + (b" " * 1_100_000) + canonical[-1:]
        client.objects[key] = FakeStoredObject(oversized, "receipt-large")

        # When / Then
        with self.assertRaises(AuditRepairRepositoryError):
            _ = receipts.read(receipt.receipt_id)

    def test_discarded_duplicate_receipt_keys_at_every_depth_fail_closed(self) -> None:
        # Given
        prefixes = (
            b'"receipt_id":"' + (b"b" * 64) + b'",',
            b'"receipt_id":{"same":1,"same":2},',
            b'"receipt_id":{"nested":{"deep":1,"deep":2}},',
        )

        # When / Then
        for prefix in prefixes:
            with self.subTest(prefix=prefix):
                client = FakeStorageClient()
                receipts = GcsAuditRepairReceiptStore(client, _BUCKET)
                receipt = _receipt()
                key = f"{AUDIT_REPAIR_RECEIPT_PREFIX}{receipt.receipt_id}.json"
                canonical = receipt.model_dump_json().encode()
                client.objects[key] = FakeStoredObject(
                    canonical[:1] + prefix + canonical[1:],
                    "receipt-duplicate",
                )
                with self.assertRaises(AuditRepairRepositoryError):
                    _ = receipts.read(receipt.receipt_id)

    def test_receipt_corruption_and_outage_fail_closed(self) -> None:
        # Given
        client = FakeStorageClient()
        receipts = GcsAuditRepairReceiptStore(client, _BUCKET)
        receipt_id = "a" * 64
        key = f"{AUDIT_REPAIR_RECEIPT_PREFIX}{receipt_id}.json"
        client.objects[key] = FakeStoredObject(b"{}", "receipt-7")

        # When / Then
        with self.assertRaises(AuditRepairRepositoryError):
            _ = receipts.read(receipt_id)
        client.failure = ServiceUnavailable("raw secret")
        client.failure_at = ("reload", key)
        with self.assertRaises(AuditRepairRepositoryError):
            _ = receipts.read(receipt_id)


def _receipt() -> AuditRepairReceipt:
    backend = MemoryAuditRepairBackend()
    candidate = (
        TelegramRecoveryAuditRepairCandidateService(backend).read(CASE_ID).candidate
    )
    assert candidate is not None
    binding = candidate.binding
    return AuditRepairReceipt(
        receipt_id=binding.receipt_id,
        case_id=binding.case_id,
        source_audit_event_id=binding.source_audit_event_id,
        source_sha256=binding.source_sha256,
        source_generation=binding.source_generation,
        failure_id=binding.failure_id,
        failure_sha256=binding.failure_sha256,
        failure_generation=binding.failure_generation,
        repair_audit_event_id=binding.repair_audit_event_id,
        actor_ref_digest=hashlib.sha256(ACTOR.encode()).hexdigest(),
        repaired_at=NOW,
    )
