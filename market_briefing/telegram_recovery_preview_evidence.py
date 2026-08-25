from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from typing import Final, Protocol

from pydantic import TypeAdapter, ValidationError

from .json_types import JsonObject
from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_identities import (
    CaseId,
    OriginId,
    PartIndex,
    PayloadDigest,
    RecoveryContractError,
)
from .telegram_recovery_identity import CanonicalOriginIdentity, canonical_part
from .telegram_recovery_identity_inputs import PinnedObject

_REQUIRED_SCHEDULED: Final[frozenset[str]] = frozenset(
    (
        "final_briefing.json",
        "structured_briefing.json",
        "quality_review.json",
        "analyst_review.json",
        "telegram_send_manifest.json",
        "scheduled_job_run_manifest.json",
        "durable_output_manifest.json",
    )
)
_JSON_OBJECT = TypeAdapter(JsonObject)
_STRING_LIST = TypeAdapter(list[str])
_STRING_TUPLE = TypeAdapter(tuple[str, ...])


@dataclass(frozen=True, slots=True)
class RecoveryArtifact:
    object_name: str
    generation: str
    payload: bytes


class RecoveryEvidencePointReader(Protocol):
    def read_pins(
        self,
        case_id: CaseId,
        origin_id: OriginId,
    ) -> tuple[PinnedObject, ...]: ...

    def read_exact(self, object_name: str) -> RecoveryArtifact: ...


@dataclass(frozen=True, slots=True)
class VerifiedRecoveryEvidence:
    pins: tuple[PinnedObject, ...]
    artifacts: tuple[RecoveryArtifact, ...]
    identity: CanonicalOriginIdentity


def read_verified_evidence(
    envelope: TelegramRecoveryEnvelope,
    reader: RecoveryEvidencePointReader,
) -> VerifiedRecoveryEvidence | None:
    pins = tuple(
        sorted(
            reader.read_pins(envelope.case_id, envelope.origin.origin_id),
            key=lambda pin: pin.object_name,
        )
    )
    if len(pins) != 8 or len({pin.object_name for pin in pins}) != 8:
        return None
    artifacts = tuple(_read_pin(reader, pin) for pin in pins)
    try:
        scheduled = {
            value.object_name.rsplit("/", maxsplit=1)[-1]: value
            for value in artifacts
            if value.object_name.startswith("scheduled_outputs/")
        }
        if frozenset(scheduled) != _REQUIRED_SCHEDULED:
            return None
        prefixes = {
            value.object_name.rsplit("/", maxsplit=1)[0] for value in scheduled.values()
        }
        if len(prefixes) != 1:
            return None
        prefix = next(iter(prefixes))
        namespace = prefix.removeprefix("scheduled_outputs/")
        if (
            namespace == prefix
            or namespace.rsplit("/", maxsplit=1)[-1] != envelope.origin.execution_id
        ):
            return None
        idempotency_values = tuple(
            value
            for value in artifacts
            if not value.object_name.startswith("scheduled_outputs/")
        )
        if len(idempotency_values) != 1:
            return None
        idempotency = _JSON_OBJECT.validate_json(idempotency_values[0].payload)
        final = _JSON_OBJECT.validate_json(scheduled["final_briefing.json"].payload)
        telegram = _JSON_OBJECT.validate_json(
            scheduled["telegram_send_manifest.json"].payload
        )
        parts = tuple(
            part.strip().encode()
            for part in _STRING_LIST.validate_python(final.get("parts"))
        )
        payload_digests = tuple(
            PayloadDigest(hashlib.sha256(part).hexdigest()) for part in parts
        )
        expected_digests = tuple(str(part.payload_digest) for part in envelope.parts)
        if payload_digests != expected_digests:
            return None
        if not _metadata_matches(envelope, idempotency, telegram, payload_digests):
            return None
        run_dir = idempotency.get("run_dir")
        if not isinstance(run_dir, str) or not run_dir.strip():
            return None
        identity = CanonicalOriginIdentity(
            origin_id=envelope.origin.origin_id,
            execution_id=envelope.origin.execution_id,
            idempotency_key_digest=envelope.origin.idempotency_key_digest,
            target_fingerprint=envelope.origin.target_fingerprint,
            payload_digests=payload_digests,
            pinned_objects=pins,
            production_namespace=namespace,
            run_dir=run_dir,
        )
        if any(
            canonical_part(identity, PartIndex(index)).part_id != fact.part_id
            for index, fact in enumerate(envelope.parts, start=1)
        ):
            return None
    except (KeyError, OSError, ValidationError, RecoveryContractError):
        return None
    return VerifiedRecoveryEvidence(pins, artifacts, identity)


def evidence_is_still_current(
    case_id: CaseId,
    evidence: VerifiedRecoveryEvidence,
    reader: RecoveryEvidencePointReader,
) -> bool:
    try:
        pins = tuple(
            sorted(
                reader.read_pins(case_id, evidence.identity.origin_id),
                key=lambda pin: pin.object_name,
            )
        )
        artifacts = tuple(_read_pin(reader, pin) for pin in pins)
    except (KeyError, OSError, RecoveryContractError):
        return False
    return pins == evidence.pins and artifacts == evidence.artifacts


def _read_pin(
    reader: RecoveryEvidencePointReader, pin: PinnedObject
) -> RecoveryArtifact:
    observed = reader.read_exact(pin.object_name)
    digest = hashlib.sha256(observed.payload).hexdigest()
    if (
        observed.object_name != pin.object_name
        or observed.generation != pin.generation
        or not hmac.compare_digest(digest, pin.byte_sha256)
    ):
        raise RecoveryContractError("pinned_object_drift")
    return observed


def _metadata_matches(
    envelope: TelegramRecoveryEnvelope,
    idempotency: JsonObject,
    telegram: JsonObject,
    payload_digests: tuple[str, ...],
) -> bool:
    raw_digests = idempotency.get("origin_payload_digests")
    if raw_digests is None:
        raw_digests = payload_digests
    try:
        recorded_digests = _STRING_TUPLE.validate_python(raw_digests)
    except ValidationError:
        return False
    return (
        idempotency.get("schema_version") == "telegram_idempotency_record.v1"
        and idempotency.get("dispatch_status") == "partial_sent"
        and idempotency.get("original_send_started_at_utc")
        == envelope.origin.original_send_started_at_utc.isoformat()
        and recorded_digests == payload_digests
        and telegram.get("schema_version") == "telegram_send_manifest.v1"
        and telegram.get("dispatch_status") == "partial_sent"
        and telegram.get("idempotency_key") == idempotency.get("idempotency_key")
    )
