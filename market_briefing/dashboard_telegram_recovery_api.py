from __future__ import annotations

from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

from .telegram_recovery_response_evidence import (
    TransportResponseEvidenceReference,
)

_STRICT_CONFIG = ConfigDict(
    extra="forbid",
    frozen=True,
    hide_input_in_errors=True,
)
_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
_TOKEN_PATTERN = r"^[A-Za-z0-9_-]{16,512}$"


class RecoveryApiModel(BaseModel):
    model_config: ClassVar[ConfigDict] = _STRICT_CONFIG


class RecoveryCasePath(RecoveryApiModel):
    case_id: str = Field(pattern=_ID_PATTERN, min_length=1, max_length=128)


class EmptyRecoveryRequest(RecoveryApiModel):
    pass


class RecoveryConfirmBody(RecoveryApiModel):
    confirmation_token: str = Field(
        pattern=_TOKEN_PATTERN,
        min_length=16,
        max_length=512,
    )


class ReconciliationPreviewBody(RecoveryApiModel):
    evidence_reference: TransportResponseEvidenceReference


class ReconciliationConfirmBody(RecoveryConfirmBody):
    evidence_reference: TransportResponseEvidenceReference


class RecoveryCaseResponse(RecoveryApiModel):
    case_id: str
    integrity: Literal["VERIFIED", "UNAVAILABLE"]
    state: str | None
    next_action: str | None
    attempt_certainty: str
    attempt_count: int = Field(ge=0)
    confirmation_count: int = Field(ge=0)
    unknown_count: int = Field(ge=0)
    api_call_performed: bool
    message_ids: tuple[int, ...]
    retry_at: str | None
    reason_codes: tuple[str, ...]


class RecoveryCaseListResponse(RecoveryApiModel):
    cases: tuple[RecoveryCaseResponse, ...]


class RecoveryMetricsResponse(RecoveryApiModel):
    action_required: int = Field(ge=0)
    executing: int = Field(ge=0)
    retry_wait: int = Field(ge=0)
    reconciliation_required: int = Field(ge=0)
    recovered: int = Field(ge=0)
    closed: int = Field(ge=0)
    integrity_unavailable: int = Field(ge=0)
    attempts: int = Field(ge=0)
    confirmations: int = Field(ge=0)
    unknowns: int = Field(ge=0)
    api_call_cases: int = Field(ge=0)


class RecoveryPreviewResponse(RecoveryApiModel):
    operation_kind: Literal["RECOVER_PART"] = "RECOVER_PART"
    case_id: str
    authorized_part_index: int = Field(ge=1, le=4)
    suffix_part_indexes: tuple[int, ...] = Field(min_length=1, max_length=4)
    max_api_calls: Literal[1] = 1
    confirmation_token: str


class RecoveryConfirmResponse(RecoveryApiModel):
    status: str
    telegram_call_performed: bool
    next_authority_available: bool


class ReconciliationEvidenceResponse(RecoveryApiModel):
    status: str
    evidence_reference: TransportResponseEvidenceReference | None = None
    telegram_message_id: int | None = Field(default=None, gt=0)
    created_at: str | None = None


class ReconciliationPreviewResponse(RecoveryApiModel):
    operation_kind: Literal["ATTEST_REMOTE_SENT"] = "ATTEST_REMOTE_SENT"
    case_id: str
    part_index: int = Field(ge=1, le=4)
    evidence_reference: TransportResponseEvidenceReference
    telegram_message_id: int = Field(gt=0)
    confirmation_token: str


class ReconciliationConfirmResponse(RecoveryApiModel):
    status: str
    telegram_call_performed: Literal[False] = False
