from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta
from typing import final

from .telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
    audit_repair_candidate_reference,
)
from .telegram_recovery_audit_repair_models import (
    AuditRepairCandidate,
    AuditRepairCandidateStatus,
    AuditRepairConfirmRequest,
    AuditRepairControls,
    AuditRepairEventStore,
    AuditRepairIntent,
    AuditRepairIntentRepository,
    AuditRepairPreview,
    AuditRepairReceipt,
    AuditRepairReceiptPoint,
    AuditRepairReceiptStore,
    AuditRepairResult,
    AuditRepairResultStatus,
    repair_token,
)
from .telegram_recovery_audit_repair_receipt import (
    serialize_audit_repair_receipt,
)
from .telegram_recovery_audit_store import (
    RecoveryAuditStoreConflictError,
    RecoveryAuditStoreUnavailableError,
)
from .telegram_recovery_confirmation import CONFIRMATION_TTL_SECONDS
from .telegram_recovery_identities import CaseId


@final
class TelegramRecoveryAuditRepairService:
    """Append only an approved audit repair and never acquire send authority."""

    def __init__(
        self,
        candidates: TelegramRecoveryAuditRepairCandidateService,
        intents: AuditRepairIntentRepository,
        events: AuditRepairEventStore,
        receipts: AuditRepairReceiptStore,
        controls: AuditRepairControls,
    ) -> None:
        self._candidates = candidates
        self._intents = intents
        self._events = events
        self._receipts = receipts
        self._controls = controls

    def preview(
        self,
        case_id: CaseId,
        actor_subject: str,
        candidate_reference: str,
    ) -> AuditRepairPreview | None:
        result = self._candidates.read(case_id)
        candidate = result.candidate
        if (
            result.status is not AuditRepairCandidateStatus.CANDIDATE
            or candidate is None
            or not hmac.compare_digest(
                audit_repair_candidate_reference(candidate.binding),
                candidate_reference,
            )
        ):
            return None
        if candidate.already_repaired:
            try:
                if self._receipts.read(candidate.binding.receipt_id) is not None:
                    return None
            except OSError:
                return None
        now = self._controls.clock()
        token = repair_token(self._controls.token_factory())
        token_digest = hashlib.sha256(token.reveal().encode()).hexdigest()
        self._intents.create(
            AuditRepairIntent(
                token_digest=token_digest,
                actor_subject=actor_subject,
                binding=candidate.binding,
                issued_at=now,
                approval_expires_at=now + timedelta(seconds=CONFIRMATION_TTL_SECONDS),
            )
        )
        return AuditRepairPreview(candidate.binding, token)

    def confirm(self, request: AuditRepairConfirmRequest) -> AuditRepairResult:
        digest = hashlib.sha256(request.token.reveal().encode()).hexdigest()
        try:
            intent = self._intents.read(digest)
        except OSError:
            return _result(AuditRepairResultStatus.UNAVAILABLE)
        if intent is None:
            return _result(AuditRepairResultStatus.STALE)
        if not hmac.compare_digest(intent.actor_subject, request.actor_subject):
            return _result(AuditRepairResultStatus.REJECTED)
        now = self._controls.clock()
        if now >= intent.approval_expires_at:
            return _result(AuditRepairResultStatus.STALE)
        result = self._candidates.read(request.case_id)
        candidate = result.candidate
        if (
            result.status is not AuditRepairCandidateStatus.CANDIDATE
            or candidate is None
        ):
            return _result(AuditRepairResultStatus.STALE)
        reference = audit_repair_candidate_reference(candidate.binding)
        if intent.binding != candidate.binding or not hmac.compare_digest(
            reference, request.candidate_reference
        ):
            return _result(AuditRepairResultStatus.STALE)
        receipt = _receipt(candidate, request.actor_subject, now)
        try:
            existing_receipt = self._receipts.read(receipt.receipt_id)
        except OSError:
            return _result(AuditRepairResultStatus.UNAVAILABLE)
        if existing_receipt is not None and (
            not candidate.already_repaired
            or not _receipt_bytes_match(existing_receipt, receipt)
        ):
            return _result(AuditRepairResultStatus.UNAVAILABLE, receipt.receipt_id)
        try:
            claimed = self._intents.claim(digest)
        except OSError:
            return _result(AuditRepairResultStatus.UNAVAILABLE)
        if not claimed:
            return _result(AuditRepairResultStatus.REJECTED)
        if existing_receipt is not None:
            return _result(
                AuditRepairResultStatus.ALREADY_REPAIRED,
                receipt.receipt_id,
            )
        appended = candidate.already_repaired
        if not appended:
            appended = self._append(candidate)
            if not appended:
                return _result(AuditRepairResultStatus.UNAVAILABLE)
        try:
            self._receipts.create(receipt)
        except OSError:
            try:
                conflicted = self._receipts.read(receipt.receipt_id)
            except OSError:
                conflicted = None
            if conflicted is None:
                return _result(
                    AuditRepairResultStatus.RECEIPT_PENDING,
                    receipt.receipt_id,
                )
            status = (
                AuditRepairResultStatus.ALREADY_REPAIRED
                if _receipt_bytes_match(conflicted, receipt)
                else AuditRepairResultStatus.UNAVAILABLE
            )
            return _result(status, receipt.receipt_id)
        status = (
            AuditRepairResultStatus.ALREADY_REPAIRED
            if candidate.already_repaired
            else AuditRepairResultStatus.REPAIRED
        )
        return _result(status, receipt.receipt_id)

    def _append(self, candidate: AuditRepairCandidate) -> bool:
        try:
            self._events.create(candidate.repair)
        except RecoveryAuditStoreConflictError:
            try:
                existing = self._events.read(
                    candidate.binding.case_id,
                    candidate.repair.audit_event_id,
                )
            except RecoveryAuditStoreUnavailableError:
                return False
            return existing == candidate.repair
        except RecoveryAuditStoreUnavailableError:
            return False
        return True


def _receipt_bytes_match(
    point: AuditRepairReceiptPoint,
    expected: AuditRepairReceipt,
) -> bool:
    canonical = serialize_audit_repair_receipt(expected)
    return point.receipt == expected and hmac.compare_digest(point.payload, canonical)


def _receipt(
    candidate: AuditRepairCandidate,
    actor_subject: str,
    repaired_at: datetime,
) -> AuditRepairReceipt:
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
        actor_ref_digest=hashlib.sha256(actor_subject.encode()).hexdigest(),
        repaired_at=repaired_at,
    )


def _result(
    status: AuditRepairResultStatus,
    receipt_id: str | None = None,
) -> AuditRepairResult:
    return AuditRepairResult(status, receipt_id)
