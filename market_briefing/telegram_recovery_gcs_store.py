from __future__ import annotations

import re
from typing import Final, Self

from pydantic import TypeAdapter, ValidationError

from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_events import RecoveryEvent
from .telegram_recovery_gcs_boundary import (
    RecoveryGcsConfigurationError,
    RecoveryGcsUploadRequest,
    download_blob,
    upload_blob,
    validate_bucket_name,
)
from .telegram_recovery_gcs_documents import (
    GoogleStorageClientAdapter,
    RecoveryGcsBucket,
    RecoveryGcsClient,
    RecoveryGcsDocumentCodec,
    RecoveryGcsObjectPaths,
)
from .telegram_recovery_identities import CaseId, EventSequence, IdempotencyKeyDigest
from .telegram_recovery_store import (
    RecoveryCaseCatalog,
    RecoveryCatalogCase,
    RecoveryEventObjectKey,
    RecoveryOwnerIndex,
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
    StorageGeneration,
    StoredRecoveryCase,
    StoredRecoveryCatalog,
    StoredRecoveryEvent,
    recovery_event_object_key,
)

_PREFIX: Final = "telegram_recovery/"
_PROJECT_PATTERN: Final = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")
_EVENT_ADAPTER: Final[TypeAdapter[RecoveryEvent]] = TypeAdapter(RecoveryEvent)
_PATHS: Final = RecoveryGcsObjectPaths()


def stage_recovery_event(
    bucket: RecoveryGcsBucket, event: RecoveryEvent
) -> RecoveryEvent:
    key = _PATHS.event(event.case_id, event.sequence)
    try:
        _ = upload_blob(
            bucket.blob(key),
            RecoveryGcsUploadRequest(
                _EVENT_ADAPTER.dump_json(event), 0, "event_create"
            ),
        )
        return event
    except RecoveryStoreConflictError:
        payload, _ = download_blob(bucket.blob(key), f"event:{key}", "read_event")
    try:
        staged = _EVENT_ADAPTER.validate_json(payload)
    except ValidationError:
        raise RecoveryStoreConflictError("event_create") from None
    if payload != _EVENT_ADAPTER.dump_json(staged):
        raise RecoveryStoreConflictError("event_create")
    if staged.model_copy(update={"occurred_at": event.occurred_at}) != event:
        raise RecoveryStoreConflictError("event_create")
    return staged


class GcsTelegramRecoveryStore:
    def __init__(
        self,
        client: RecoveryGcsClient,
        bucket_name: str,
        *,
        prefix: str = _PREFIX,
    ) -> None:
        validate_bucket_name(bucket_name)
        if prefix != _PREFIX:
            raise RecoveryGcsConfigurationError("prefix")
        self._bucket: RecoveryGcsBucket = client.bucket(bucket_name)

    @classmethod
    def from_default_credentials(
        cls,
        bucket_name: str,
        *,
        project_id: str,
        prefix: str = _PREFIX,
    ) -> Self:
        if _PROJECT_PATTERN.fullmatch(project_id) is None:
            raise RecoveryGcsConfigurationError("project")
        from google.cloud import storage

        client = GoogleStorageClientAdapter(storage.Client(project=project_id))
        return cls(client, bucket_name, prefix=prefix)

    def create_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_catalog_generation: StorageGeneration,
    ) -> StoredRecoveryCase:
        if int(envelope.logical_revision) != 1 or len(envelope.events) != 1:
            raise RecoveryStoreConflictError("case_initial_revision")
        catalog = self.read_catalog()
        if catalog.generation != expected_catalog_generation:
            raise RecoveryStoreConflictError("catalog_generation")
        case_is_absent = False
        try:
            _ = self.read_case(envelope.case_id)
        except RecoveryStoreNotFoundError:
            case_is_absent = True
        if not case_is_absent:
            raise RecoveryStoreConflictError("case_create")
        owner = RecoveryOwnerIndex(
            envelope.origin.idempotency_key_digest,
            envelope.case_id,
            envelope.origin.origin_id,
        )
        _ = self._upload(
            _PATHS.owner(owner.idempotency_key_digest),
            RecoveryGcsDocumentCodec.encode_owner(owner),
            expected_generation=0,
            conflict_resource="owner_create",
        )
        event = envelope.events[0]
        _ = self._upload(
            _PATHS.event(envelope.case_id, event.sequence),
            _EVENT_ADAPTER.dump_json(event),
            expected_generation=0,
            conflict_resource="event_create",
        )
        updated_catalog = RecoveryCaseCatalog(
            tuple(
                sorted(
                    (*catalog.catalog.cases, RecoveryCatalogCase(envelope.case_id)),
                    key=lambda item: str(item.case_id),
                )
            )
        )
        _ = self._upload(
            _PATHS.catalog(),
            RecoveryGcsDocumentCodec.encode_catalog(updated_catalog),
            expected_generation=expected_catalog_generation,
            conflict_resource="catalog_generation",
        )
        case_generation = self._upload(
            _PATHS.case(envelope.case_id),
            envelope.model_dump_json().encode(),
            expected_generation=0,
            conflict_resource="case_create",
        )
        return StoredRecoveryCase(envelope, case_generation)

    def read_case(self, case_id: CaseId) -> StoredRecoveryCase:
        payload, generation = self._download(
            _PATHS.case(case_id), f"case:{case_id}", "read_case"
        )
        try:
            envelope = TelegramRecoveryEnvelope.model_validate_json(payload)
        except ValidationError as exc:
            raise RecoveryStoreUnavailableError("read_case") from exc
        return StoredRecoveryCase(envelope, generation)

    def compare_and_swap_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_generation: StorageGeneration,
    ) -> StoredRecoveryCase:
        current = self.read_case(envelope.case_id)
        if current.generation != expected_generation:
            raise RecoveryStoreConflictError("case_generation")
        self._require_single_event_append(current.envelope, envelope)
        event = stage_recovery_event(self._bucket, envelope.events[-1])
        candidate = envelope.model_copy(
            update={"events": (*envelope.events[:-1], event)}
        )
        generation = self._upload(
            _PATHS.case(candidate.case_id),
            candidate.model_dump_json().encode(),
            expected_generation=expected_generation,
            conflict_resource="case_generation",
        )
        return StoredRecoveryCase(candidate, generation)

    def read_owner(
        self,
        idempotency_key_digest: IdempotencyKeyDigest,
    ) -> RecoveryOwnerIndex:
        payload, _ = self._download(
            _PATHS.owner(idempotency_key_digest),
            f"owner:{idempotency_key_digest}",
            "read_owner",
        )
        try:
            return RecoveryGcsDocumentCodec.decode_owner(payload)
        except ValidationError as exc:
            raise RecoveryStoreUnavailableError("read_owner") from exc

    def read_catalog(self) -> StoredRecoveryCatalog:
        payload, generation = self._download(
            _PATHS.catalog(), "catalog", "read_catalog"
        )
        try:
            catalog = RecoveryGcsDocumentCodec.decode_catalog(payload)
        except ValidationError as exc:
            raise RecoveryStoreUnavailableError("read_catalog") from exc
        return StoredRecoveryCatalog(catalog, generation)

    def read_event(
        self,
        case_id: CaseId,
        sequence: EventSequence,
    ) -> StoredRecoveryEvent:
        relative_key = recovery_event_object_key(case_id, sequence)
        event_key = _PATHS.event(case_id, sequence)
        stored_case = self.read_case(case_id)
        index = int(sequence) - 1
        if index < 0 or index >= len(stored_case.envelope.events):
            raise RecoveryStoreNotFoundError(f"event:{relative_key}")
        payload, _ = self._download(event_key, f"event:{relative_key}", "read_event")
        try:
            event = _EVENT_ADAPTER.validate_json(payload)
        except ValidationError as exc:
            raise RecoveryStoreUnavailableError("read_event") from exc
        if event != stored_case.envelope.events[index]:
            raise RecoveryStoreUnavailableError("read_event")
        return StoredRecoveryEvent(RecoveryEventObjectKey(relative_key), event)

    def _download(
        self, key: str, missing_resource: str, operation: str
    ) -> tuple[bytes, StorageGeneration]:
        return download_blob(self._bucket.blob(key), missing_resource, operation)

    def _upload(
        self,
        key: str,
        payload: bytes,
        *,
        expected_generation: int | str,
        conflict_resource: str,
    ) -> StorageGeneration:
        request = RecoveryGcsUploadRequest(
            payload,
            expected_generation,
            conflict_resource,
        )
        return upload_blob(self._bucket.blob(key), request)

    @staticmethod
    def _require_single_event_append(
        current: TelegramRecoveryEnvelope,
        candidate: TelegramRecoveryEnvelope,
    ) -> None:
        if (
            candidate.schema_version != current.schema_version
            or candidate.origin != current.origin
            or candidate.parts != current.parts
        ):
            raise RecoveryStoreConflictError("case_immutable_facts")
        if (
            int(candidate.logical_revision) != int(current.logical_revision) + 1
            or len(candidate.events) != len(current.events) + 1
            or candidate.events[:-1] != current.events
        ):
            raise RecoveryStoreConflictError("case_logical_revision")
