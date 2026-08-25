from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from enum import StrEnum, unique
from typing import Final, TypedDict, final

from market_briefing.telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
    audit_repair_candidate_reference,
)
from market_briefing.telegram_recovery_audit_repair_models import (
    AuditRepairBinding,
    AuditRepairCandidateResult,
    AuditRepairCandidateStatus,
    AuditRepairConfirmRequest,
    AuditRepairControls,
    AuditRepairPreview,
    AuditRepairResult,
)
from market_briefing.telegram_recovery_audit_repair_service import (
    TelegramRecoveryAuditRepairService,
)
from market_briefing.telegram_recovery_identities import CaseId
from tests.telegram_recovery_audit_repair_support import (
    NOW,
    TOKEN,
    MemoryAuditRepairBackend,
    MemoryEventStore,
    MemoryIntentStore,
    MemoryReceiptStore,
)


@unique
class AuditRepairFixtureMode(StrEnum):
    CANDIDATE = "CANDIDATE"
    ABSENT = "ABSENT"
    STALE_CONFLICT = "STALE_CONFLICT"
    INTEGRITY_UNREPAIRABLE = "INTEGRITY_UNREPAIRABLE"
    UNAVAILABLE = "UNAVAILABLE"
    RECEIPT_PENDING = "RECEIPT_PENDING"
    REPAIRED = "REPAIRED"
    ALREADY_REPAIRED = "ALREADY_REPAIRED"


_MODE_CONFIG: Final = {
    AuditRepairFixtureMode.CANDIDATE: (AuditRepairCandidateStatus.CANDIDATE, 0, False),
    AuditRepairFixtureMode.REPAIRED: (AuditRepairCandidateStatus.CANDIDATE, 0, False),
    AuditRepairFixtureMode.RECEIPT_PENDING: (
        AuditRepairCandidateStatus.CANDIDATE,
        1,
        False,
    ),
    AuditRepairFixtureMode.ALREADY_REPAIRED: (
        AuditRepairCandidateStatus.CANDIDATE,
        0,
        True,
    ),
    AuditRepairFixtureMode.ABSENT: (AuditRepairCandidateStatus.ABSENT, 0, False),
    AuditRepairFixtureMode.STALE_CONFLICT: (
        AuditRepairCandidateStatus.STALE_CONFLICT,
        0,
        False,
    ),
    AuditRepairFixtureMode.INTEGRITY_UNREPAIRABLE: (
        AuditRepairCandidateStatus.INTEGRITY_UNREPAIRABLE,
        0,
        False,
    ),
    AuditRepairFixtureMode.UNAVAILABLE: (
        AuditRepairCandidateStatus.UNAVAILABLE,
        0,
        False,
    ),
}


class AuditRepairFixtureLedger(TypedDict):
    audit_candidate_get: int
    audit_preview: int
    audit_confirm: int
    audit_event_count: int
    audit_repair_count: int
    audit_receipt_count: int
    audit_telegram: int


@final
class AuditRepairDashboardFixture:
    """Mutable deterministic UI fixture backed by the verified Task17B service."""

    def __init__(self, on_receipt: Callable[[], None]) -> None:
        self._on_receipt = on_receipt
        self._token_sequence = 0
        self._mode = AuditRepairCandidateStatus.CANDIDATE
        self.candidate_gets = 0
        self.previews = 0
        self.confirms = 0
        self._reset_backend()

    def reset(self) -> None:
        self._token_sequence = 0
        self._mode = AuditRepairCandidateStatus.CANDIDATE
        self.candidate_gets = 0
        self.previews = 0
        self.confirms = 0
        self._reset_backend()

    def set_mode(self, mode: AuditRepairFixtureMode) -> None:
        candidate_status, receipt_failures, prepare_event = _MODE_CONFIG[mode]
        self._mode = candidate_status
        self._backend.receipt_failures = receipt_failures
        if prepare_event:
            self._prepare_event_without_receipt()

    def read(self, case_id: CaseId) -> AuditRepairCandidateResult:
        self.candidate_gets += 1
        if self._mode is not AuditRepairCandidateStatus.CANDIDATE:
            return AuditRepairCandidateResult(self._mode)
        return self._candidates.read(case_id)

    def preview(
        self,
        case_id: CaseId,
        actor_subject: str,
        candidate_reference: str,
    ) -> AuditRepairPreview | None:
        self.previews += 1
        return self._service.preview(case_id, actor_subject, candidate_reference)

    def confirm(self, request: AuditRepairConfirmRequest) -> AuditRepairResult:
        self.confirms += 1
        result = self._service.confirm(request)
        if result.status.value in {"REPAIRED", "ALREADY_REPAIRED"}:
            self._on_receipt()
        return result

    def snapshot(self) -> AuditRepairFixtureLedger:
        return {
            "audit_candidate_get": self.candidate_gets,
            "audit_preview": self.previews,
            "audit_confirm": self.confirms,
            "audit_event_count": len(self._backend.audits),
            "audit_repair_count": sum(
                point.document.audit_kind.value == "REPAIR"
                for point in self._backend.audits
            ),
            "audit_receipt_count": len(self._backend.receipts),
            "audit_telegram": 0,
        }

    def receipt_complete(self) -> bool:
        return bool(self._backend.receipts)

    def _reset_backend(self) -> None:
        self._backend = MemoryAuditRepairBackend()
        self._candidates = TelegramRecoveryAuditRepairCandidateService(self._backend)
        self._service = TelegramRecoveryAuditRepairService(
            self._candidates,
            MemoryIntentStore(self._backend),
            MemoryEventStore(self._backend),
            MemoryReceiptStore(self._backend),
            AuditRepairControls(self._clock, self._token),
        )

    def _prepare_event_without_receipt(self) -> None:
        self._backend.receipt_failures = 1
        candidate = self._candidates.read(CaseId("case-1")).candidate
        if candidate is None:
            raise AssertionError("fixture candidate unavailable")
        preview = self._service.preview(
            CaseId("case-1"),
            "fixture-operator",
            self._reference(candidate.binding),
        )
        if preview is None:
            raise AssertionError("fixture preview unavailable")
        result = self._service.confirm(
            AuditRepairConfirmRequest(
                case_id=CaseId("case-1"),
                actor_subject="fixture-operator",
                candidate_reference=self._reference(candidate.binding),
                token=preview.confirmation_token,
            )
        )
        if result.status.value != "RECEIPT_PENDING":
            raise AssertionError("fixture pending preparation failed")

    def _token(self) -> str:
        self._token_sequence += 1
        return f"{TOKEN}-{self._token_sequence}"

    @staticmethod
    def _clock() -> datetime:
        return NOW

    @staticmethod
    def _reference(binding: AuditRepairBinding) -> str:
        return audit_repair_candidate_reference(binding)
