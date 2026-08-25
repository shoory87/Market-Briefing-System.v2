from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .durable_idempotency_models import DurableIdempotencyError
from .durable_output_models import DurableOutputResult
from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_evidence_gcs import (
    RecoveryEvidenceError,
    RecoveryPinDocumentWriter,
    build_pin_document,
)
from .telegram_recovery_identity_inputs import PinnedObject
from .telegram_recovery_origin_builder import (
    PostPersistenceOriginInput,
    build_origin_envelope,
)
from .telegram_recovery_origin_validation import final_origin_evidence_is_exact
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
    TelegramRecoveryStore,
)
from .telegram_sender_models import TelegramSendResult


@dataclass(frozen=True, slots=True)
class OriginExecution:
    execution_id: str
    k_service: str | None
    run_dir: Path


@dataclass(frozen=True, slots=True)
class PostPersistenceOriginCapture:
    telegram: TelegramSendResult
    recovery_store: TelegramRecoveryStore
    pin_documents: RecoveryPinDocumentWriter
    execution: OriginExecution
    now_utc: Callable[[], datetime]

    def __call__(self, durable: DurableOutputResult) -> None:
        _ = self.capture(durable)

    def capture(self, durable: DurableOutputResult) -> TelegramRecoveryEnvelope | None:
        original = self.telegram.origin_context
        idempotency_store = self.telegram.idempotency_store
        write = self.telegram.idempotency_write
        if original is None or idempotency_store is None or write is None:
            return None
        try:
            observed = idempotency_store.read_versioned(original.idempotency_key)
        except (DurableIdempotencyError, OSError):
            return None
        return capture_post_persistence_origin(
            PostPersistenceOriginInput(
                original=original,
                durable=durable,
                idempotency=observed,
                idempotency_write=write,
                execution_id=self.execution.execution_id,
                k_service=self.execution.k_service,
                run_dir=self.execution.run_dir,
                now_utc=self.now_utc(),
                durable_reader=durable.reader,
                idempotency_reader=idempotency_store,
            ),
            self.recovery_store,
            self.pin_documents,
        )


def capture_post_persistence_origin(
    value: PostPersistenceOriginInput,
    store: TelegramRecoveryStore,
    pin_documents: RecoveryPinDocumentWriter,
) -> TelegramRecoveryEnvelope | None:
    envelope = build_origin_envelope(value)
    write = value.idempotency_write
    if (
        envelope is None
        or write is None
        or not final_origin_evidence_is_exact(
            value.original,
            value.durable,
            value.idempotency,
            write,
            value.durable_reader,
            value.idempotency_reader,
        )
    ):
        return None
    pins = tuple(
        PinnedObject(
            object_name=evidence.object_name,
            generation=evidence.generation,
            byte_sha256=evidence.byte_sha256,
        )
        for evidence in value.durable.pinned_objects
    ) + (
        PinnedObject(
            object_name=value.idempotency.object_name,
            generation=value.idempotency.generation,
            byte_sha256=value.idempotency.byte_sha256,
        ),
    )
    try:
        pin_documents.create(
            build_pin_document(
                envelope.case_id,
                envelope.origin.origin_id,
                pins,
            )
        )
    except RecoveryEvidenceError:
        return None
    owner_missing = False
    try:
        _ = store.read_owner(envelope.origin.idempotency_key_digest)
    except RecoveryStoreNotFoundError:
        owner_missing = True
    except RecoveryStoreUnavailableError:
        return None
    if not owner_missing:
        return None
    case_missing = False
    try:
        _ = store.read_case(envelope.case_id)
    except RecoveryStoreNotFoundError:
        case_missing = True
    except RecoveryStoreUnavailableError:
        return None
    if not case_missing:
        return None
    for event in envelope.events:
        event_missing = False
        try:
            _ = store.read_event(envelope.case_id, event.sequence)
        except RecoveryStoreNotFoundError:
            event_missing = True
        except RecoveryStoreUnavailableError:
            return None
        if not event_missing:
            return None
    try:
        catalog = store.read_catalog()
        stored = store.create_case(
            envelope,
            expected_catalog_generation=catalog.generation,
        )
    except (
        RecoveryStoreConflictError,
        RecoveryStoreNotFoundError,
        RecoveryStoreUnavailableError,
    ):
        return None
    if stored.envelope != envelope or not stored.generation:
        return None
    return stored.envelope


__all__ = [
    "OriginExecution",
    "PostPersistenceOriginCapture",
    "PostPersistenceOriginInput",
    "RecoveryStoreConflictError",
    "RecoveryStoreNotFoundError",
    "RecoveryStoreUnavailableError",
    "capture_post_persistence_origin",
]
