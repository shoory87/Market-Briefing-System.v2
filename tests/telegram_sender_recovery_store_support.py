from __future__ import annotations

from typing import final

from typing_extensions import override

from market_briefing.telegram_recovery_envelope import TelegramRecoveryEnvelope
from market_briefing.telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
)
from market_briefing.telegram_recovery_memory_store import InMemoryOriginRecoveryStore
from market_briefing.telegram_recovery_store import (
    RecoveryOwnerIndex,
    StorageGeneration,
    StoredRecoveryCase,
    StoredRecoveryCatalog,
    StoredRecoveryEvent,
)


@final
class OrderedRecoveryStore(InMemoryOriginRecoveryStore):
    def __init__(self, events: list[str]) -> None:
        super().__init__(
            case_generations=(StorageGeneration("case-7"),),
            catalog_generations=(
                StorageGeneration("catalog-7"),
                StorageGeneration("catalog-42"),
            ),
        )
        self._operation_events: list[str] = events

    @override
    def create_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_catalog_generation: StorageGeneration,
    ) -> StoredRecoveryCase:
        self._operation_events.append("recovery:create")
        return super().create_case(
            envelope,
            expected_catalog_generation=expected_catalog_generation,
        )

    @override
    def read_case(self, case_id: CaseId) -> StoredRecoveryCase:
        self._operation_events.append("recovery:case")
        return super().read_case(case_id)

    @override
    def read_owner(
        self,
        idempotency_key_digest: IdempotencyKeyDigest,
    ) -> RecoveryOwnerIndex:
        self._operation_events.append("recovery:owner")
        return super().read_owner(idempotency_key_digest)

    @override
    def read_catalog(self) -> StoredRecoveryCatalog:
        self._operation_events.append("recovery:catalog")
        return super().read_catalog()

    @override
    def read_event(
        self,
        case_id: CaseId,
        sequence: EventSequence,
    ) -> StoredRecoveryEvent:
        self._operation_events.append("recovery:event")
        return super().read_event(case_id, sequence)
