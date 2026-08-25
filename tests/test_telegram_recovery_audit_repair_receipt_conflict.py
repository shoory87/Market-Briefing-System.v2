from __future__ import annotations

import unittest
from collections.abc import Callable
from typing import final

from market_briefing.telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
    audit_repair_candidate_reference,
)
from market_briefing.telegram_recovery_audit_repair_models import (
    AuditRepairConfirmRequest,
    AuditRepairControls,
    AuditRepairReceipt,
    AuditRepairReceiptPoint,
    AuditRepairResultStatus,
)
from market_briefing.telegram_recovery_audit_repair_receipt import (
    serialize_audit_repair_receipt,
)
from market_briefing.telegram_recovery_audit_repair_service import (
    TelegramRecoveryAuditRepairService,
)
from market_briefing.telegram_recovery_store import StorageGeneration
from tests.telegram_recovery_audit_repair_support import (
    ACTOR,
    CASE_ID,
    NOW,
    TOKEN,
    MemoryAuditRepairBackend,
    MemoryEventStore,
    MemoryIntentStore,
)


@final
class _CreateConflictReceiptStore:
    """Inject one competing create while preserving its exact durable bytes."""

    def __init__(self, encode: Callable[[AuditRepairReceipt], bytes]) -> None:
        self._encode = encode
        self._point: AuditRepairReceiptPoint | None = None
        self.create_calls = 0

    def create(self, receipt: AuditRepairReceipt) -> None:
        self.create_calls += 1
        self._point = AuditRepairReceiptPoint(
            receipt,
            StorageGeneration("competing-receipt"),
            self._encode(receipt),
        )
        raise OSError("receipt create conflict")

    def read(self, receipt_id: str) -> AuditRepairReceiptPoint | None:
        point = self._point
        if point is not None and point.receipt.receipt_id != receipt_id:
            raise OSError("receipt identity conflict")
        return point


@final
class AuditRepairReceiptCreateConflictTests(unittest.TestCase):
    def test_create_conflict_resolves_only_exact_canonical_bytes(self) -> None:
        encodings: tuple[
            tuple[
                Callable[[AuditRepairReceipt], bytes],
                AuditRepairResultStatus,
            ],
            ...,
        ] = (
            (serialize_audit_repair_receipt, AuditRepairResultStatus.ALREADY_REPAIRED),
            (
                _pretty_receipt,
                AuditRepairResultStatus.UNAVAILABLE,
            ),
        )
        for encode, expected in encodings:
            with self.subTest(expected=expected):
                # Given
                backend = MemoryAuditRepairBackend()
                candidates = TelegramRecoveryAuditRepairCandidateService(backend)
                initial = candidates.read(CASE_ID).candidate
                assert initial is not None
                backend.create_event(initial.repair)
                repaired = candidates.read(CASE_ID).candidate
                assert repaired is not None
                receipts = _CreateConflictReceiptStore(encode)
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
                self.assertEqual(result.status, expected)
                self.assertEqual(receipts.create_calls, 1)
                self.assertEqual(len(backend.audits), before_events)
                self.assertFalse(result.telegram_call_performed)


def _pretty_receipt(receipt: AuditRepairReceipt) -> bytes:
    return receipt.model_dump_json(indent=2).encode()
