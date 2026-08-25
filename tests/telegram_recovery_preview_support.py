from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import replace
from datetime import timedelta
from typing import Final

from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationIntent
from market_briefing.telegram_recovery_envelope import TelegramRecoveryEnvelope
from market_briefing.telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
    OriginId,
    TargetFingerprint,
)
from market_briefing.telegram_recovery_identity_inputs import PinnedObject
from market_briefing.telegram_recovery_origin_builder import build_origin_envelope
from market_briefing.telegram_recovery_preview import RecoveryArtifact
from market_briefing.telegram_recovery_store import (
    InMemoryTelegramRecoveryStore,
    RecoveryOwnerIndex,
    StorageGeneration,
    StoredRecoveryCase,
    StoredRecoveryCatalog,
    StoredRecoveryEvent,
)
from tests.telegram_recovery_origin_support import CAPTURED_AT, origin_input

NOW: Final = CAPTURED_AT + timedelta(minutes=2)


class MemoryIntentRepository:
    """Mutable fake whose purpose is to record intent creation."""

    def __init__(self) -> None:
        self.values: dict[str, RecoveryConfirmationIntent] = {}
        self.create_calls: int = 0

    def create(self, intent: RecoveryConfirmationIntent) -> None:
        self.create_calls += 1
        self.values[intent.token_digest] = intent

    def read(self, token_digest: str) -> RecoveryConfirmationIntent | None:
        return self.values.get(token_digest)


class ExactArtifactReader:
    """Mutable point-reader with deterministic drift and list sentinels."""

    def __init__(self, values: tuple[RecoveryArtifact, ...]) -> None:
        self.values: dict[str, RecoveryArtifact] = {
            value.object_name: value for value in values
        }
        self.pins: tuple[PinnedObject, ...] = tuple(
            PinnedObject(
                object_name=value.object_name,
                generation=value.generation,
                byte_sha256=hashlib.sha256(value.payload).hexdigest(),
            )
            for value in values
        )
        self.read_counts: defaultdict[str, int] = defaultdict(int)
        self.mutate_on_read: tuple[str, int] | None = None
        self.outage_object: str | None = None
        self.list_calls: int = 0

    def read_pins(
        self,
        case_id: CaseId,
        origin_id: OriginId,
    ) -> tuple[PinnedObject, ...]:
        del case_id, origin_id
        return self.pins

    def read_exact(self, object_name: str) -> RecoveryArtifact:
        self.read_counts[object_name] += 1
        if self.outage_object == object_name:
            raise OSError("redacted artifact outage")
        value = self.values[object_name]
        if self.mutate_on_read == (object_name, self.read_counts[object_name]):
            return replace(value, generation=f"{value.generation}-drift")
        return value

    def list_blobs(self) -> tuple[str, ...]:
        self.list_calls += 1
        raise AssertionError("list_blobs must never be called")


class CatalogDriftStore:
    """Mutable wrapper that changes only the second catalog read."""

    def __init__(self, delegate: InMemoryTelegramRecoveryStore) -> None:
        self.delegate: InMemoryTelegramRecoveryStore = delegate
        self.catalog_reads: int = 0

    def read_catalog(self) -> StoredRecoveryCatalog:
        self.catalog_reads += 1
        stored = self.delegate.read_catalog()
        if self.catalog_reads == 2:
            return replace(stored, generation=StorageGeneration("catalog-stale"))
        return stored

    def create_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_catalog_generation: StorageGeneration,
    ) -> StoredRecoveryCase:
        return self.delegate.create_case(
            envelope,
            expected_catalog_generation=expected_catalog_generation,
        )

    def read_case(self, case_id: CaseId) -> StoredRecoveryCase:
        return self.delegate.read_case(case_id)

    def compare_and_swap_case(
        self,
        envelope: TelegramRecoveryEnvelope,
        *,
        expected_generation: StorageGeneration,
    ) -> StoredRecoveryCase:
        return self.delegate.compare_and_swap_case(
            envelope,
            expected_generation=expected_generation,
        )

    def read_owner(
        self,
        idempotency_key_digest: IdempotencyKeyDigest,
    ) -> RecoveryOwnerIndex:
        return self.delegate.read_owner(idempotency_key_digest)

    def read_event(
        self,
        case_id: CaseId,
        sequence: EventSequence,
    ) -> StoredRecoveryEvent:
        return self.delegate.read_event(case_id, sequence)


def preview_fixture() -> tuple[
    InMemoryTelegramRecoveryStore,
    ExactArtifactReader,
    CaseId,
    TargetFingerprint,
]:
    value = origin_input()
    envelope = build_origin_envelope(value)
    if envelope is None:
        raise AssertionError("fixture origin must be recoverable")
    store = InMemoryTelegramRecoveryStore(
        case_generations=(StorageGeneration("case-7"),),
        catalog_generations=(
            StorageGeneration("catalog-7"),
            StorageGeneration("catalog-42"),
        ),
    )
    _ = store.create_case(
        envelope,
        expected_catalog_generation=store.read_catalog().generation,
    )
    artifacts = tuple(
        RecoveryArtifact(item.object_name, item.generation, item.payload)
        for item in value.durable.pinned_objects
    ) + (
        RecoveryArtifact(
            value.idempotency.object_name,
            value.idempotency.generation,
            value.idempotency.payload,
        ),
    )
    return (
        store,
        ExactArtifactReader(artifacts),
        envelope.case_id,
        envelope.origin.target_fingerprint,
    )
