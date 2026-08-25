from __future__ import annotations

import hmac
from typing import ClassVar, Final, NewType

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from .telegram_recovery_identities import (
    ExecutionId,
    IdempotencyKeyDigest,
    OriginId,
    PartId,
    PartIndex,
    PayloadDigest,
    RecoveryContractError,
    TargetFingerprint,
    TelegramMessageId,
)
from .telegram_recovery_identity_digest import (
    canonical_digest,
    target_digest,
    validate_execution,
)
from .telegram_recovery_identity_inputs import (
    OriginIdentityInput,
    PinnedObject,
)


RequestId = NewType("RequestId", str)
KnownSentDigest = NewType("KnownSentDigest", str)
ApprovalPlanDigest = NewType("ApprovalPlanDigest", str)

_MODEL_CONFIG: Final = ConfigDict(extra="forbid", frozen=True)
_DIGEST_PATTERN: Final = r"^[0-9a-f]{64}$"


class CanonicalOriginIdentity(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    origin_id: OriginId = Field(pattern=_DIGEST_PATTERN)
    execution_id: ExecutionId = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
    idempotency_key_digest: IdempotencyKeyDigest = Field(pattern=_DIGEST_PATTERN)
    target_fingerprint: TargetFingerprint = Field(pattern=_DIGEST_PATTERN)
    payload_digests: tuple[PayloadDigest, ...] = Field(min_length=1, max_length=4)
    pinned_objects: tuple[PinnedObject, ...] = Field(min_length=1)
    production_namespace: str
    run_dir: str


class CanonicalPartIdentity(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    part_id: PartId = Field(pattern=_DIGEST_PATTERN)
    part_index: PartIndex = Field(strict=True, ge=1, le=4)
    payload_digest: PayloadDigest = Field(pattern=_DIGEST_PATTERN)
    request_id: RequestId = Field(pattern=_DIGEST_PATTERN)


class KnownSentMessage(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    part_index: PartIndex = Field(strict=True, ge=1, le=4)
    telegram_message_id: TelegramMessageId = Field(strict=True, gt=0)


class ApprovalPlanInput(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    origin: CanonicalOriginIdentity
    part: CanonicalPartIdentity
    known_sent: tuple[KnownSentMessage, ...]

    @model_validator(mode="after")
    def reject_duplicate_sent_identities(self) -> ApprovalPlanInput:
        part_indexes = tuple(item.part_index for item in self.known_sent)
        message_ids = tuple(item.telegram_message_id for item in self.known_sent)
        if len(part_indexes) != len(set(part_indexes)) or len(message_ids) != len(
            set(message_ids)
        ):
            raise RecoveryContractError("duplicate_known_sent_identity")
        return self


class CanonicalApprovalPlan(BaseModel):
    model_config: ClassVar[ConfigDict] = _MODEL_CONFIG

    request_id: RequestId = Field(pattern=_DIGEST_PATTERN)
    known_sent_digest: KnownSentDigest = Field(pattern=_DIGEST_PATTERN)
    plan_digest: ApprovalPlanDigest = Field(pattern=_DIGEST_PATTERN)


def canonical_origin(value: OriginIdentityInput) -> CanonicalOriginIdentity:
    context = value.execution
    validate_execution(context)
    idempotency_key = value.original_idempotency_key.get_secret_value()
    if not idempotency_key:
        raise RecoveryContractError("original_idempotency_key_missing")
    payload_digests = value.payload_digests()
    target_fingerprint = TargetFingerprint(target_digest(value.target, payload_digests))
    idempotency_digest = IdempotencyKeyDigest(
        canonical_digest(
            {"kind": "telegram_idempotency_key.v1", "value": idempotency_key}
        )
    )
    pins = tuple(sorted(value.pinned_objects, key=lambda item: item.object_name))
    identity = CanonicalOriginIdentity(
        origin_id=OriginId("0" * 64),
        execution_id=ExecutionId(context.execution_id),
        idempotency_key_digest=idempotency_digest,
        target_fingerprint=target_fingerprint,
        payload_digests=payload_digests,
        pinned_objects=pins,
        production_namespace=context.production_namespace,
        run_dir=context.run_dir,
    )
    return CanonicalOriginIdentity.model_validate(
        identity.model_copy(update={"origin_id": OriginId(_origin_digest(identity))})
    )


def canonical_part(
    origin: CanonicalOriginIdentity, part_index: PartIndex
) -> CanonicalPartIdentity:
    _require_current_origin(origin)
    if (
        part_index is True
        or part_index is False
        or part_index < 1
        or part_index > len(origin.payload_digests)
    ):
        raise RecoveryContractError("part_index_invalid")
    payload_digest = origin.payload_digests[part_index - 1]
    part_id = PartId(
        canonical_digest(
            {
                "kind": "telegram_recovery_part.v1",
                "origin_id": origin.origin_id,
                "part_index": part_index,
                "part_count": len(origin.payload_digests),
                "payload_digest": payload_digest,
            }
        )
    )
    request_id = RequestId(
        canonical_digest(
            {
                "kind": "telegram_recovery_request.v1",
                "origin_id": origin.origin_id,
                "part_id": part_id,
                "target_fingerprint": origin.target_fingerprint,
            }
        )
    )
    return CanonicalPartIdentity(
        part_id=part_id,
        part_index=part_index,
        payload_digest=payload_digest,
        request_id=request_id,
    )


def canonical_approval_plan(value: ApprovalPlanInput) -> CanonicalApprovalPlan:
    expected_part = canonical_part(value.origin, value.part.part_index)
    if expected_part != value.part:
        raise RecoveryContractError("stale_part_identity")
    known_sent: list[JsonValue] = [
        {
            "part_index": int(item.part_index),
            "telegram_message_id": int(item.telegram_message_id),
        }
        for item in value.known_sent
    ]
    known_digest = KnownSentDigest(
        canonical_digest(
            {
                "kind": "telegram_known_sent.v1",
                "messages": known_sent,
            }
        )
    )
    plan_digest = ApprovalPlanDigest(
        canonical_digest(
            {
                "kind": "telegram_recovery_approval_plan.v1",
                "origin_id": value.origin.origin_id,
                "execution_id": value.origin.execution_id,
                "target_fingerprint": value.origin.target_fingerprint,
                "payload_digests": list(value.origin.payload_digests),
                "part_id": value.part.part_id,
                "part_index": value.part.part_index,
                "request_id": value.part.request_id,
                "known_sent_digest": known_digest,
            }
        )
    )
    return CanonicalApprovalPlan(
        request_id=value.part.request_id,
        known_sent_digest=known_digest,
        plan_digest=plan_digest,
    )


def target_fingerprints_match(
    left: TargetFingerprint, right: TargetFingerprint
) -> bool:
    return hmac.compare_digest(left, right)


def _origin_digest(origin: CanonicalOriginIdentity) -> str:
    objects: list[JsonValue] = [
        {
            "object_name": item.object_name,
            "generation": item.generation,
            "byte_sha256": item.byte_sha256,
        }
        for item in origin.pinned_objects
    ]
    return canonical_digest(
        {
            "kind": "telegram_recovery_origin.v1",
            "execution_id": origin.execution_id,
            "idempotency_key_digest": origin.idempotency_key_digest,
            "target_fingerprint": origin.target_fingerprint,
            "part_count": len(origin.payload_digests),
            "payload_digests": list(origin.payload_digests),
            "pinned_objects": objects,
        }
    )


def _require_current_origin(origin: CanonicalOriginIdentity) -> None:
    expected = _origin_digest(origin)
    if not hmac.compare_digest(origin.origin_id, expected):
        raise RecoveryContractError("stale_origin_identity")
