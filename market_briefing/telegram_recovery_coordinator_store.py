from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .telegram_recovery_envelope import TelegramRecoveryEnvelope
from .telegram_recovery_events import RecoveryEvent
from .telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
)
from .telegram_recovery_reducer import (
    RecoverySnapshot,
    append_recovery_event,
    replay_recovery,
)
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_store import (
    RecoveryOwnerIndex,
    StoredRecoveryCase,
    StoredRecoveryCatalog,
    StoredRecoveryEvent,
)


@dataclass(frozen=True, slots=True)
class RecoveryCaseUpdate:
    current: StoredRecoveryCase
    events: tuple[RecoveryEvent, ...]


class RecoveryCoordinatorStore(Protocol):
    """Point-read cases and atomically CAS one or more authoritative events."""

    def read_case(self, case_id: CaseId) -> StoredRecoveryCase: ...

    def read_catalog(self) -> StoredRecoveryCatalog: ...

    def read_owner(
        self,
        idempotency_key_digest: IdempotencyKeyDigest,
    ) -> RecoveryOwnerIndex: ...

    def read_event(
        self,
        case_id: CaseId,
        sequence: EventSequence,
    ) -> StoredRecoveryEvent: ...

    def compare_and_swap_events(
        self,
        update: RecoveryCaseUpdate,
    ) -> StoredRecoveryCase: ...


def apply_recovery_events(update: RecoveryCaseUpdate) -> TelegramRecoveryEnvelope:
    if not update.events:
        raise RecoveryTransitionError("atomic_event_batch_empty")
    snapshot = RecoverySnapshot(
        update.current.envelope,
        replay_recovery(update.current.envelope),
    )
    for event in update.events:
        snapshot = append_recovery_event(snapshot, event)
    return snapshot.envelope
