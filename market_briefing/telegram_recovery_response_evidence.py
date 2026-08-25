from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import ClassVar, Final, Protocol

from pydantic import BaseModel, ConfigDict, Field
from typing_extensions import override

from .telegram_recovery_identities import (
    AttemptId,
    CaseId,
    OriginId,
    PayloadDigest,
    TargetFingerprint,
    TelegramMessageId,
    UtcDatetime,
)
from .telegram_recovery_origin import PartReference
from .telegram_recovery_store import StorageGeneration

_CONFIG: Final = ConfigDict(extra="forbid", frozen=True)
_ID: Final = r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$"
_DIGEST: Final = r"^[0-9a-f]{64}$"


class TransportResponseEvidenceIdentity(BaseModel):
    model_config: ClassVar[ConfigDict] = _CONFIG

    case_id: CaseId = Field(pattern=_ID)
    attempt_id: AttemptId = Field(pattern=_ID)
    part: PartReference


class TransportResponseEvidence(BaseModel):
    """Redacted immutable proof derived only from a successful transport response."""

    model_config: ClassVar[ConfigDict] = _CONFIG

    schema_version: str = Field(default="telegram_transport_response_evidence.v1")
    identity: TransportResponseEvidenceIdentity
    telegram_message_id: TelegramMessageId = Field(strict=True, gt=0)
    target_fingerprint: TargetFingerprint = Field(pattern=_DIGEST)
    payload_digest: PayloadDigest = Field(pattern=_DIGEST)
    options_digest: str = Field(pattern=_DIGEST)
    origin_id: OriginId = Field(pattern=_ID)
    pinned_objects_digest: str = Field(pattern=_DIGEST)
    prepared_case_generation: StorageGeneration = Field(min_length=1, max_length=256)
    created_at: UtcDatetime


class TransportResponseEvidenceReference(BaseModel):
    model_config: ClassVar[ConfigDict] = _CONFIG

    identity: TransportResponseEvidenceIdentity
    byte_sha256: str = Field(pattern=_DIGEST)
    generation: StorageGeneration = Field(min_length=1, max_length=256)


@dataclass(frozen=True, slots=True)
class StoredTransportResponseEvidence:
    evidence: TransportResponseEvidence
    reference: TransportResponseEvidenceReference


@dataclass(frozen=True, slots=True)
class TransportResponseEvidenceConflictError(OSError):
    identity: TransportResponseEvidenceIdentity

    @override
    def __str__(self) -> str:
        return "transport_response_evidence_conflict"


@dataclass(frozen=True, slots=True)
class TransportResponseEvidenceUnavailableError(OSError):
    operation: str

    @override
    def __str__(self) -> str:
        return f"transport_response_evidence_{self.operation}_unavailable"


@dataclass(frozen=True, slots=True)
class TransportResponseEvidenceIntegrityError(OSError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


class TransportResponseEvidenceStore(Protocol):
    def create(
        self, evidence: TransportResponseEvidence
    ) -> StoredTransportResponseEvidence: ...

    def read(
        self, identity: TransportResponseEvidenceIdentity
    ) -> StoredTransportResponseEvidence | None: ...


def encode_transport_response_evidence(evidence: TransportResponseEvidence) -> bytes:
    return evidence.model_dump_json().encode("utf-8")


def stored_transport_response_evidence(
    evidence: TransportResponseEvidence,
    generation: StorageGeneration,
) -> StoredTransportResponseEvidence:
    payload = encode_transport_response_evidence(evidence)
    return StoredTransportResponseEvidence(
        evidence,
        TransportResponseEvidenceReference(
            identity=evidence.identity,
            byte_sha256=hashlib.sha256(payload).hexdigest(),
            generation=generation,
        ),
    )


def evidence_matches_reference(
    stored: StoredTransportResponseEvidence,
    reference: TransportResponseEvidenceReference,
) -> bool:
    return (
        stored.reference.identity == reference.identity
        and hmac.compare_digest(
            stored.reference.byte_sha256,
            reference.byte_sha256,
        )
        and hmac.compare_digest(stored.reference.generation, reference.generation)
    )


def recovery_options_digest(request_method: str, options_json: str) -> str:
    canonical = json.dumps(
        {"request_method": request_method, "request_options": json.loads(options_json)},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()
    return hashlib.sha256(canonical).hexdigest()


def pinned_objects_digest(pins_json: str) -> str:
    return hashlib.sha256(pins_json.encode()).hexdigest()
