from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from threading import Lock

from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_events import CaseClosedEvent, CaseOpenedEvent
from .telegram_recovery_identities import CaseId, EventSequence, IdempotencyKeyDigest
from .telegram_recovery_store import (
    RecoveryCaseCatalog,
    RecoveryCatalogCase,
    RecoveryOwnerIndex,
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreOperation,
    RecoveryStoreUnavailableError,
    StorageGeneration,
    StoredRecoveryCase,
    StoredRecoveryCatalog,
    StoredRecoveryEvent,
    recovery_event_object_key,
)


@dataclass(frozen=True, slots=True)
class OriginStoreCounts:
    cases: int
    owners: int
    events: int
    catalog_cases: int


class InMemoryOriginRecoveryStore:
    """Atomic mutable fake for post-persistence origin creation."""

    def __init__(
        self,
        *,
        case_generations: Iterable[StorageGeneration],
        catalog_generations: Iterable[StorageGeneration],
    ) -> None:
        self._case_generations: deque[StorageGeneration] = deque(case_generations)
        self._catalog_generations: deque[StorageGeneration] = deque(catalog_generations)
        if not self._catalog_generations:
            raise RecoveryStoreUnavailableError("catalog_generation")
        self._catalog: StoredRecoveryCatalog = StoredRecoveryCatalog(
            RecoveryCaseCatalog(()),
            self._catalog_generations.popleft(),
        )
        self._cases: dict[CaseId, StoredRecoveryCase] = {}
        self._owners: dict[IdempotencyKeyDigest, RecoveryOwnerIndex] = {}
        self._events: dict[str, StoredRecoveryEvent] = {}
        self._outages: set[RecoveryStoreOperation] = set()
        self._lock: Lock = Lock()

    def create_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_catalog_generation: StorageGeneration,
    ) -> StoredRecoveryCase:
        with self._lock:
            self._require_available(RecoveryStoreOperation.CREATE_CASE)
            _require_initial_envelope(envelope)
            owner_digest = envelope.origin.idempotency_key_digest
            if expected_catalog_generation != self._catalog.generation:
                raise RecoveryStoreConflictError("catalog_generation")
            if envelope.case_id in self._cases:
                raise RecoveryStoreConflictError("case_create")
            if owner_digest in self._owners:
                raise RecoveryStoreConflictError("owner_create")
            if not self._case_generations or not self._catalog_generations:
                raise RecoveryStoreUnavailableError("origin_create_generation")
            event_objects: list[tuple[str, StoredRecoveryEvent]] = []
            for event in envelope.events:
                key = str(recovery_event_object_key(envelope.case_id, event.sequence))
                if key in self._events:
                    raise RecoveryStoreConflictError("event_create")
                event_objects.append(
                    (
                        key,
                        StoredRecoveryEvent(
                            recovery_event_object_key(envelope.case_id, event.sequence),
                            event,
                        ),
                    )
                )
            stored = StoredRecoveryCase(envelope, self._case_generations.popleft())
            owner = RecoveryOwnerIndex(
                owner_digest,
                envelope.case_id,
                envelope.origin.origin_id,
            )
            catalog = RecoveryCaseCatalog(
                tuple(
                    sorted(
                        (
                            *self._catalog.catalog.cases,
                            RecoveryCatalogCase(envelope.case_id),
                        ),
                        key=lambda item: str(item.case_id),
                    )
                )
            )
            next_catalog = StoredRecoveryCatalog(
                catalog,
                self._catalog_generations.popleft(),
            )
            self._cases[envelope.case_id] = stored
            self._owners[owner_digest] = owner
            self._events.update(event_objects)
            self._catalog = next_catalog
            return stored

    def read_case(self, case_id: CaseId) -> StoredRecoveryCase:
        with self._lock:
            self._require_available(RecoveryStoreOperation.READ_CASE)
            stored = self._cases.get(case_id)
            if stored is None:
                raise RecoveryStoreNotFoundError(f"case:{case_id}")
            return stored

    def compare_and_swap_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_generation: StorageGeneration,
    ) -> StoredRecoveryCase:
        with self._lock:
            self._require_available(RecoveryStoreOperation.COMPARE_AND_SWAP_CASE)
            current = self._cases.get(envelope.case_id)
            if current is None:
                raise RecoveryStoreNotFoundError(f"case:{envelope.case_id}")
            if current.generation != expected_generation:
                raise RecoveryStoreConflictError("case_generation")
            if (
                envelope.origin != current.envelope.origin
                or envelope.parts != current.envelope.parts
                or len(envelope.events) != len(current.envelope.events) + 1
                or envelope.events[:-1] != current.envelope.events
                or int(envelope.logical_revision)
                != int(current.envelope.logical_revision) + 1
            ):
                raise RecoveryStoreConflictError("case_logical_revision")
            if not self._case_generations:
                raise RecoveryStoreUnavailableError("case_generation")
            event = envelope.events[-1]
            key = str(recovery_event_object_key(envelope.case_id, event.sequence))
            if key in self._events:
                raise RecoveryStoreConflictError("event_create")
            stored = StoredRecoveryCase(envelope, self._case_generations.popleft())
            self._cases[envelope.case_id] = stored
            self._events[key] = StoredRecoveryEvent(
                recovery_event_object_key(envelope.case_id, event.sequence),
                event,
            )
            return stored

    def read_owner(
        self,
        idempotency_key_digest: IdempotencyKeyDigest,
    ) -> RecoveryOwnerIndex:
        with self._lock:
            self._require_available(RecoveryStoreOperation.READ_OWNER)
            owner = self._owners.get(idempotency_key_digest)
            if owner is None:
                raise RecoveryStoreNotFoundError(f"owner:{idempotency_key_digest}")
            return owner

    def read_catalog(self) -> StoredRecoveryCatalog:
        with self._lock:
            self._require_available(RecoveryStoreOperation.READ_CATALOG)
            return self._catalog

    def read_event(
        self,
        case_id: CaseId,
        sequence: EventSequence,
    ) -> StoredRecoveryEvent:
        with self._lock:
            self._require_available(RecoveryStoreOperation.READ_EVENT)
            key = str(recovery_event_object_key(case_id, sequence))
            event = self._events.get(key)
            if event is None:
                raise RecoveryStoreNotFoundError(f"event:{key}")
            return event

    def inject_outage(self, operation: RecoveryStoreOperation) -> None:
        with self._lock:
            self._outages.add(operation)

    def resource_counts(self) -> OriginStoreCounts:
        with self._lock:
            return OriginStoreCounts(
                cases=len(self._cases),
                owners=len(self._owners),
                events=len(self._events),
                catalog_cases=len(self._catalog.catalog.cases),
            )

    def _require_available(self, operation: RecoveryStoreOperation) -> None:
        if operation in self._outages:
            self._outages.remove(operation)
            raise RecoveryStoreUnavailableError(operation.value)


def _require_initial_envelope(envelope: TelegramRecoveryEnvelope) -> None:
    events = envelope.events
    single_open = len(events) == 1 and isinstance(events[0], CaseOpenedEvent)
    closed_open = (
        len(events) == 2
        and isinstance(events[0], CaseOpenedEvent)
        and isinstance(events[1], CaseClosedEvent)
    )
    if not single_open and not closed_open:
        raise RecoveryStoreConflictError("case_initial_events")
    if int(envelope.logical_revision) != len(events):
        raise RecoveryStoreConflictError("case_initial_revision")
