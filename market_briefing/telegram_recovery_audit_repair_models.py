from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum, unique
from typing import ClassVar, Final, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from typing_extensions import override

from .telegram_recovery_audit_documents import (
    AuditFailureCode,
    RecoveryAuditEventDocument,
    RecoveryAuditFailureDocument,
)
from .telegram_recovery_confirmation import (
    CONFIRMATION_TTL_SECONDS,
    RecoveryConfirmationToken,
)
from .telegram_recovery_identities import CaseId, UtcDatetime
from .telegram_recovery_store import StorageGeneration, StoredRecoveryCase

_CONFIG: Final = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
_DIGEST: Final = r"^[0-9a-f]{64}$"
_ID: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"


@unique
class AuditRepairCandidateStatus(StrEnum):
    CANDIDATE = "CANDIDATE"
    ABSENT = "ABSENT"
    STALE_CONFLICT = "STALE_CONFLICT"
    INTEGRITY_UNREPAIRABLE = "INTEGRITY_UNREPAIRABLE"
    UNAVAILABLE = "UNAVAILABLE"


@unique
class AuditRepairResultStatus(StrEnum):
    REPAIRED = "REPAIRED"
    RECEIPT_PENDING = "RECEIPT_PENDING"
    ALREADY_REPAIRED = "ALREADY_REPAIRED"
    STALE = "STALE"
    REJECTED = "REJECTED"
    UNAVAILABLE = "UNAVAILABLE"


class AuditRepairBinding(BaseModel):
    model_config: ClassVar[ConfigDict] = _CONFIG

    operation_kind: Literal["REPAIR_AUDIT_STATUS"] = "REPAIR_AUDIT_STATUS"
    purpose: Literal["complete_exact_failed_audit_append"] = (
        "complete_exact_failed_audit_append"
    )
    missing_status_kind: Literal["AUDIT_FAILURE_REMNANT"] = "AUDIT_FAILURE_REMNANT"
    integrity_state: Literal["UNAVAILABLE", "VERIFIED"]
    failure_code: AuditFailureCode
    case_id: CaseId = Field(pattern=_ID)
    case_generation: StorageGeneration = Field(min_length=1, max_length=256)
    case_sha256: str = Field(pattern=_DIGEST)
    source_audit_event_id: str = Field(pattern=_DIGEST)
    source_generation: StorageGeneration = Field(min_length=1, max_length=256)
    source_sha256: str = Field(pattern=_DIGEST)
    failure_id: str = Field(pattern=_DIGEST)
    failure_generation: StorageGeneration = Field(min_length=1, max_length=256)
    failure_sha256: str = Field(pattern=_DIGEST)
    repair_audit_event_id: str = Field(pattern=_DIGEST)
    receipt_id: str = Field(pattern=_DIGEST)


class AuditRepairIntent(BaseModel):
    model_config: ClassVar[ConfigDict] = _CONFIG

    token_digest: str = Field(pattern=_DIGEST)
    actor_subject: str = Field(min_length=1, max_length=256)
    binding: AuditRepairBinding
    issued_at: UtcDatetime
    approval_expires_at: UtcDatetime

    @model_validator(mode="after")
    def require_exact_expiry(self) -> AuditRepairIntent:
        expected = self.issued_at + timedelta(seconds=CONFIRMATION_TTL_SECONDS)
        if not self.actor_subject.strip() or self.approval_expires_at != expected:
            raise AuditRepairModelError("audit_repair_intent_invalid")
        return self


class AuditRepairReceipt(BaseModel):
    model_config: ClassVar[ConfigDict] = _CONFIG

    schema_version: Literal["telegram_recovery_audit_repair_receipt.v1"] = (
        "telegram_recovery_audit_repair_receipt.v1"
    )
    receipt_id: str = Field(pattern=_DIGEST)
    case_id: CaseId = Field(pattern=_ID)
    source_audit_event_id: str = Field(pattern=_DIGEST)
    source_sha256: str = Field(pattern=_DIGEST)
    source_generation: StorageGeneration = Field(min_length=1, max_length=256)
    failure_id: str = Field(pattern=_DIGEST)
    failure_sha256: str = Field(pattern=_DIGEST)
    failure_generation: StorageGeneration = Field(min_length=1, max_length=256)
    repair_audit_event_id: str = Field(pattern=_DIGEST)
    actor_ref_digest: str = Field(pattern=_DIGEST)
    repaired_at: UtcDatetime
    status: Literal["REPAIRED"] = "REPAIRED"


@dataclass(frozen=True, slots=True)
class AuditDocumentPoint:
    document: RecoveryAuditEventDocument
    generation: StorageGeneration
    payload: bytes


@dataclass(frozen=True, slots=True)
class AuditFailurePoint:
    document: RecoveryAuditFailureDocument
    generation: StorageGeneration
    payload: bytes


@dataclass(frozen=True, slots=True)
class AuditRepairReceiptPoint:
    receipt: AuditRepairReceipt
    generation: StorageGeneration
    payload: bytes


@dataclass(frozen=True, slots=True)
class AuditRepairEvidence:
    stored: StoredRecoveryCase
    case_payload: bytes
    audits: tuple[AuditDocumentPoint, ...]
    failures: tuple[AuditFailurePoint, ...]


@dataclass(frozen=True, slots=True)
class AuditRepairCandidate:
    binding: AuditRepairBinding
    source: RecoveryAuditEventDocument
    failure: RecoveryAuditFailureDocument
    repair: RecoveryAuditEventDocument
    already_repaired: bool


@dataclass(frozen=True, slots=True)
class AuditRepairCandidateResult:
    status: AuditRepairCandidateStatus
    candidate: AuditRepairCandidate | None = None


@dataclass(frozen=True, slots=True)
class AuditRepairPreview:
    binding: AuditRepairBinding
    confirmation_token: RecoveryConfirmationToken
    telegram_call_performed: Literal[False] = False


class AuditRepairConfirmRequest(BaseModel):
    model_config: ClassVar[ConfigDict] = _CONFIG

    case_id: CaseId = Field(pattern=_ID)
    actor_subject: str = Field(min_length=1, max_length=256)
    candidate_reference: str = Field(pattern=_DIGEST)
    token: RecoveryConfirmationToken


@dataclass(frozen=True, slots=True)
class AuditRepairResult:
    status: AuditRepairResultStatus
    receipt_id: str | None
    telegram_call_performed: Literal[False] = False


@dataclass(frozen=True, slots=True)
class AuditRepairModelError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


class AuditRepairEvidenceReader(Protocol):
    def read(self, case_id: CaseId) -> AuditRepairEvidence: ...


class AuditRepairIntentRepository(Protocol):
    def create(self, intent: AuditRepairIntent) -> None: ...
    def read(self, token_digest: str) -> AuditRepairIntent | None: ...
    def claim(self, token_digest: str) -> bool: ...


class AuditRepairReceiptStore(Protocol):
    def create(self, receipt: AuditRepairReceipt) -> None: ...
    def read(self, receipt_id: str) -> AuditRepairReceiptPoint | None: ...


class AuditRepairEventStore(Protocol):
    def create(self, document: RecoveryAuditEventDocument) -> None: ...
    def read(
        self, case_id: CaseId, audit_event_id: str
    ) -> RecoveryAuditEventDocument: ...


@dataclass(frozen=True, slots=True)
class AuditRepairControls:
    clock: Callable[[], datetime]
    token_factory: Callable[[], str]


def repair_token(raw: str) -> RecoveryConfirmationToken:
    return RecoveryConfirmationToken(raw=SecretStr(raw))
