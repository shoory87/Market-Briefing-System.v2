from __future__ import annotations

from enum import StrEnum, unique
from threading import Barrier, Lock

from market_briefing.telegram_recovery_coordinator_store import (
    RecoveryCaseUpdate,
    apply_recovery_events,
)
from market_briefing.telegram_recovery_envelope import TelegramRecoveryEnvelope
from market_briefing.telegram_recovery_events import RecoveryEvent
from market_briefing.telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
)
from market_briefing.telegram_recovery_store import (
    InMemoryTelegramRecoveryStore,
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


@unique
class UpdateAction(StrEnum):
    COMMIT = "commit"
    OUTAGE = "outage"
    CONFLICT = "conflict"
    CRASH = "crash"


class InjectedStoreCrash(BaseException):
    """Test-only crash at the aggregate CAS boundary."""


class AtomicMemoryCoordinatorStore:
    """Mutable test store whose event batches linearize under one lock."""

    def __init__(
        self,
        delegate: InMemoryTelegramRecoveryStore,
        case_id: CaseId,
    ) -> None:
        stored = delegate.read_case(case_id)
        self._case: StoredRecoveryCase = stored
        self._catalog: StoredRecoveryCatalog = delegate.read_catalog()
        self._owner: RecoveryOwnerIndex = delegate.read_owner(
            stored.envelope.origin.idempotency_key_digest
        )
        self._events: dict[EventSequence, StoredRecoveryEvent] = {
            event.sequence: delegate.read_event(case_id, event.sequence)
            for event in stored.envelope.events
        }
        self._lock: Lock = Lock()
        self._generation_index: int = 100
        self.update_calls: int = 0
        self.batches: list[tuple[RecoveryEvent, ...]] = []
        self.actions: dict[int, UpdateAction] = {}
        self.update_barrier: Barrier | None = None

    def create_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_catalog_generation: StorageGeneration,
    ) -> StoredRecoveryCase:
        del envelope, expected_catalog_generation
        raise RecoveryStoreConflictError("case_exists")

    def read_case(self, case_id: CaseId) -> StoredRecoveryCase:
        with self._lock:
            if case_id != self._case.envelope.case_id:
                raise RecoveryStoreNotFoundError(f"case:{case_id}")
            return self._case

    def read_catalog(self) -> StoredRecoveryCatalog:
        with self._lock:
            return self._catalog

    def read_owner(
        self,
        idempotency_key_digest: IdempotencyKeyDigest,
    ) -> RecoveryOwnerIndex:
        with self._lock:
            if idempotency_key_digest != self._owner.idempotency_key_digest:
                raise RecoveryStoreNotFoundError(f"owner:{idempotency_key_digest}")
            return self._owner

    def read_event(
        self,
        case_id: CaseId,
        sequence: EventSequence,
    ) -> StoredRecoveryEvent:
        with self._lock:
            if case_id != self._case.envelope.case_id:
                raise RecoveryStoreNotFoundError(f"event:{case_id}:{sequence}")
            event = self._events.get(sequence)
            if event is None:
                raise RecoveryStoreNotFoundError(f"event:{case_id}:{sequence}")
            return event

    def compare_and_swap_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_generation: StorageGeneration,
    ) -> StoredRecoveryCase:
        current = self.read_case(envelope.case_id)
        if current.generation != expected_generation:
            raise RecoveryStoreConflictError("case_generation")
        appended = envelope.events[len(current.envelope.events) :]
        if envelope.events[: len(current.envelope.events)] != current.envelope.events:
            raise RecoveryStoreConflictError("case_history")
        return self.compare_and_swap_events(RecoveryCaseUpdate(current, appended))

    def compare_and_swap_events(
        self,
        update: RecoveryCaseUpdate,
    ) -> StoredRecoveryCase:
        barrier = self.update_barrier
        if barrier is not None:
            _ = barrier.wait(timeout=2)
        with self._lock:
            self.update_calls += 1
            action = self.actions.get(self.update_calls, UpdateAction.COMMIT)
            self._require_update_available(action)
            if update.current != self._case:
                raise RecoveryStoreConflictError("case_generation")
            envelope = apply_recovery_events(update)
            self._generation_index += 1
            self._case = StoredRecoveryCase(
                envelope,
                StorageGeneration(f"case-{self._generation_index}"),
            )
            for event in update.events:
                key = recovery_event_object_key(envelope.case_id, event.sequence)
                self._events[event.sequence] = StoredRecoveryEvent(
                    RecoveryEventObjectKey(key),
                    event,
                )
            self.batches.append(update.events)
            return self._case

    def corrupt_authoritative_event(self, sequence: EventSequence) -> None:
        with self._lock:
            stored = self._events[sequence]
            self._events[sequence] = StoredRecoveryEvent(
                RecoveryEventObjectKey("corrupt/event.json"),
                stored.event,
            )

    def force_generation_drift(self) -> None:
        with self._lock:
            self._replace_generation()

    def replace_envelope(self, envelope: TelegramRecoveryEnvelope) -> None:
        with self._lock:
            self._generation_index += 1
            self._case = StoredRecoveryCase(
                envelope,
                StorageGeneration(f"case-{self._generation_index}"),
            )

    def _require_update_available(self, action: UpdateAction) -> None:
        effect = {
            UpdateAction.COMMIT: "commit",
            UpdateAction.OUTAGE: "outage",
            UpdateAction.CONFLICT: "conflict",
            UpdateAction.CRASH: "crash",
        }[action]
        if effect == "commit":
            return
        if effect == "outage":
            raise RecoveryStoreUnavailableError("atomic_case_update")
        if effect == "conflict":
            self._replace_generation()
            raise RecoveryStoreConflictError("case_generation")
        raise InjectedStoreCrash

    def _replace_generation(self) -> None:
        self._generation_index += 1
        self._case = StoredRecoveryCase(
            self._case.envelope,
            StorageGeneration(f"case-{self._generation_index}"),
        )
