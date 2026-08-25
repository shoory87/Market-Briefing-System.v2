from __future__ import annotations

from typing_extensions import override
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum, unique
import hashlib
import hmac
from secrets import token_urlsafe
from typing import ClassVar, Final, Literal, Protocol, TypeAlias

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from .telegram_recovery_identities import (
    CaseId,
    EventSequence,
    OriginId,
    TargetFingerprint,
    UtcDatetime,
)
from .telegram_recovery_identity import (
    ApprovalPlanDigest,
    KnownSentDigest,
    RequestId,
)
from .telegram_recovery_identity_inputs import PinnedObject
from .telegram_recovery_authority import current_part_index
from .telegram_recovery_origin import PartReference
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_store import StorageGeneration
from .telegram_recovery_view import PartStatus, RecoveryView


CONFIRMATION_TTL_SECONDS: Final = 120
_MODEL_CONFIG: Final = ConfigDict(extra="forbid", frozen=True)
_DIGEST_PATTERN: Final = r"^[0-9a-f]{64}$"
_ID_PATTERN: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"


@unique
class RecoveryConfirmationOperation(StrEnum):
    RECOVER_PART = "RECOVER_PART"


class RecoveryConfirmationBinding(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    operation_kind: RecoveryConfirmationOperation
    case_id: CaseId = Field(pattern=_ID_PATTERN)
    origin_id: OriginId = Field(pattern=_ID_PATTERN)
    logical_revision: EventSequence = Field(strict=True, ge=1)
    case_generation: StorageGeneration = Field(min_length=1, max_length=256)
    catalog_generation: StorageGeneration = Field(min_length=1, max_length=256)
    pinned_objects: tuple[PinnedObject, ...] = Field(min_length=1)
    target_fingerprint: TargetFingerprint = Field(pattern=_DIGEST_PATTERN)
    part: PartReference
    request_id: RequestId = Field(pattern=_DIGEST_PATTERN)
    known_sent_digest: KnownSentDigest = Field(pattern=_DIGEST_PATTERN)
    max_api_calls: Literal[1] = 1
    case_deadline: UtcDatetime
    plan_digest: ApprovalPlanDigest = Field(pattern=_DIGEST_PATTERN)

    @model_validator(mode="after")
    def reject_duplicate_pins(self) -> RecoveryConfirmationBinding:
        names = tuple(item.object_name for item in self.pinned_objects)
        if len(names) != len(set(names)):
            raise RecoveryConfirmationError("duplicate_pinned_object")
        return self


class RecoveryConfirmationIntent(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    token_digest: str = Field(pattern=_DIGEST_PATTERN)
    actor_subject: str = Field(min_length=1, max_length=256)
    binding: RecoveryConfirmationBinding
    issued_at: UtcDatetime
    approval_expires_at: UtcDatetime

    @model_validator(mode="after")
    def require_exact_expiry(self) -> RecoveryConfirmationIntent:
        if not self.actor_subject.strip():
            raise RecoveryConfirmationError("actor_subject_invalid")
        if self.issued_at >= self.binding.case_deadline:
            raise RecoveryConfirmationError("case_deadline_reached")
        expected = min(
            self.issued_at + timedelta(seconds=CONFIRMATION_TTL_SECONDS),
            self.binding.case_deadline,
        )
        if self.approval_expires_at != expected:
            raise RecoveryConfirmationError("approval_expiry_invalid")
        return self


class RecoveryConfirmationToken(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid", frozen=True, hide_input_in_errors=True
    )

    raw: SecretStr = Field(repr=False, min_length=1, max_length=512)

    def reveal(self) -> str:
        return self.raw.get_secret_value()


@dataclass(frozen=True, slots=True)
class RecoveryConfirmationError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


@dataclass(frozen=True, slots=True)
class LookupValid:
    status: Literal["LOOKUP_VALID"]
    intent: RecoveryConfirmationIntent

    @property
    def valid_intent(self) -> RecoveryConfirmationIntent:
        return self.intent


@dataclass(frozen=True, slots=True)
class LookupNotFound:
    status: Literal["NOT_FOUND"] = "NOT_FOUND"

    @property
    def valid_intent(self) -> None:
        return None


@dataclass(frozen=True, slots=True)
class LookupExpired:
    status: Literal["EXPIRED"] = "EXPIRED"

    @property
    def valid_intent(self) -> None:
        return None


@dataclass(frozen=True, slots=True)
class LookupActorMismatch:
    status: Literal["ACTOR_MISMATCH"] = "ACTOR_MISMATCH"

    @property
    def valid_intent(self) -> None:
        return None


@dataclass(frozen=True, slots=True)
class LookupStale:
    status: Literal["STALE"] = "STALE"

    @property
    def valid_intent(self) -> None:
        return None


RecoveryConfirmationLookup: TypeAlias = (
    LookupValid | LookupNotFound | LookupExpired | LookupActorMismatch | LookupStale
)


@dataclass(frozen=True, slots=True)
class RecoveryConfirmationIssue:
    binding: RecoveryConfirmationBinding
    actor_subject: str
    view: RecoveryView
    issued_at: datetime


@dataclass(frozen=True, slots=True)
class RecoveryConfirmationLookupRequest:
    actor_subject: str
    current_binding: RecoveryConfirmationBinding
    now: datetime


class RecoveryConfirmationIntentRepository(Protocol):
    def create(self, intent: RecoveryConfirmationIntent) -> None: ...

    def read(self, token_digest: str) -> RecoveryConfirmationIntent | None: ...


class RecoveryConfirmationStore:
    """Issue and retrieve lookup-only intents without recording consumption."""

    def __init__(
        self,
        repository: RecoveryConfirmationIntentRepository,
        *,
        token_factory: Callable[[], str] | None = None,
    ) -> None:
        self._repository: RecoveryConfirmationIntentRepository = repository
        self._token_factory: Callable[[], str] = token_factory or (
            lambda: token_urlsafe(32)
        )

    def issue(
        self,
        request: RecoveryConfirmationIssue,
    ) -> RecoveryConfirmationToken:
        _require_utc(request.issued_at)
        _require_actor_subject(request.actor_subject)
        _require_current_binding(request.binding, request.view)
        token = RecoveryConfirmationToken(raw=SecretStr(self._token_factory()))
        digest = hashlib.sha256(token.reveal().encode("utf-8")).hexdigest()
        intent = RecoveryConfirmationIntent(
            token_digest=digest,
            actor_subject=request.actor_subject,
            binding=request.binding,
            issued_at=request.issued_at,
            approval_expires_at=min(
                request.issued_at + timedelta(seconds=CONFIRMATION_TTL_SECONDS),
                request.binding.case_deadline,
            ),
        )
        self._repository.create(intent)
        return token

    def lookup(
        self,
        token: RecoveryConfirmationToken,
        request: RecoveryConfirmationLookupRequest,
    ) -> RecoveryConfirmationLookup:
        _require_utc(request.now)
        _require_actor_subject(request.actor_subject)
        digest = hashlib.sha256(token.reveal().encode("utf-8")).hexdigest()
        intent = self._repository.read(digest)
        if intent is None:
            return LookupNotFound()
        if not hmac.compare_digest(intent.actor_subject, request.actor_subject):
            return LookupActorMismatch()
        if request.now >= intent.approval_expires_at:
            return LookupExpired()
        if intent.binding != request.current_binding:
            return LookupStale()
        return LookupValid(status="LOOKUP_VALID", intent=intent)

    @override
    def __repr__(self) -> str:
        return "RecoveryConfirmationStore(lookup_only=True)"


def _require_current_binding(
    binding: RecoveryConfirmationBinding,
    view: RecoveryView,
) -> None:
    if (
        binding.case_id != view.facts.case_id
        or binding.origin_id != view.facts.origin.origin_id
        or binding.logical_revision != view.logical_revision
        or binding.target_fingerprint != view.facts.origin.target_fingerprint
        or binding.case_deadline != view.facts.origin.case_deadline
    ):
        raise RecoveryConfirmationError("binding_identity_mismatch")
    try:
        index = current_part_index(view, binding.part)
    except RecoveryTransitionError as exc:
        raise RecoveryConfirmationError("part_not_lowest_eligible") from exc
    eligible = {
        PartStatus.RETRYABLE_DEFINITE_FAILURE: True,
        PartStatus.PROVEN_UNATTEMPTED: True,
        PartStatus.SENT: False,
        PartStatus.TERMINAL_DEFINITE_FAILURE: False,
        PartStatus.UNKNOWN: False,
    }[view.parts[index].status]
    if not eligible:
        raise RecoveryConfirmationError("part_not_send_eligible")


def _require_actor_subject(subject: str) -> None:
    if not subject.strip() or len(subject) > 256:
        raise RecoveryConfirmationError("actor_subject_invalid")


def _require_utc(value: datetime) -> None:
    if value.utcoffset() != timedelta(0):
        raise RecoveryConfirmationError("datetime_must_be_utc")
