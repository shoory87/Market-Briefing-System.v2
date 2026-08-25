from __future__ import annotations

from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum, unique
from threading import Lock
from typing import Protocol

from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_events import RecoveryEvent
from .telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
    OriginId,
)
from .telegram_recovery_store_errors import (
    RecoveryStoreConflictError as RecoveryStoreConflictError,
    RecoveryStoreNotFoundError as RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError as RecoveryStoreUnavailableError,
)
from .telegram_recovery_store_keys import (
    RecoveryEventObjectKey as RecoveryEventObjectKey,
    StorageGeneration as StorageGeneration,
    recovery_event_object_key as recovery_event_object_key,
)


@dataclass(frozen=True, slots=True)
class RecoveryOwnerIndex:
    idempotency_key_digest: IdempotencyKeyDigest
    case_id: CaseId
    origin_id: OriginId


@dataclass(frozen=True, slots=True)
class RecoveryCatalogCase:
    case_id: CaseId


@dataclass(frozen=True, slots=True)
class RecoveryCaseCatalog:
    cases: tuple[RecoveryCatalogCase, ...]


@dataclass(frozen=True, slots=True)
class StoredRecoveryCatalog:
    catalog: RecoveryCaseCatalog
    generation: StorageGeneration


@dataclass(frozen=True, slots=True)
class StoredRecoveryCase:
    envelope: TelegramRecoveryEnvelope
    generation: StorageGeneration


@dataclass(frozen=True, slots=True)
class StoredRecoveryEvent:
    object_key: RecoveryEventObjectKey
    event: RecoveryEvent


@unique
class RecoveryStoreOperation(StrEnum):
    CREATE_CASE = "create_case"
    READ_CASE = "read_case"
    COMPARE_AND_SWAP_CASE = "compare_and_swap_case"
    READ_OWNER = "read_owner"
    READ_CATALOG = "read_catalog"
    READ_EVENT = "read_event"


class TelegramRecoveryStore(Protocol):
    def create_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_catalog_generation: StorageGeneration,
    ) -> StoredRecoveryCase: ...

    def read_case(self, case_id: CaseId) -> StoredRecoveryCase: ...

    def compare_and_swap_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_generation: StorageGeneration,
    ) -> StoredRecoveryCase: ...

    def read_owner(
        self,
        idempotency_key_digest: IdempotencyKeyDigest,
    ) -> RecoveryOwnerIndex: ...

    def read_catalog(self) -> StoredRecoveryCatalog: ...

    def read_event(
        self,
        case_id: CaseId,
        sequence: EventSequence,
    ) -> StoredRecoveryEvent: ...


class InMemoryTelegramRecoveryStore:
    """Mutable deterministic fake for exercising atomic storage CAS behavior."""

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
        initial_generation = self._catalog_generations.popleft()
        self._catalog: StoredRecoveryCatalog = StoredRecoveryCatalog(
            RecoveryCaseCatalog(()), initial_generation
        )
        self._cases: dict[CaseId, StoredRecoveryCase] = {}
        self._owners: dict[IdempotencyKeyDigest, RecoveryOwnerIndex] = {}
        self._events: dict[RecoveryEventObjectKey, StoredRecoveryEvent] = {}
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
            owner_digest = envelope.origin.idempotency_key_digest
            if expected_catalog_generation != self._catalog.generation:
                raise RecoveryStoreConflictError("catalog_generation")
            if envelope.case_id in self._cases:
                raise RecoveryStoreConflictError("case_create")
            if owner_digest in self._owners:
                raise RecoveryStoreConflictError("owner_create")
            if int(envelope.logical_revision) != 1 or len(envelope.events) != 1:
                raise RecoveryStoreConflictError("case_initial_revision")
            event = envelope.events[0]
            event_key = recovery_event_object_key(envelope.case_id, event.sequence)
            if event_key in self._events:
                raise RecoveryStoreConflictError("event_create")
            self._require_generation(self._case_generations, "case_generation")
            self._require_generation(self._catalog_generations, "catalog_generation")
            stored = StoredRecoveryCase(envelope, self._case_generations.popleft())
            owner = RecoveryOwnerIndex(
                owner_digest,
                envelope.case_id,
                envelope.origin.origin_id,
            )
            event_object = StoredRecoveryEvent(event_key, event)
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
            self._cases[envelope.case_id] = stored
            self._owners[owner_digest] = owner
            self._events[event_key] = event_object
            self._catalog = StoredRecoveryCatalog(
                catalog,
                self._catalog_generations.popleft(),
            )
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
            if expected_generation != current.generation:
                raise RecoveryStoreConflictError("case_generation")
            self._require_single_event_append(current.envelope, envelope)
            event = envelope.events[-1]
            event_key = recovery_event_object_key(envelope.case_id, event.sequence)
            if event_key in self._events:
                raise RecoveryStoreConflictError("event_create")
            self._require_generation(self._case_generations, "case_generation")
            stored = StoredRecoveryCase(envelope, self._case_generations.popleft())
            self._cases[envelope.case_id] = stored
            self._events[event_key] = StoredRecoveryEvent(event_key, event)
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
            event_key = recovery_event_object_key(case_id, sequence)
            event = self._events.get(event_key)
            if event is None:
                raise RecoveryStoreNotFoundError(f"event:{event_key}")
            return event

    def inject_outage(self, operation: RecoveryStoreOperation) -> None:
        with self._lock:
            self._outages.add(operation)

    def _require_available(self, operation: RecoveryStoreOperation) -> None:
        if operation in self._outages:
            self._outages.remove(operation)
            raise RecoveryStoreUnavailableError(operation.value)

    @staticmethod
    def _require_generation(
        generations: deque[StorageGeneration],
        resource: str,
    ) -> None:
        if not generations:
            raise RecoveryStoreUnavailableError(resource)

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
