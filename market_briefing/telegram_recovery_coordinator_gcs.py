from __future__ import annotations

from typing import final

from .telegram_recovery_coordinator_store import (
    RecoveryCaseUpdate,
    apply_recovery_events,
)
from .telegram_recovery_gcs_boundary import (
    RecoveryGcsUploadRequest,
    upload_blob,
)
from .telegram_recovery_gcs_documents import (
    RecoveryGcsClient,
    RecoveryGcsObjectPaths,
)
from .telegram_recovery_gcs_store import (
    GcsTelegramRecoveryStore,
    stage_recovery_event,
)
from .telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
)
from .telegram_recovery_store import (
    RecoveryOwnerIndex,
    RecoveryStoreConflictError,
    StoredRecoveryCase,
    StoredRecoveryCatalog,
    StoredRecoveryEvent,
)


@final
class GcsRecoveryCoordinatorStore:
    """Commit a typed multi-event transition through one aggregate GCS CAS."""

    def __init__(
        self,
        client: RecoveryGcsClient,
        bucket_name: str,
        *,
        prefix: str,
    ) -> None:
        self._delegate = GcsTelegramRecoveryStore(
            client,
            bucket_name,
            prefix=prefix,
        )
        self._bucket = client.bucket(bucket_name)

    def read_case(self, case_id: CaseId) -> StoredRecoveryCase:
        return self._delegate.read_case(case_id)

    def read_catalog(self) -> StoredRecoveryCatalog:
        return self._delegate.read_catalog()

    def read_owner(
        self,
        idempotency_key_digest: IdempotencyKeyDigest,
    ) -> RecoveryOwnerIndex:
        return self._delegate.read_owner(idempotency_key_digest)

    def read_event(
        self,
        case_id: CaseId,
        sequence: EventSequence,
    ) -> StoredRecoveryEvent:
        return self._delegate.read_event(case_id, sequence)

    def compare_and_swap_events(
        self,
        update: RecoveryCaseUpdate,
    ) -> StoredRecoveryCase:
        current = self.read_case(update.current.envelope.case_id)
        if current != update.current:
            raise RecoveryStoreConflictError("case_generation")
        events = tuple(
            stage_recovery_event(self._bucket, event) for event in update.events
        )
        candidate = apply_recovery_events(RecoveryCaseUpdate(current, events))
        generation = upload_blob(
            self._bucket.blob(RecoveryGcsObjectPaths.case(candidate.case_id)),
            RecoveryGcsUploadRequest(
                candidate.model_dump_json().encode("utf-8"),
                current.generation,
                "case_generation",
            ),
        )
        return StoredRecoveryCase(candidate, generation)
