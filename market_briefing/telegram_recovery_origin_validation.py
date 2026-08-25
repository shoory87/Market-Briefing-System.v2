from __future__ import annotations

import hashlib
import hmac
import urllib.error
from typing import Final

from pydantic import TypeAdapter, ValidationError

from .durable_idempotency_models import (
    DurableIdempotencyError,
    DurableIdempotencyStore,
    VersionedIdempotencyRecord,
    record_digest,
    serialize_record,
)
from .durable_idempotency_receipt import IdempotencyWriteReceipt
from .durable_output_models import (
    DurableObjectEvidenceReader,
    DurableOutputResult,
    ObjectWriteReceipt,
    StoredObjectEvidence,
)
from .errors import MarketBriefingError
from .json_types import JsonObject
from .telegram_sender_delivery import origin_binding_record
from .telegram_sender_models import OriginalPartCertainty, OriginalSendContext

_REQUIRED_ARTIFACTS: Final = frozenset(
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


def origin_evidence_is_exact(
    original: OriginalSendContext,
    durable: DurableOutputResult,
    idempotency: VersionedIdempotencyRecord,
    idempotency_write: IdempotencyWriteReceipt,
) -> bool:
    return (
        _original_is_recoverable(original)
        and _durable_is_exact(durable)
        and _idempotency_is_exact(original, idempotency, idempotency_write)
        and _artifact_identity_matches(original, durable)
    )


def final_origin_evidence_is_exact(
    original: OriginalSendContext,
    durable: DurableOutputResult,
    idempotency: VersionedIdempotencyRecord,
    idempotency_write: IdempotencyWriteReceipt,
    durable_reader: DurableObjectEvidenceReader | None,
    idempotency_reader: DurableIdempotencyStore | None,
) -> bool:
    if (
        durable_reader is None
        or idempotency_reader is None
        or not origin_evidence_is_exact(
            original,
            durable,
            idempotency,
            idempotency_write,
        )
    ):
        return False
    first_reads = _unique_reads(durable.pinned_objects)
    writes = _unique_writes(durable.uploaded_objects)
    if first_reads is None or writes is None:
        return False
    expected = tuple(first_reads[name] for name in sorted(_REQUIRED_ARTIFACTS))
    try:
        final_objects = tuple(
            durable_reader.read_object_evidence(value.relative_path)
            for value in expected
        )
        final_idempotency = idempotency_reader.read_versioned(original.idempotency_key)
    except (MarketBriefingError, OSError, TimeoutError, urllib.error.URLError):
        return False
    return (
        final_objects == expected
        and final_idempotency == idempotency
        and all(
            _stored_matches(writes[value.relative_path], value)
            for value in final_objects
        )
        and _idempotency_is_exact(original, final_idempotency, idempotency_write)
    )


def _original_is_recoverable(original: OriginalSendContext) -> bool:
    if (
        original.started_at_utc.tzinfo is None
        or original.started_at_utc.utcoffset() is None
        or not original.idempotency_key
        or not 2 <= len(original.payloads) <= 4
        or len(original.payloads) != len(original.outcomes)
        or any(not payload for payload in original.payloads)
    ):
        return False
    stopped = False
    sent_count = 0
    seen_ids: set[int] = set()
    for expected_index, outcome in enumerate(original.outcomes, start=1):
        if outcome.part_index != expected_index:
            return False
        action = {
            OriginalPartCertainty.SENT: "sent",
            OriginalPartCertainty.RETRYABLE_DEFINITE_FAILURE: "retryable",
            OriginalPartCertainty.PROVEN_UNATTEMPTED: "unattempted",
            OriginalPartCertainty.TERMINAL_DEFINITE_FAILURE: None,
            OriginalPartCertainty.UNKNOWN: None,
        }[outcome.certainty]
        if action is None:
            return False
        if action == "sent":
            message_id = outcome.telegram_message_id
            if stopped or message_id is None or message_id <= 0:
                return False
            if message_id in seen_ids:
                return False
            seen_ids.add(message_id)
            sent_count += 1
            continue
        if action == "retryable":
            delay = outcome.retry_after_seconds
            if stopped or sent_count == 0 or delay is None:
                return False
            if not 1 <= delay <= 86_400:
                return False
            stopped = True
            continue
        if not stopped or outcome.telegram_message_id is not None:
            return False
    return stopped


def _durable_is_exact(durable: DurableOutputResult) -> bool:
    if (
        not durable.evidence_verified
        or durable.manifest.get("schema_version") != "durable_output_manifest.v1"
        or durable.manifest.get("status") != "completed"
        or not durable.uploaded_objects
        or len(durable.uploaded_objects) != len(durable.pinned_objects)
    ):
        return False
    writes = _unique_writes(durable.uploaded_objects)
    reads = _unique_reads(durable.pinned_objects)
    if writes is None or reads is None or set(writes) != set(reads):
        return False
    if not _REQUIRED_ARTIFACTS.issubset(writes):
        return False
    return all(_stored_matches(writes[name], reads[name]) for name in writes)


def _unique_writes(
    values: tuple[ObjectWriteReceipt, ...],
) -> dict[str, ObjectWriteReceipt] | None:
    mapped = {value.relative_path: value for value in values}
    return mapped if len(mapped) == len(values) else None


def _unique_reads(
    values: tuple[StoredObjectEvidence, ...],
) -> dict[str, StoredObjectEvidence] | None:
    mapped = {value.relative_path: value for value in values}
    return mapped if len(mapped) == len(values) else None


def _stored_matches(write: ObjectWriteReceipt, read: StoredObjectEvidence) -> bool:
    write_hash = hashlib.sha256(write.payload).hexdigest()
    read_hash = hashlib.sha256(read.payload).hexdigest()
    return (
        bool(
            write.object_name
            and write.generation
            and read.object_name
            and read.generation
        )
        and write.relative_path == read.relative_path
        and write.object_name == read.object_name
        and write.generation == read.generation
        and write.payload == read.payload
        and hmac.compare_digest(write.byte_sha256, write_hash)
        and hmac.compare_digest(read.byte_sha256, read_hash)
        and hmac.compare_digest(write.byte_sha256, read.byte_sha256)
    )


def _idempotency_is_exact(
    original: OriginalSendContext,
    observed: VersionedIdempotencyRecord,
    write: IdempotencyWriteReceipt,
) -> bool:
    if not observed.object_name or not observed.generation:
        return False
    try:
        observed_record = _JSON_OBJECT.validate_json(observed.payload)
        written_record = _JSON_OBJECT.validate_json(write.payload)
    except ValidationError:
        return False
    observed_hash = hashlib.sha256(observed.payload).hexdigest()
    written_hash = hashlib.sha256(write.payload).hexdigest()
    exact_receipt = (
        observed.object_name == write.object_name
        and observed.generation == write.generation
        and observed.payload == write.payload
        and observed.record == write.record
        and observed_record == observed.record
        and written_record == write.record
        and hmac.compare_digest(observed.byte_sha256, observed_hash)
        and hmac.compare_digest(write.byte_sha256, written_hash)
        and hmac.compare_digest(observed.byte_sha256, write.byte_sha256)
        and observed.record_digest == write.record_digest
        and observed.record_digest == record_digest(observed_record)
        and write.record_digest == record_digest(written_record)
    )
    if not exact_receipt:
        return False
    try:
        canonical = serialize_record(observed_record)
    except DurableIdempotencyError:
        return False
    binding = origin_binding_record(original)
    return (
        canonical == observed.payload
        and observed_record.get("schema_version") == "telegram_idempotency_record.v1"
        and observed_record.get("idempotency_key") == original.idempotency_key
        and observed_record.get("dispatch_status") == "partial_sent"
        and observed_record.get("attempt_count") == len(original.outcomes)
        and all(
            observed_record.get(name) == expected for name, expected in binding.items()
        )
    )


def _artifact_identity_matches(
    original: OriginalSendContext,
    durable: DurableOutputResult,
) -> bool:
    reads = _unique_reads(durable.pinned_objects)
    if reads is None:
        return False
    try:
        final = _JSON_OBJECT.validate_json(reads["final_briefing.json"].payload)
        telegram = _JSON_OBJECT.validate_json(
            reads["telegram_send_manifest.json"].payload
        )
        parts = _STRING_LIST.validate_python(final.get("parts"))
    except (KeyError, ValidationError):
        return False
    return (
        tuple(part.strip().encode() for part in parts) == original.payloads
        and telegram.get("schema_version") == "telegram_send_manifest.v1"
        and telegram.get("dispatch_status") == "partial_sent"
        and telegram.get("idempotency_key") == original.idempotency_key
    )
