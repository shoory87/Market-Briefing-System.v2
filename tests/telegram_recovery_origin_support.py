from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

from pydantic import SecretStr

from market_briefing.durable_idempotency import (
    VersionedIdempotencyRecord,
    record_digest,
    serialize_record,
)
from market_briefing.durable_idempotency_receipt import IdempotencyWriteReceipt
from market_briefing.durable_output_models import (
    DurableOutputResult,
    ObjectWriteReceipt,
    StoredObjectEvidence,
)
from market_briefing.json_types import JsonObject
from market_briefing.telegram_recovery_evidence_gcs import (
    RecoveryEvidenceError,
    RecoveryPinDocument,
)
from market_briefing.telegram_recovery_identities import CaseId
from market_briefing.telegram_recovery_memory_store import InMemoryOriginRecoveryStore
from market_briefing.telegram_recovery_origin_builder import PostPersistenceOriginInput
from market_briefing.telegram_recovery_store import StorageGeneration
from market_briefing.telegram_sender_delivery import origin_binding_record
from market_briefing.telegram_sender_models import (
    OriginalPartCertainty,
    OriginalPartEvidence,
    OriginalSendContext,
)
from tests.durable_idempotency_receipt_cases import MutableVersionedIdempotencyStore
from tests.test_durable_outputs import MutableEvidenceReader, ReadFailure

START: Final = datetime(2026, 8, 23, 9, 0, tzinfo=UTC)
CAPTURED_AT: Final = START + timedelta(minutes=2)


class InMemoryPinDocumentWriter:
    """Mutable create-only fake for Task 6 pin-document persistence."""

    def __init__(self) -> None:
        self.documents: dict[CaseId, RecoveryPinDocument] = {}
        self.create_calls: int = 0

    def create(self, document: RecoveryPinDocument) -> None:
        self.create_calls += 1
        if document.case_id in self.documents:
            raise RecoveryEvidenceError("pin_document_exists")
        self.documents[document.case_id] = document


def pin_writer() -> InMemoryPinDocumentWriter:
    return InMemoryPinDocumentWriter()


def recovery_store() -> InMemoryOriginRecoveryStore:
    return InMemoryOriginRecoveryStore(
        case_generations=tuple(
            StorageGeneration(value) for value in ("case-7", "case-42", "case-9001")
        ),
        catalog_generations=tuple(
            StorageGeneration(value)
            for value in ("catalog-7", "catalog-42", "catalog-9001")
        ),
    )


def origin_input(
    *,
    now_utc: datetime = CAPTURED_AT,
    started_at: datetime = START,
) -> PostPersistenceOriginInput:
    original = OriginalSendContext(
        started_at_utc=started_at,
        idempotency_key="closing:2026-08-23:immutable-key",
        payloads=(b"part one", b"part two", b"part three"),
        bot_token=SecretStr("bot-token"),
        chat_id=SecretStr("chat-id"),
        message_thread_id=SecretStr("thread-7"),
        outcomes=(
            OriginalPartEvidence(
                part_index=1,
                certainty=OriginalPartCertainty.SENT,
                telegram_message_id=101,
            ),
            OriginalPartEvidence(
                part_index=2,
                certainty=OriginalPartCertainty.RETRYABLE_DEFINITE_FAILURE,
                retry_after_seconds=60,
            ),
            OriginalPartEvidence(
                part_index=3,
                certainty=OriginalPartCertainty.PROVEN_UNATTEMPTED,
            ),
        ),
    )
    durable = _durable_result()
    record = _idempotency_record(original)
    payload = serialize_record(record)
    write = IdempotencyWriteReceipt(
        object_name="telegram_idempotency/closing.json",
        generation="idempotency-generation-7",
        payload=payload,
        byte_sha256=hashlib.sha256(payload).hexdigest(),
        record_digest=record_digest(record),
        record=record,
    )
    observed = VersionedIdempotencyRecord(
        object_name=write.object_name,
        generation=write.generation,
        payload=write.payload,
        byte_sha256=write.byte_sha256,
        record_digest=write.record_digest,
        record=record,
    )
    events: list[str] = []
    durable_reader = MutableEvidenceReader(durable.pinned_objects, events)
    idempotency_reader = MutableVersionedIdempotencyStore(
        original.idempotency_key,
        observed,
        events,
    )
    return PostPersistenceOriginInput(
        original=original,
        durable=replace(durable, reader=durable_reader),
        idempotency=observed,
        idempotency_write=write,
        execution_id="execution-1",
        k_service="market-briefing-job",
        run_dir=Path("outputs/2026-08-23/closing_briefing"),
        now_utc=now_utc,
        durable_reader=durable_reader,
        idempotency_reader=idempotency_reader,
    )


@dataclass(frozen=True, slots=True)
class ConsistencyScenario:
    mutate_after_first: tuple[str, ...] = ()
    mutate_during_second: tuple[int, str] | None = None
    durable_failure: tuple[int, ReadFailure] | None = None
    mutate_idempotency_after_first: bool = False
    idempotency_outage_on_second: bool = False


def consistency_input(
    scenario: ConsistencyScenario | None = None,
) -> tuple[
    PostPersistenceOriginInput,
    MutableEvidenceReader,
    MutableVersionedIdempotencyStore,
    list[str],
]:
    if scenario is None:
        scenario = ConsistencyScenario()
    base = origin_input()
    events: list[str] = []
    durable_reader = MutableEvidenceReader(base.durable.pinned_objects, events)
    durable_reader.mutate_after_first.update(scenario.mutate_after_first)
    durable_reader.mutate_during_second = scenario.mutate_during_second
    durable_reader.failure_during_second = scenario.durable_failure
    first_durable = durable_reader.collect_first_reads()
    idempotency_reader = MutableVersionedIdempotencyStore(
        base.original.idempotency_key,
        base.idempotency,
        events,
    )
    idempotency_reader.mutate_after_first = scenario.mutate_idempotency_after_first
    idempotency_reader.outage_on_second = scenario.idempotency_outage_on_second
    first_idempotency = idempotency_reader.read_versioned(base.original.idempotency_key)
    value = PostPersistenceOriginInput(
        original=base.original,
        durable=replace(
            base.durable,
            pinned_objects=first_durable,
            reader=durable_reader,
        ),
        idempotency=first_idempotency,
        idempotency_write=base.idempotency_write,
        execution_id=base.execution_id,
        k_service=base.k_service,
        run_dir=base.run_dir,
        now_utc=base.now_utc,
        durable_reader=durable_reader,
        idempotency_reader=idempotency_reader,
    )
    return (
        value,
        durable_reader,
        idempotency_reader,
        events,
    )


def _durable_result() -> DurableOutputResult:
    names = (
        "final_briefing.json",
        "structured_briefing.json",
        "quality_review.json",
        "analyst_review.json",
        "telegram_send_manifest.json",
        "scheduled_job_run_manifest.json",
        "durable_output_manifest.json",
    )
    writes: list[ObjectWriteReceipt] = []
    reads: list[StoredObjectEvidence] = []
    payload_by_name = {
        "final_briefing.json": b'{"parts":["part one","part two","part three"]}\n',
        "telegram_send_manifest.json": (
            b'{"schema_version":"telegram_send_manifest.v1",'
            b'"dispatch_status":"partial_sent",'
            b'"idempotency_key":"closing:2026-08-23:immutable-key"}\n'
        ),
    }
    for index, name in enumerate(names, start=1):
        payload = payload_by_name.get(name, f'{{"artifact":"{name}"}}\n'.encode())
        object_name = (
            f"scheduled_outputs/2026-08-23/closing_briefing/execution-1/{name}"
        )
        digest = hashlib.sha256(payload).hexdigest()
        writes.append(
            ObjectWriteReceipt(name, object_name, f"opaque-{index}", payload, digest)
        )
        reads.append(
            StoredObjectEvidence(name, object_name, f"opaque-{index}", payload, digest)
        )
    return DurableOutputResult(
        store_name="gcs",
        manifest_path=Path("outputs/durable_output_manifest.json"),
        manifest={
            "schema_version": "durable_output_manifest.v1",
            "namespace": "2026-08-23/closing_briefing/execution-1",
            "store": "gcs",
            "status": "completed",
            "file_count": len(names),
            "files": [],
            "errors": [],
        },
        uploaded_objects=tuple(writes),
        pinned_objects=tuple(reads),
        evidence_verified=True,
    )


def _idempotency_record(original: OriginalSendContext) -> JsonObject:
    record: JsonObject = {
        "schema_version": "telegram_idempotency_record.v1",
        "idempotency_key": original.idempotency_key,
        "dispatch_status": "partial_sent",
        "briefing_type": "closing_briefing",
        "as_of_kst": "2026-08-23 16:10",
        "run_dir": "outputs/2026-08-23/closing_briefing",
        "manifest_path": "outputs/2026-08-23/closing_briefing/telegram_send_manifest.json",
        "api_call_performed": True,
        "attempt_count": 3,
    }
    record.update(origin_binding_record(original))
    return record
