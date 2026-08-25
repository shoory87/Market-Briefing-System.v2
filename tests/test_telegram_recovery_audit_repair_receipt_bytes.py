from __future__ import annotations

import hashlib
import unittest
from collections.abc import Callable
from dataclasses import dataclass
from typing import final

from market_briefing.telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
    audit_repair_candidate_reference,
)
from market_briefing.telegram_recovery_audit_repair_models import (
    AuditRepairBinding,
    AuditRepairConfirmRequest,
    AuditRepairControls,
    AuditRepairReceipt,
    AuditRepairResultStatus,
)
from market_briefing.telegram_recovery_audit_repair_receipt import (
    serialize_audit_repair_receipt,
)
from market_briefing.telegram_recovery_audit_repair_receipt_gcs import (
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
    MemoryIntentStore,
    MemoryReceiptStore,
)
from tests.telegram_recovery_gcs_test_support import FakeStorageClient, FakeStoredObject

_BUCKET = "briefing-artifacts"


@dataclass(frozen=True, slots=True)
class _ReceiptEncoding:
    name: str
    encode: Callable[[AuditRepairReceipt], bytes]


@final
class AuditRepairCanonicalReceiptTests(unittest.TestCase):
    def test_noncanonical_valid_receipt_never_grants_idempotence(self) -> None:
        for encoding in _noncanonical_encodings():
            with self.subTest(encoding=encoding.name):
                self._assert_existing_receipt(encoding, canonical=False)

    def test_exact_canonical_receipt_is_idempotent(self) -> None:
        self._assert_existing_receipt(
            _ReceiptEncoding("canonical", _canonical),
            canonical=True,
        )

    def test_memory_receipt_store_enforces_the_same_raw_byte_contract(self) -> None:
        # Given
        backend = MemoryAuditRepairBackend()
        candidates = TelegramRecoveryAuditRepairCandidateService(backend)
        initial = candidates.read(CASE_ID).candidate
        assert initial is not None
        backend.create_event(initial.repair)
        repaired = candidates.read(CASE_ID).candidate
        assert repaired is not None
        service = TelegramRecoveryAuditRepairService(
            candidates,
            MemoryIntentStore(backend),
            MemoryEventStore(backend),
            MemoryReceiptStore(backend),
            AuditRepairControls(lambda: NOW, lambda: TOKEN),
        )
        reference = audit_repair_candidate_reference(repaired.binding)
        preview = service.preview(CASE_ID, ACTOR, reference)
        assert preview is not None
        receipt = _expected_receipt(repaired.binding)
        noncanonical = b" " + _canonical(receipt)
        backend.preload_receipt(receipt, noncanonical)
        before_events = len(backend.audits)

        # When
        result = service.confirm(
            AuditRepairConfirmRequest(
                case_id=CASE_ID,
                actor_subject=ACTOR,
                candidate_reference=reference,
                token=preview.confirmation_token,
            )
        )

        # Then
        self.assertEqual(result.status, AuditRepairResultStatus.UNAVAILABLE)
        self.assertEqual(len(backend.audits), before_events)
        self.assertEqual(len(backend.receipts), 1)
        self.assertEqual(backend.receipts[receipt.receipt_id].payload, noncanonical)
        self.assertFalse(result.telegram_call_performed)

    def _assert_existing_receipt(
        self,
        encoding: _ReceiptEncoding,
        *,
        canonical: bool,
    ) -> None:
        # Given
        backend = MemoryAuditRepairBackend()
        candidates = TelegramRecoveryAuditRepairCandidateService(backend)
        initial = candidates.read(CASE_ID).candidate
        assert initial is not None
        backend.create_event(initial.repair)
        repaired = candidates.read(CASE_ID).candidate
        assert repaired is not None
        client = FakeStorageClient()
        receipts = GcsAuditRepairReceiptStore(client, _BUCKET)
        service = TelegramRecoveryAuditRepairService(
            candidates,
            MemoryIntentStore(backend),
            MemoryEventStore(backend),
            receipts,
            AuditRepairControls(lambda: NOW, lambda: TOKEN),
        )
        reference = audit_repair_candidate_reference(repaired.binding)
        preview = service.preview(CASE_ID, ACTOR, reference)
        assert preview is not None
        receipt = _expected_receipt(repaired.binding)
        key = f"{AUDIT_REPAIR_RECEIPT_PREFIX}{receipt.receipt_id}.json"
        payload = encoding.encode(receipt)
        client.objects[key] = FakeStoredObject(payload, "existing-receipt")
        before_events = len(backend.audits)
        before_objects = dict(client.objects)

        # When
        result = service.confirm(
            AuditRepairConfirmRequest(
                case_id=CASE_ID,
                actor_subject=ACTOR,
                candidate_reference=reference,
                token=preview.confirmation_token,
            )
        )

        # Then
        expected = (
            AuditRepairResultStatus.ALREADY_REPAIRED
            if canonical
            else AuditRepairResultStatus.UNAVAILABLE
        )
        self.assertEqual(result.status, expected)
        self.assertEqual(len(backend.audits), before_events)
        self.assertEqual(client.objects, before_objects)
        self.assertEqual(
            sum(
                point.document.audit_kind.value == "REPAIR" for point in backend.audits
            ),
            1,
        )
        self.assertFalse(result.telegram_call_performed)


def _expected_receipt(binding: AuditRepairBinding) -> AuditRepairReceipt:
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


def _canonical(receipt: AuditRepairReceipt) -> bytes:
    return serialize_audit_repair_receipt(receipt)


def _noncanonical_encodings() -> tuple[_ReceiptEncoding, ...]:
    return (
        _ReceiptEncoding(
            "leading_trailing_whitespace",
            lambda receipt: b" \n" + _canonical(receipt) + b"\t",
        ),
        _ReceiptEncoding("different_key_order", _reorder_first_key),
        _ReceiptEncoding(
            "alternate_separators",
            lambda receipt: receipt.model_dump_json(indent=2).encode(),
        ),
        _ReceiptEncoding(
            "alternate_escaping",
            lambda receipt: _canonical(receipt).replace(
                b"telegram_recovery_audit_repair_receipt.v1",
                b"telegram_recovery_audit_repair_receipt\\u002ev1",
                1,
            ),
        ),
        _ReceiptEncoding("equivalent_timestamp", _alternate_timestamp),
    )


def _alternate_timestamp(receipt: AuditRepairReceipt) -> bytes:
    payload = _canonical(receipt)
    alternate = payload.replace(b'Z","status"', b'+00:00","status"', 1)
    if alternate == payload:
        raise AssertionError("canonical receipt timestamp fixture has no UTC Z suffix")
    return alternate


def _reorder_first_key(receipt: AuditRepairReceipt) -> bytes:
    payload = _canonical(receipt)
    first_end = payload.index(b",", 1)
    first = payload[1:first_end]
    remaining = payload[first_end + 1 : -1]
    return b"{" + remaining + b"," + first + b"}"
