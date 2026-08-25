from __future__ import annotations

from typing import ClassVar, Final, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from .telegram_recovery_identities import (
    ActorRefDigest,
    ApprovalId,
    AttemptId,
    CaseId,
    EventSequence,
    LeaseId,
    OriginId,
    TargetFingerprint,
    UtcDatetime,
)
from .telegram_recovery_identity import ApprovalPlanDigest, RequestId
from .telegram_recovery_origin import PartReference

_MODEL_CONFIG: Final = ConfigDict(extra="forbid", frozen=True)
_DIGEST_PATTERN: Final = r"^[0-9a-f]{64}$"
_ID_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"


class RecoveryPreCallAuditEvent(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    schema_version: Literal["telegram_recovery_pre_call_audit.v1"]
    audit_id: str = Field(pattern=_DIGEST_PATTERN)
    created_at: UtcDatetime
    case_id: CaseId = Field(pattern=_ID_PATTERN)
    origin_id: OriginId = Field(pattern=_ID_PATTERN)
    actor_ref_digest: ActorRefDigest = Field(pattern=_DIGEST_PATTERN)
    confirmation_digest: str = Field(pattern=_DIGEST_PATTERN)
    approval_id: ApprovalId = Field(pattern=_ID_PATTERN)
    lease_id: LeaseId = Field(pattern=_ID_PATTERN)
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    part: PartReference
    request_id: RequestId = Field(pattern=_DIGEST_PATTERN)
    plan_digest: ApprovalPlanDigest = Field(pattern=_DIGEST_PATTERN)


class _RecoveryTargetCheck(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    check_id: str = Field(pattern=_DIGEST_PATTERN)
    recorded_at: UtcDatetime
    case_id: CaseId = Field(pattern=_ID_PATTERN)
    origin_id: OriginId = Field(pattern=_ID_PATTERN)
    confirmation_digest: str = Field(pattern=_DIGEST_PATTERN)
    logical_revision: EventSequence = Field(strict=True, ge=1)
    expected_target_fingerprint: TargetFingerprint = Field(pattern=_DIGEST_PATTERN)
    request_id: RequestId = Field(pattern=_DIGEST_PATTERN)
    plan_digest: ApprovalPlanDigest = Field(pattern=_DIGEST_PATTERN)


class RecoveryTargetCheckStarted(_RecoveryTargetCheck):
    schema_version: Literal["telegram_recovery_target_check.v1"]
    event_type: Literal["TARGET_CHECK_STARTED"]


class RecoveryTargetCheckPassed(_RecoveryTargetCheck):
    schema_version: Literal["telegram_recovery_target_check.v1"]
    event_type: Literal["TARGET_CHECK_PASSED"]
    observed_target_fingerprint: TargetFingerprint = Field(pattern=_DIGEST_PATTERN)


class RecoveryTransportCallStarted(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    schema_version: Literal["telegram_recovery_transport_call.v1"]
    event_type: Literal["TRANSPORT_CALL_STARTED"]
    call_id: str = Field(pattern=_DIGEST_PATTERN)
    recorded_at: UtcDatetime
    case_id: CaseId = Field(pattern=_ID_PATTERN)
    origin_id: OriginId = Field(pattern=_ID_PATTERN)
    confirmation_digest: str = Field(pattern=_DIGEST_PATTERN)
    logical_revision: EventSequence = Field(strict=True, ge=1)
    approval_id: ApprovalId = Field(pattern=_ID_PATTERN)
    lease_id: LeaseId = Field(pattern=_ID_PATTERN)
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    part: PartReference
    request_id: RequestId = Field(pattern=_DIGEST_PATTERN)
    plan_digest: ApprovalPlanDigest = Field(pattern=_DIGEST_PATTERN)


class RecoveryPreCallAuditStore(Protocol):
    """Persist pre-call evidence and durable target-drift poison markers."""

    def append_pre_call(self, event: RecoveryPreCallAuditEvent) -> None: ...

    def append_target_check_started(
        self,
        record: RecoveryTargetCheckStarted,
    ) -> None: ...

    def read_target_check_started(
        self,
        check_id: str,
    ) -> RecoveryTargetCheckStarted | None: ...

    def append_target_check_passed(
        self,
        record: RecoveryTargetCheckPassed,
    ) -> None: ...

    def read_target_check_passed(
        self,
        check_id: str,
    ) -> RecoveryTargetCheckPassed | None: ...

    def read_incomplete_target_check(
        self,
        case_id: CaseId,
    ) -> RecoveryTargetCheckStarted | None: ...

    def append_transport_call_started(
        self,
        record: RecoveryTransportCallStarted,
    ) -> None: ...

    def read_transport_call_started(
        self,
        call_id: str,
    ) -> RecoveryTransportCallStarted | None: ...


class RecoveryPreCallAuditError(OSError):
    def __init__(self, code: str) -> None:
        self.code: str = code
        super().__init__(code)
