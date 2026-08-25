from __future__ import annotations

import hashlib
from typing import final

from .telegram_recovery_audit_builders import (
    build_event_audit_document,
    build_stage_audit_document,
)
from .telegram_recovery_audit_codec import (
    RecoveryAuditParseError,
    parse_audit_document,
    parse_audit_failure,
)
from .telegram_recovery_audit_documents import (
    AuditEventKind,
    RecoveryAuditEventDocument,
    RecoveryAuditFailureDocument,
    build_failure_audit_document,
)
from .telegram_recovery_audit_repair_models import (
    AuditDocumentPoint,
    AuditFailurePoint,
    AuditRepairBinding,
    AuditRepairCandidate,
    AuditRepairCandidateResult,
    AuditRepairCandidateStatus,
    AuditRepairEvidenceReader,
)
from .telegram_recovery_audit_validation import verify_recovery_audit
from .telegram_recovery_identities import CaseId


@final
class TelegramRecoveryAuditRepairCandidateService:
    """Derive one exact repair from durable case and audit point-read evidence."""

    def __init__(self, evidence: AuditRepairEvidenceReader) -> None:
        self._evidence = evidence

    def read(self, case_id: CaseId) -> AuditRepairCandidateResult:
        evidence = self._evidence.read(case_id)
        envelope = evidence.stored.envelope
        try:
            documents = tuple(_authoritative_audit(point) for point in evidence.audits)
            failures = tuple(
                _authoritative_failure(point) for point in evidence.failures
            )
        except RecoveryAuditParseError:
            return _result(AuditRepairCandidateStatus.STALE_CONFLICT)
        if any(document.case_id != case_id for document in documents) or any(
            failure.case_id != case_id for failure in failures
        ):
            return _result(AuditRepairCandidateStatus.STALE_CONFLICT)
        current = verify_recovery_audit(envelope, documents, failures)
        if not failures:
            status = (
                AuditRepairCandidateStatus.ABSENT
                if current is None
                else AuditRepairCandidateStatus.INTEGRITY_UNREPAIRABLE
            )
            return _result(status)
        if len(failures) != 1:
            return _result(AuditRepairCandidateStatus.STALE_CONFLICT)
        failure_point = evidence.failures[0]
        failure = failure_point.document
        source_point = next(
            (
                point
                for point in evidence.audits
                if point.document.source_event_id == failure.source_event_id
                and point.document.audit_kind is not AuditEventKind.REPAIR
            ),
            None,
        )
        if source_point is None:
            return _result(AuditRepairCandidateStatus.INTEGRITY_UNREPAIRABLE)
        source = source_point.document
        expected_source = build_event_audit_document(
            envelope.events[int(source.event_revision) - 1]
        )
        if source != expected_source or failure != build_failure_audit_document(
            source, failure.failure_code
        ):
            return _result(AuditRepairCandidateStatus.STALE_CONFLICT)
        repair = build_stage_audit_document(source, AuditEventKind.REPAIR)
        matching = tuple(
            item for item in documents if item.audit_event_id == repair.audit_event_id
        )
        if matching and matching != (repair,):
            return _result(AuditRepairCandidateStatus.STALE_CONFLICT)
        already_repaired = matching == (repair,)
        repaired_documents = documents if already_repaired else (*documents, repair)
        if verify_recovery_audit(envelope, repaired_documents, failures) is not None:
            return _result(AuditRepairCandidateStatus.INTEGRITY_UNREPAIRABLE)
        case_sha256 = hashlib.sha256(evidence.case_payload).hexdigest()
        seed = ":".join(
            (
                str(case_id),
                source.audit_event_id,
                failure.failure_id,
                repair.audit_event_id,
            )
        )
        receipt_id = hashlib.sha256(f"receipt:{seed}".encode()).hexdigest()
        binding = AuditRepairBinding(
            integrity_state="VERIFIED" if already_repaired else "UNAVAILABLE",
            failure_code=failure.failure_code,
            case_id=case_id,
            case_generation=evidence.stored.generation,
            case_sha256=case_sha256,
            source_audit_event_id=source.audit_event_id,
            source_generation=source_point.generation,
            source_sha256=hashlib.sha256(source_point.payload).hexdigest(),
            failure_id=failure.failure_id,
            failure_generation=failure_point.generation,
            failure_sha256=hashlib.sha256(failure_point.payload).hexdigest(),
            repair_audit_event_id=repair.audit_event_id,
            receipt_id=receipt_id,
        )
        return AuditRepairCandidateResult(
            AuditRepairCandidateStatus.CANDIDATE,
            AuditRepairCandidate(binding, source, failure, repair, already_repaired),
        )


def _authoritative_audit(
    point: AuditDocumentPoint,
) -> RecoveryAuditEventDocument:
    parsed = parse_audit_document(point.payload)
    if parsed != point.document:
        raise RecoveryAuditParseError("audit_point_metadata_mismatch")
    return parsed


def _authoritative_failure(
    point: AuditFailurePoint,
) -> RecoveryAuditFailureDocument:
    parsed = parse_audit_failure(point.payload)
    if parsed != point.document:
        raise RecoveryAuditParseError("audit_failure_point_metadata_mismatch")
    return parsed


def audit_repair_candidate_reference(binding: AuditRepairBinding) -> str:
    return hashlib.sha256(binding.model_dump_json().encode()).hexdigest()


def _result(status: AuditRepairCandidateStatus) -> AuditRepairCandidateResult:
    return AuditRepairCandidateResult(status)
