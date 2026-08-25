from __future__ import annotations

from typing_extensions import override
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, NewType, TypeAlias

from pydantic import AfterValidator, AwareDatetime


CaseId = NewType("CaseId", str)
OriginId = NewType("OriginId", str)
ExecutionId = NewType("ExecutionId", str)
PartId = NewType("PartId", str)
EventId = NewType("EventId", str)
ApprovalId = NewType("ApprovalId", str)
LeaseId = NewType("LeaseId", str)
AttemptId = NewType("AttemptId", str)
ReconciliationId = NewType("ReconciliationId", str)
IdempotencyKeyDigest = NewType("IdempotencyKeyDigest", str)
TargetFingerprint = NewType("TargetFingerprint", str)
PayloadDigest = NewType("PayloadDigest", str)
ActorRefDigest = NewType("ActorRefDigest", str)
PartIndex = NewType("PartIndex", int)
EventSequence = NewType("EventSequence", int)
TelegramMessageId = NewType("TelegramMessageId", int)


@dataclass(frozen=True, slots=True)
class RecoveryContractError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def _require_utc(value: datetime) -> datetime:
    if value.utcoffset() != timedelta(0):
        raise RecoveryContractError("datetime_must_be_utc")
    return value


UtcDatetime: TypeAlias = Annotated[AwareDatetime, AfterValidator(_require_utc)]
