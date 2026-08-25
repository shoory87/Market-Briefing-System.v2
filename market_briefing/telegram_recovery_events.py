from __future__ import annotations

from typing import Annotated, ClassVar, Final, Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field
from typing_extensions import override

from .telegram_recovery_identities import (
    ActorRefDigest,
    ApprovalId,
    AttemptId,
    CaseId,
    EventId,
    EventSequence,
    LeaseId,
    OriginId,
    ReconciliationId,
    TelegramMessageId,
    UtcDatetime,
)
from .telegram_recovery_origin import PartReference


_MODEL_CONFIG: Final = ConfigDict(extra="forbid", frozen=True)
_ID_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
_DIGEST_PATTERN: Final = r"^[0-9a-f]{64}$"
_CODE_PATTERN: Final = r"^[a-z][a-z0-9_]{0,63}$"


class _OriginOutcome(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    part: PartReference

    @property
    def recorded_attempt_id(self) -> AttemptId | None:
        return None

    @property
    def recorded_message_id(self) -> TelegramMessageId | None:
        return None

    @property
    def retry_not_before(self) -> UtcDatetime | None:
        return None


class OriginPartSent(_OriginOutcome):
    outcome_type: Literal["SENT"]
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    telegram_message_id: TelegramMessageId = Field(strict=True, gt=0)

    @property
    @override
    def recorded_attempt_id(self) -> AttemptId:
        return self.attempt_id

    @property
    @override
    def recorded_message_id(self) -> TelegramMessageId:
        return self.telegram_message_id


class OriginPartRetryableFailure(_OriginOutcome):
    outcome_type: Literal["RETRYABLE_DEFINITE_FAILURE"]
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    not_before: UtcDatetime

    @property
    @override
    def recorded_attempt_id(self) -> AttemptId:
        return self.attempt_id

    @property
    @override
    def retry_not_before(self) -> UtcDatetime:
        return self.not_before


class OriginPartTerminalFailure(_OriginOutcome):
    outcome_type: Literal["TERMINAL_DEFINITE_FAILURE"]
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    failure_code: str = Field(pattern=_CODE_PATTERN)

    @property
    @override
    def recorded_attempt_id(self) -> AttemptId:
        return self.attempt_id


class OriginPartUnknown(_OriginOutcome):
    outcome_type: Literal["UNKNOWN"]
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    uncertainty_code: str = Field(pattern=_CODE_PATTERN)

    @property
    @override
    def recorded_attempt_id(self) -> AttemptId:
        return self.attempt_id


class OriginPartUnattempted(_OriginOutcome):
    outcome_type: Literal["PROVEN_UNATTEMPTED"]


OriginPartOutcome: TypeAlias = Annotated[
    OriginPartSent
    | OriginPartRetryableFailure
    | OriginPartTerminalFailure
    | OriginPartUnknown
    | OriginPartUnattempted,
    Field(discriminator="outcome_type"),
]


class _RecoveryEvent(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    event_id: EventId = Field(pattern=_ID_PATTERN)
    case_id: CaseId = Field(pattern=_ID_PATTERN)
    origin_id: OriginId = Field(pattern=_ID_PATTERN)
    sequence: EventSequence = Field(strict=True, ge=1)
    occurred_at: UtcDatetime


class CaseOpenedEvent(_RecoveryEvent):
    event_type: Literal["CASE_OPENED"]
    outcomes: tuple[OriginPartOutcome, ...] = Field(min_length=2, max_length=4)


class ApprovalRequestedEvent(_RecoveryEvent):
    event_type: Literal["APPROVAL_REQUESTED"]
    approval_id: ApprovalId = Field(pattern=_ID_PATTERN)
    part: PartReference
    actor_ref_digest: ActorRefDigest = Field(pattern=_DIGEST_PATTERN)


class ApprovalGrantedEvent(_RecoveryEvent):
    event_type: Literal["APPROVAL_GRANTED"]
    approval_id: ApprovalId = Field(pattern=_ID_PATTERN)
    part: PartReference
    actor_ref_digest: ActorRefDigest = Field(pattern=_DIGEST_PATTERN)


class LeaseAcquiredEvent(_RecoveryEvent):
    event_type: Literal["LEASE_ACQUIRED"]
    approval_id: ApprovalId = Field(pattern=_ID_PATTERN)
    lease_id: LeaseId = Field(pattern=_ID_PATTERN)
    part: PartReference
    lease_expires_at: UtcDatetime


class AttemptPreparedEvent(_RecoveryEvent):
    event_type: Literal["ATTEMPT_PREPARED"]
    approval_id: ApprovalId = Field(pattern=_ID_PATTERN)
    lease_id: LeaseId = Field(pattern=_ID_PATTERN)
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    part: PartReference


class _AttemptOutcomeEvent(_RecoveryEvent):
    approval_id: ApprovalId = Field(pattern=_ID_PATTERN)
    lease_id: LeaseId = Field(pattern=_ID_PATTERN)
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    part: PartReference


class PartSentEvent(_AttemptOutcomeEvent):
    event_type: Literal["PART_SENT"]
    telegram_message_id: TelegramMessageId = Field(strict=True, gt=0)


class PartRetryableFailureEvent(_AttemptOutcomeEvent):
    event_type: Literal["PART_RETRYABLE_FAILURE"]
    not_before: UtcDatetime


class PartTerminalFailureEvent(_AttemptOutcomeEvent):
    event_type: Literal["PART_TERMINAL_FAILURE"]
    failure_code: str = Field(pattern=_CODE_PATTERN)


class PartUnknownEvent(_AttemptOutcomeEvent):
    event_type: Literal["PART_UNKNOWN"]
    uncertainty_code: str = Field(pattern=_CODE_PATTERN)


class RemoteSentAttestedEvent(_RecoveryEvent):
    event_type: Literal["REMOTE_SENT_ATTESTED"]
    reconciliation_id: ReconciliationId = Field(pattern=_ID_PATTERN)
    attempt_id: AttemptId = Field(pattern=_ID_PATTERN)
    part: PartReference
    actor_ref_digest: ActorRefDigest = Field(pattern=_DIGEST_PATTERN)
    telegram_message_id: TelegramMessageId = Field(strict=True, gt=0)


class CaseClosedEvent(_RecoveryEvent):
    event_type: Literal["CASE_CLOSED"]
    close_code: str = Field(pattern=_CODE_PATTERN)


RecoveryEvent: TypeAlias = Annotated[
    CaseOpenedEvent
    | ApprovalRequestedEvent
    | ApprovalGrantedEvent
    | LeaseAcquiredEvent
    | AttemptPreparedEvent
    | PartSentEvent
    | PartRetryableFailureEvent
    | PartTerminalFailureEvent
    | PartUnknownEvent
    | RemoteSentAttestedEvent
    | CaseClosedEvent,
    Field(discriminator="event_type"),
]
