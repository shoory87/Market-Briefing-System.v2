from __future__ import annotations

from datetime import UTC, datetime
from typing import Final, final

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
from market_briefing.telegram_recovery_reconciliation_candidate import (
    ReconciliationCandidateResult,
    ReconciliationCandidateStatus,
)
from market_briefing.telegram_recovery_response_evidence import (
    TransportResponseEvidence,
    TransportResponseEvidenceIdentity,
    stored_transport_response_evidence,
)
from market_briefing.telegram_recovery_store import StorageGeneration

_CANDIDATE_PRESENT: Final = {
    ReconciliationCandidateStatus.CANDIDATE: True,
    ReconciliationCandidateStatus.ABSENT: False,
    ReconciliationCandidateStatus.STALE: False,
    ReconciliationCandidateStatus.INTEGRITY_FAILED: False,
    ReconciliationCandidateStatus.UNAVAILABLE: False,
}


@final
class FakeReconciliationCandidate:
    def __init__(self) -> None:
        self.calls: list[tuple[CaseId, datetime]] = []
        self.status = ReconciliationCandidateStatus.CANDIDATE
        self.stored = stored_transport_response_evidence(
            TransportResponseEvidence(
                identity=TransportResponseEvidenceIdentity(
                    case_id=CaseId("case-exact-1"),
                    attempt_id=AttemptId("attempt-1"),
                    part=PartReference(
                        part_id=PartId("part-2"),
                        part_index=PartIndex(2),
                    ),
                ),
                telegram_message_id=TelegramMessageId(202),
                target_fingerprint=TargetFingerprint("a" * 64),
                payload_digest=PayloadDigest("b" * 64),
                options_digest="c" * 64,
                origin_id=OriginId("origin-1"),
                pinned_objects_digest="d" * 64,
                prepared_case_generation=StorageGeneration("case-generation-2"),
                created_at=datetime(2026, 8, 23, 12, 0, tzinfo=UTC),
            ),
            StorageGeneration("evidence-generation-1"),
        )

    def reset(self) -> None:
        self.calls.clear()
        self.status = ReconciliationCandidateStatus.CANDIDATE

    def read(self, case_id: CaseId, now: datetime) -> ReconciliationCandidateResult:
        self.calls.append((case_id, now))
        if not _CANDIDATE_PRESENT[self.status]:
            return ReconciliationCandidateResult(self.status)
        if case_id == self.stored.evidence.identity.case_id:
            return ReconciliationCandidateResult(self.status, self.stored)
        identity = self.stored.evidence.identity.model_copy(update={"case_id": case_id})
        evidence = self.stored.evidence.model_copy(update={"identity": identity})
        return ReconciliationCandidateResult(
            self.status,
            stored_transport_response_evidence(
                evidence,
                StorageGeneration("evidence-generation-1"),
            ),
        )
