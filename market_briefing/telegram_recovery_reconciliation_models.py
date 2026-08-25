from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum, unique
from typing import ClassVar, Final, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing_extensions import override

from .telegram_recovery_audit import RecoveryPreCallAuditStore
from .telegram_recovery_confirmation import (
    CONFIRMATION_TTL_SECONDS,
    RecoveryConfirmationToken,
)
from .telegram_recovery_coordinator_store import RecoveryCoordinatorStore
from .telegram_recovery_identities import (
    AttemptId,
    CaseId,
    EventSequence,
    OriginId,
    TargetFingerprint,
    TelegramMessageId,
    UtcDatetime,
)
from .telegram_recovery_identity import ApprovalPlanDigest, KnownSentDigest, RequestId
from .telegram_recovery_identity_inputs import PinnedObject
from .telegram_recovery_origin import PartReference
from .telegram_recovery_preview_evidence import RecoveryEvidencePointReader
from .telegram_recovery_response_evidence import (
    TransportResponseEvidenceReference,
    TransportResponseEvidenceStore,
)
from .telegram_recovery_store import StorageGeneration
from .telegram_recovery_target_capture import RecoveryTargetResolver

_MODEL_CONFIG: Final = ConfigDict(extra="forbid", frozen=True)
_DIGEST_PATTERN: Final = r"^[0-9a-f]{64}$"
_ID_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"


@dataclass(frozen=True, slots=True)
class ReconciliationIntentError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


@unique
class ReconciliationProofKind(StrEnum):
    DURABLE_UNKNOWN = "DURABLE_UNKNOWN"
    PREPARED_CALL_STARTED = "PREPARED_CALL_STARTED"


_PROOF_REQUIRES_UNKNOWN_EVENT: Final = {
    ReconciliationProofKind.DURABLE_UNKNOWN: False,
    ReconciliationProofKind.PREPARED_CALL_STARTED: True,
}


def proof_requires_unknown_event(kind: ReconciliationProofKind) -> bool:
    """Resolve every proof variant through a total fail-closed table."""
    return _PROOF_REQUIRES_UNKNOWN_EVENT[kind]


class ReconciliationBinding(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    operation_kind: Literal["ATTEST_REMOTE_SENT"] = "ATTEST_REMOTE_SENT"
    case_id: CaseId = Field(pattern=_ID_PATTERN)
    origin_id: OriginId = Field(pattern=_ID_PATTERN)
    logical_revision: EventSequence = Field(strict=True, ge=1)
    case_generation: StorageGeneration = Field(min_length=1, max_length=256)
    catalog_generation: StorageGeneration = Field(min_length=1, max_length=256)
    pinned_objects: tuple[PinnedObject, ...] = Field(min_length=1)
    target_fingerprint: TargetFingerprint = Field(pattern=_DIGEST_PATTERN)
    part: PartReference
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    proof_kind: ReconciliationProofKind
    request_id: RequestId = Field(pattern=_DIGEST_PATTERN)
    known_sent_digest: KnownSentDigest = Field(pattern=_DIGEST_PATTERN)
    case_deadline: UtcDatetime
    plan_digest: ApprovalPlanDigest = Field(pattern=_DIGEST_PATTERN)
    evidence_reference: TransportResponseEvidenceReference


class ReconciliationIntent(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    token_digest: str = Field(pattern=_DIGEST_PATTERN)
    actor_subject: str = Field(min_length=1, max_length=256)
    binding: ReconciliationBinding
    issued_at: UtcDatetime
    approval_expires_at: UtcDatetime

    @model_validator(mode="after")
    def require_actor_and_expiry(self) -> ReconciliationIntent:
        if not self.actor_subject.strip():
            raise ReconciliationIntentError("actor_subject_invalid")
        expected = min(
            self.issued_at + timedelta(seconds=CONFIRMATION_TTL_SECONDS),
            self.binding.case_deadline,
        )
        if (
            self.issued_at >= self.binding.case_deadline
            or self.approval_expires_at != expected
        ):
            raise ReconciliationIntentError("approval_expiry_invalid")
        return self


class ReconciliationConfirmRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, hide_input_in_errors=True
    )

    case_id: CaseId = Field(pattern=_ID_PATTERN)
    actor_subject: str = Field(min_length=1, max_length=256)
    token: RecoveryConfirmationToken
    evidence_reference: TransportResponseEvidenceReference


@dataclass(frozen=True, slots=True)
class ReconciliationPreviewRequest:
    case_id: CaseId
    actor_subject: str
    evidence_reference: TransportResponseEvidenceReference
    now: datetime


@dataclass(frozen=True, slots=True)
class ReconciliationPreview:
    operation_kind: Literal["ATTEST_REMOTE_SENT"]
    part: PartReference
    attempt_id: AttemptId
    plan_digest: ApprovalPlanDigest
    evidence_reference: TransportResponseEvidenceReference
    telegram_message_id: TelegramMessageId
    token: RecoveryConfirmationToken


@unique
class ReconciliationStatus(StrEnum):
    RECONCILED = "RECONCILED"
    STALE = "STALE"
    REJECTED = "REJECTED"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class ReconciliationResult:
    status: ReconciliationStatus
    case_state: str | None
    next_part: PartReference | None
    telegram_call_performed: Literal[False] = False


class ReconciliationIntentRepository(Protocol):
    def create(self, intent: ReconciliationIntent) -> None: ...

    def read(self, token_digest: str) -> ReconciliationIntent | None: ...


@dataclass(frozen=True, slots=True)
class ReconciliationSources:
    store: RecoveryCoordinatorStore
    artifacts: RecoveryEvidencePointReader
    audits: RecoveryPreCallAuditStore
    response_evidence: TransportResponseEvidenceStore
    targets: RecoveryTargetResolver


@dataclass(frozen=True, slots=True)
class ReconciliationControls:
    clock: Callable[[], datetime]
    token_factory: Callable[[], str]
    event_id_factory: Callable[[], str]
    reconciliation_id_factory: Callable[[], str]
