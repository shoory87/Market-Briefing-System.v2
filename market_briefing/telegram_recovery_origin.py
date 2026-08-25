from __future__ import annotations

from datetime import timedelta
from typing import ClassVar, Final, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .telegram_recovery_identities import (
    ExecutionId,
    IdempotencyKeyDigest,
    OriginId,
    PartId,
    PartIndex,
    PayloadDigest,
    RecoveryContractError,
    TargetFingerprint,
    UtcDatetime,
)


_MODEL_CONFIG: Final = ConfigDict(extra="forbid", frozen=True)
_ID_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
_DIGEST_PATTERN: Final = r"^[0-9a-f]{64}$"


class RecoveryOrigin(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    origin_id: OriginId = Field(pattern=_ID_PATTERN)
    execution_id: ExecutionId = Field(pattern=_ID_PATTERN)
    idempotency_key_digest: IdempotencyKeyDigest = Field(pattern=_DIGEST_PATTERN)
    target_fingerprint: TargetFingerprint = Field(pattern=_DIGEST_PATTERN)
    original_send_started_at_utc: UtcDatetime
    case_deadline: UtcDatetime

    @model_validator(mode="after")
    def validate_deadline(self) -> Self:
        if self.case_deadline <= self.original_send_started_at_utc:
            raise RecoveryContractError("case_deadline_not_after_send_start")
        if self.case_deadline > self.original_send_started_at_utc + timedelta(
            minutes=30
        ):
            raise RecoveryContractError("case_deadline_exceeds_thirty_minutes")
        return self


class RecoveryPartFact(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    part_id: PartId = Field(pattern=_ID_PATTERN)
    part_index: PartIndex = Field(strict=True, ge=1, le=4)
    payload_digest: PayloadDigest = Field(pattern=_DIGEST_PATTERN)


class PartReference(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    part_id: PartId = Field(pattern=_ID_PATTERN)
    part_index: PartIndex = Field(strict=True, ge=1, le=4)
