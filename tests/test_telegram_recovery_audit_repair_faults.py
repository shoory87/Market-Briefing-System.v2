from __future__ import annotations

import unittest
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from typing import final

from market_briefing.telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
    audit_repair_candidate_reference,
)
from market_briefing.telegram_recovery_audit_repair_models import (
    AuditRepairCandidateStatus,
    AuditRepairConfirmRequest,
    AuditRepairControls,
    AuditRepairResultStatus,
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


@final
class AuditRepairFaultTests(unittest.TestCase):
    def test_generation_drift_after_preview_rejects_without_mutation(self) -> None:
        # Given
        backend, candidates, service = _rig()
        candidate = candidates.read(CASE_ID).candidate
        assert candidate is not None
        reference = audit_repair_candidate_reference(candidate.binding)
        preview = service.preview(CASE_ID, ACTOR, reference)
        assert preview is not None
        backend.audits[-1] = replace(
            backend.audits[-1], generation=type(backend.audits[-1].generation)("drift")
        )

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
        self.assertEqual(result.status, AuditRepairResultStatus.STALE)
        self.assertEqual(len(backend.receipts), 0)
        self.assertEqual(_repair_count(backend), 0)

    def test_expired_or_other_actor_intent_grants_no_authority(self) -> None:
        # Given
        backend, candidates, service = _rig(clock=lambda: NOW)
        candidate = candidates.read(CASE_ID).candidate
        assert candidate is not None
        reference = audit_repair_candidate_reference(candidate.binding)
        preview = service.preview(CASE_ID, ACTOR, reference)
        assert preview is not None
        request = AuditRepairConfirmRequest(
            case_id=CASE_ID,
            actor_subject="other-actor",
            candidate_reference=reference,
            token=preview.confirmation_token,
        )

        # When
        actor_result = service.confirm(request)
        expired_service = _service(
            backend,
            candidates,
            lambda: NOW + timedelta(seconds=121),
        )
        expired_result = expired_service.confirm(
            request.model_copy(update={"actor_subject": ACTOR})
        )

        # Then
        self.assertEqual(actor_result.status, AuditRepairResultStatus.REJECTED)
        self.assertEqual(expired_result.status, AuditRepairResultStatus.STALE)
        self.assertEqual(_repair_count(backend), 0)

    def test_event_failure_writes_neither_receipt_nor_repair(self) -> None:
        # Given
        backend, candidates, service = _rig()
        candidate = candidates.read(CASE_ID).candidate
        assert candidate is not None
        reference = audit_repair_candidate_reference(candidate.binding)
        preview = service.preview(CASE_ID, ACTOR, reference)
        assert preview is not None
        backend.event_failures = 1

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
        self.assertEqual(_repair_count(backend), 0)
        self.assertEqual(len(backend.receipts), 0)

    def test_missing_and_tampered_evidence_fail_closed(self) -> None:
        # Given
        backend, candidates, _ = _rig()

        # When
        backend.failures.clear()
        missing = candidates.read(CASE_ID)
        backend = MemoryAuditRepairBackend()
        backend.audits[-1] = replace(
            backend.audits[-1],
            document=replace(backend.audits[-1].document, reason_code="tampered"),
        )
        tampered = TelegramRecoveryAuditRepairCandidateService(backend).read(CASE_ID)

        # Then
        self.assertEqual(missing.status, AuditRepairCandidateStatus.ABSENT)
        self.assertEqual(tampered.status, AuditRepairCandidateStatus.STALE_CONFLICT)


def _rig(
    clock: Callable[[], datetime] | None = None,
) -> tuple[
    MemoryAuditRepairBackend,
    TelegramRecoveryAuditRepairCandidateService,
    TelegramRecoveryAuditRepairService,
]:
    backend = MemoryAuditRepairBackend()
    candidates = TelegramRecoveryAuditRepairCandidateService(backend)
    active_clock = (lambda: NOW) if clock is None else clock
    return backend, candidates, _service(backend, candidates, active_clock)


def _service(
    backend: MemoryAuditRepairBackend,
    candidates: TelegramRecoveryAuditRepairCandidateService,
    clock: Callable[[], datetime],
) -> TelegramRecoveryAuditRepairService:
    return TelegramRecoveryAuditRepairService(
        candidates,
        MemoryIntentStore(backend),
        MemoryEventStore(backend),
        MemoryReceiptStore(backend),
        AuditRepairControls(clock, lambda: TOKEN),
    )


def _repair_count(backend: MemoryAuditRepairBackend) -> int:
    return sum(point.document.audit_kind.value == "REPAIR" for point in backend.audits)
