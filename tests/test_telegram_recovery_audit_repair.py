from __future__ import annotations

import inspect
import unittest
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import final

from typing_extensions import override

from market_briefing.telegram_recovery_audit_projection import (
    AuditIntegrity,
    project_recovery_case,
)
from market_briefing.telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
    audit_repair_candidate_reference,
)
from market_briefing.telegram_recovery_audit_repair_models import (
    AuditFailurePoint,
    AuditRepairCandidate,
    AuditRepairCandidateStatus,
    AuditRepairConfirmRequest,
    AuditRepairControls,
    AuditRepairResultStatus,
)
from market_briefing.telegram_recovery_audit_repair_service import (
    TelegramRecoveryAuditRepairService,
)
from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationToken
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
class TelegramRecoveryAuditRepairTests(unittest.TestCase):
    backend: MemoryAuditRepairBackend
    candidates: TelegramRecoveryAuditRepairCandidateService
    tokens: Iterator[str]
    service: TelegramRecoveryAuditRepairService

    def __init__(self, method_name: str = "runTest") -> None:
        super().__init__(method_name)
        self._reset_rig()

    @override
    def setUp(self) -> None:
        self._reset_rig()

    def _reset_rig(self) -> None:
        self.backend = MemoryAuditRepairBackend()
        self.candidates = TelegramRecoveryAuditRepairCandidateService(self.backend)
        self.tokens = iter((TOKEN, TOKEN + "-fresh", TOKEN + "-third"))
        self.service = TelegramRecoveryAuditRepairService(
            self.candidates,
            MemoryIntentStore(self.backend),
            MemoryEventStore(self.backend),
            MemoryReceiptStore(self.backend),
            AuditRepairControls(lambda: NOW, lambda: next(self.tokens)),
        )

    def test_exact_failure_remnant_derives_deterministic_redacted_candidate(
        self,
    ) -> None:
        # Given / When
        first = self.candidates.read(CASE_ID)
        second = self.candidates.read(CASE_ID)

        # Then
        self.assertEqual(first.status, AuditRepairCandidateStatus.CANDIDATE)
        self.assertEqual(first, second)
        candidate = first.candidate
        self.assertIsNotNone(candidate)
        assert candidate is not None
        serialized = candidate.binding.model_dump_json()
        self.assertNotIn("token", serialized)
        self.assertNotIn("payload", serialized)
        self.assertEqual(len(audit_repair_candidate_reference(candidate.binding)), 64)

    def test_confirm_appends_one_repair_then_receipt_and_projection_verifies(
        self,
    ) -> None:
        # Given
        candidate = self._candidate()
        preview = self.service.preview(
            CASE_ID, ACTOR, audit_repair_candidate_reference(candidate.binding)
        )
        self.assertIsNotNone(preview)
        assert preview is not None
        before = len(self.backend.audits)

        # When
        result = self.service.confirm(
            AuditRepairConfirmRequest(
                case_id=CASE_ID,
                actor_subject=ACTOR,
                candidate_reference=audit_repair_candidate_reference(candidate.binding),
                token=preview.confirmation_token,
            )
        )

        # Then
        self.assertEqual(result.status, AuditRepairResultStatus.REPAIRED)
        self.assertEqual(len(self.backend.audits), before + 1)
        self.assertEqual(len(self.backend.receipts), 1)
        projection = project_recovery_case(
            self.backend.stored.envelope,
            tuple(point.document for point in self.backend.audits),
            tuple(point.document for point in self.backend.failures),
        )
        self.assertEqual(projection.integrity, AuditIntegrity.VERIFIED)
        self.assertFalse(result.telegram_call_performed)

    def test_receipt_failure_resumes_after_fresh_approval_without_second_event(
        self,
    ) -> None:
        # Given
        candidate = self._candidate()
        reference = audit_repair_candidate_reference(candidate.binding)
        preview = self.service.preview(CASE_ID, ACTOR, reference)
        assert preview is not None
        self.backend.receipt_failures = 1

        # When
        pending = self.service.confirm(
            self._confirm(preview.confirmation_token, reference)
        )
        after_event = len(self.backend.audits)
        resumed = self._candidate()
        resumed_reference = audit_repair_candidate_reference(resumed.binding)
        fresh = self.service.preview(CASE_ID, ACTOR, resumed_reference)
        assert fresh is not None
        completed = self.service.confirm(
            self._confirm(fresh.confirmation_token, resumed_reference)
        )

        # Then
        self.assertEqual(pending.status, AuditRepairResultStatus.RECEIPT_PENDING)
        self.assertEqual(completed.status, AuditRepairResultStatus.ALREADY_REPAIRED)
        self.assertEqual(len(self.backend.audits), after_event)
        self.assertEqual(len(self.backend.receipts), 1)

    def test_same_token_concurrent_confirm_claims_exactly_one_mutation(self) -> None:
        # Given
        candidate = self._candidate()
        reference = audit_repair_candidate_reference(candidate.binding)
        preview = self.service.preview(CASE_ID, ACTOR, reference)
        assert preview is not None
        request = self._confirm(preview.confirmation_token, reference)

        # When
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = tuple(pool.map(self.service.confirm, (request, request)))

        # Then
        statuses = tuple(item.status for item in results)
        self.assertEqual(statuses.count(AuditRepairResultStatus.REPAIRED), 1)
        self.assertTrue(
            all(
                status
                in (
                    AuditRepairResultStatus.REPAIRED,
                    AuditRepairResultStatus.REJECTED,
                    AuditRepairResultStatus.STALE,
                )
                for status in statuses
            )
        )
        self.assertEqual(len(self.backend.receipts), 1)
        self.assertEqual(
            sum(
                point.document.audit_kind.value == "REPAIR"
                for point in self.backend.audits
            ),
            1,
        )

    def test_ambiguous_or_foreign_failure_fails_closed(self) -> None:
        # Given
        original = self.backend.failures[0]
        foreign = AuditFailurePoint(
            replace(original.document, case_id=type(CASE_ID)("foreign-case")),
            original.generation,
            original.payload,
        )

        # When
        self.backend.failures.append(original)
        ambiguous = self.candidates.read(CASE_ID)
        self.backend.failures[:] = [foreign]
        mismatched = self.candidates.read(CASE_ID)

        # Then
        self.assertEqual(ambiguous.status, AuditRepairCandidateStatus.STALE_CONFLICT)
        self.assertEqual(mismatched.status, AuditRepairCandidateStatus.STALE_CONFLICT)

    def test_service_constructor_has_no_transport_dependency(self) -> None:
        # Given / When
        parameters = inspect.signature(
            TelegramRecoveryAuditRepairService.__init__
        ).parameters

        # Then
        self.assertNotIn("transport", parameters)
        self.assertNotIn("telegram", parameters)

    def _candidate(self) -> AuditRepairCandidate:
        candidate = self.candidates.read(CASE_ID).candidate
        self.assertIsNotNone(candidate)
        assert candidate is not None
        return candidate

    def _confirm(
        self,
        token: RecoveryConfirmationToken,
        reference: str,
    ) -> AuditRepairConfirmRequest:
        return AuditRepairConfirmRequest(
            case_id=CASE_ID,
            actor_subject=ACTOR,
            candidate_reference=reference,
            token=token,
        )
