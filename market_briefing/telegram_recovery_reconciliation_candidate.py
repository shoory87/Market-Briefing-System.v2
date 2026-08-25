from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum, unique
from typing import Final, final

from pydantic import ValidationError

from .telegram_recovery_identities import AttemptId, CaseId
from .telegram_recovery_reconciliation_evidence import ReconciliationEvidenceError
from .telegram_recovery_reconciliation_models import ReconciliationSources
from .telegram_recovery_reconciliation_plan import (
    ReconciliationPlanError,
    rebuild_reconciliation_plan,
)
from .telegram_recovery_reducer import replay_recovery
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_response_evidence import (
    StoredTransportResponseEvidence,
    TransportResponseEvidenceIdentity,
    TransportResponseEvidenceIntegrityError,
)
from .telegram_recovery_store import (
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)
from .telegram_recovery_view import PartStatus


@unique
class ReconciliationCandidateStatus(StrEnum):
    CANDIDATE = "CANDIDATE"
    ABSENT = "ABSENT"
    STALE = "STALE"
    INTEGRITY_FAILED = "INTEGRITY_FAILED"
    UNAVAILABLE = "UNAVAILABLE"


_CANDIDATE_HTTP_STATUS: Final = {
    ReconciliationCandidateStatus.CANDIDATE: 200,
    ReconciliationCandidateStatus.ABSENT: 404,
    ReconciliationCandidateStatus.STALE: 409,
    ReconciliationCandidateStatus.INTEGRITY_FAILED: 422,
    ReconciliationCandidateStatus.UNAVAILABLE: 503,
}


@dataclass(frozen=True, slots=True)
class ReconciliationCandidateResult:
    status: ReconciliationCandidateStatus
    candidate: StoredTransportResponseEvidence | None = None


@final
class TelegramRecoveryReconciliationCandidateService:
    """Derive and verify one exact evidence candidate from current case authority."""

    def __init__(self, sources: ReconciliationSources) -> None:
        self._sources = sources

    def read(
        self,
        case_id: CaseId,
        now: datetime,
    ) -> ReconciliationCandidateResult:
        try:
            stored = self._sources.store.read_case(case_id)
            view = replay_recovery(stored.envelope)
            prepared = view.prepared_attempt
            if prepared is None:
                current = next(
                    (
                        part
                        for part in view.parts
                        if part.status
                        in (
                            PartStatus.UNKNOWN,
                            PartStatus.RETRYABLE_DEFINITE_FAILURE,
                        )
                    ),
                    None,
                )
                attempt_id = None if current is None else current.attempt_id
            else:
                current = next(
                    (part for part in view.parts if part.part == prepared.part),
                    None,
                )
                attempt_id = prepared.attempt_id
            if current is None:
                return ReconciliationCandidateResult(
                    ReconciliationCandidateStatus.STALE
                )
            if attempt_id is None:
                return ReconciliationCandidateResult(
                    ReconciliationCandidateStatus.STALE
                )
            identity = TransportResponseEvidenceIdentity(
                case_id=case_id,
                attempt_id=AttemptId(attempt_id),
                part=current.part,
            )
            evidence = self._sources.response_evidence.read(identity)
            if evidence is None:
                return ReconciliationCandidateResult(
                    ReconciliationCandidateStatus.ABSENT
                )
            _ = rebuild_reconciliation_plan(
                self._sources,
                case_id,
                evidence.reference,
                now,
            )
            return ReconciliationCandidateResult(
                ReconciliationCandidateStatus.CANDIDATE,
                evidence,
            )
        except (
            ReconciliationEvidenceError,
            TransportResponseEvidenceIntegrityError,
        ):
            return ReconciliationCandidateResult(
                ReconciliationCandidateStatus.INTEGRITY_FAILED
            )
        except (ReconciliationPlanError, RecoveryTransitionError, ValidationError):
            return ReconciliationCandidateResult(ReconciliationCandidateStatus.STALE)
        except RecoveryStoreNotFoundError:
            return ReconciliationCandidateResult(ReconciliationCandidateStatus.ABSENT)
        except (OSError, RecoveryStoreUnavailableError):
            return ReconciliationCandidateResult(
                ReconciliationCandidateStatus.UNAVAILABLE
            )


def candidate_http_status(status: ReconciliationCandidateStatus) -> int:
    """Resolve every candidate variant through a total fail-closed table."""
    return _CANDIDATE_HTTP_STATUS[status]
