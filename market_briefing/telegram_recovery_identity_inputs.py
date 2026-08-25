from __future__ import annotations

from typing_extensions import override
from dataclasses import dataclass
from functools import singledispatch
import hashlib
from typing import ClassVar, Final, Never, SupportsIndex, TypeAlias

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)

from .telegram_recovery_identities import PayloadDigest, RecoveryContractError


PayloadCandidate: TypeAlias = (
    bytes
    | bytearray
    | memoryview
    | str
    | int
    | None
    | tuple["PayloadCandidate", ...]
    | list["PayloadCandidate"]
)
PayloadCollection: TypeAlias = (
    tuple[PayloadCandidate, ...]
    | list[PayloadCandidate]
    | bytes
    | bytearray
    | memoryview
    | str
    | int
    | None
)

_INPUT_CONFIG: Final = ConfigDict(
    extra="forbid", frozen=True, hide_input_in_errors=True
)
_DIGEST_PATTERN: Final = r"^[0-9a-f]{64}$"


class PinnedObject(BaseModel):
    model_config: ClassVar[ConfigDict] = _INPUT_CONFIG

    object_name: str = Field(min_length=1, max_length=1024)
    generation: str = Field(min_length=1, max_length=256)
    byte_sha256: str = Field(pattern=_DIGEST_PATTERN)


class RequestOption(BaseModel):
    model_config: ClassVar[ConfigDict] = _INPUT_CONFIG

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    value: StrictStr | StrictInt | StrictBool


class ExecutionContext(BaseModel):
    model_config: ClassVar[ConfigDict] = _INPUT_CONFIG

    execution_id: str
    k_service: str | None = None
    production_namespace: str
    run_dir: str
    used_execution_ids: tuple[str, ...] = ()


class WireTarget(BaseModel):
    model_config: ClassVar[ConfigDict] = _INPUT_CONFIG

    bot_token: SecretStr = Field(repr=False)
    chat_id: SecretStr = Field(repr=False)
    message_thread_id: SecretStr | None = Field(default=None, repr=False)
    request_method: str = Field(min_length=1, max_length=16)
    request_options: tuple[RequestOption, ...]

    @model_validator(mode="after")
    def reject_duplicate_options(self) -> WireTarget:
        names = tuple(option.name for option in self.request_options)
        if len(names) != len(set(names)):
            raise RecoveryContractError("duplicate_request_option")
        return self


class OriginIdentityMetadata(BaseModel):
    model_config: ClassVar[ConfigDict] = _INPUT_CONFIG

    execution: ExecutionContext
    pinned_objects: tuple[PinnedObject, ...] = Field(min_length=1)
    original_idempotency_key: SecretStr = Field(repr=False)
    target: WireTarget

    @model_validator(mode="after")
    def reject_duplicate_object_names(self) -> OriginIdentityMetadata:
        names = tuple(item.object_name for item in self.pinned_objects)
        if len(names) != len(set(names)):
            raise RecoveryContractError("duplicate_pinned_object")
        return self


class _EphemeralPayload:
    __slots__: ClassVar[tuple[str, ...]] = ("__digest",)
    __digest: PayloadDigest

    def __init__(self, value: bytes) -> None:
        self.__digest = PayloadDigest(hashlib.sha256(value).hexdigest())

    @override
    def __repr__(self) -> str:
        return "EphemeralPayload(<redacted>)"

    @override
    def __setattr__(self, name: str, value: PayloadDigest) -> None:
        if hasattr(self, "_EphemeralPayload__digest"):
            raise RecoveryContractError("ephemeral_payload_frozen")
        object.__setattr__(self, name, value)

    def __deepcopy__(self, memo: dict[int, _EphemeralPayload]) -> _EphemeralPayload:
        return self

    @override
    def __reduce_ex__(self, protocol: SupportsIndex) -> Never:
        del protocol
        raise RecoveryContractError("ephemeral_payload_not_serializable")

    def digest(self) -> PayloadDigest:
        return self.__digest


@dataclass(frozen=True, slots=True, init=False)
class OriginIdentityInput:
    metadata: OriginIdentityMetadata
    _payloads: tuple[_EphemeralPayload, ...]

    def __init__(
        self, metadata: OriginIdentityMetadata, payloads: PayloadCollection
    ) -> None:
        object.__setattr__(self, "metadata", metadata)
        object.__setattr__(self, "_payloads", _parse_payloads(payloads))

    @property
    def execution(self) -> ExecutionContext:
        return self.metadata.execution

    @property
    def pinned_objects(self) -> tuple[PinnedObject, ...]:
        return self.metadata.pinned_objects

    @property
    def original_idempotency_key(self) -> SecretStr:
        return self.metadata.original_idempotency_key

    @property
    def target(self) -> WireTarget:
        return self.metadata.target

    def payload_digests(self) -> tuple[PayloadDigest, ...]:
        return tuple(payload.digest() for payload in self._payloads)

    @override
    def __repr__(self) -> str:
        return f"OriginIdentityInput(metadata={self.metadata!r}, payloads=<redacted>)"

    @override
    def __reduce_ex__(self, protocol: SupportsIndex) -> Never:
        del protocol
        raise RecoveryContractError("origin_identity_input_not_serializable")


def _parse_payloads(value: PayloadCollection) -> tuple[_EphemeralPayload, ...]:
    candidates = _payload_candidates(value)
    if not 1 <= len(candidates) <= 4:
        raise RecoveryContractError("payload_part_count_invalid")
    parsed: list[_EphemeralPayload] = []
    for candidate in candidates:
        payload = _payload_bytes(candidate)
        if not payload:
            raise RecoveryContractError("payload_empty")
        parsed.append(_EphemeralPayload(payload))
    return tuple(parsed)


@singledispatch
def _payload_candidates(value: PayloadCollection) -> tuple[PayloadCandidate, ...]:
    del value
    raise RecoveryContractError("payload_collection_invalid")


@_payload_candidates.register(tuple)
def _(value: tuple[PayloadCandidate, ...]) -> tuple[PayloadCandidate, ...]:
    return value


@_payload_candidates.register(list)
def _(value: list[PayloadCandidate]) -> tuple[PayloadCandidate, ...]:
    return tuple(value)


@singledispatch
def _payload_bytes(value: PayloadCandidate) -> bytes:
    del value
    raise RecoveryContractError("payload_type_invalid")


@_payload_bytes.register(bytes)
def _(value: bytes) -> bytes:
    return value
