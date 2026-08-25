from __future__ import annotations

import hashlib
from threading import Lock
from typing import final

from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationToken
from market_briefing.telegram_recovery_coordinator_store import (
    RecoveryCaseUpdate,
    RecoveryCoordinatorStore,
)
from market_briefing.telegram_recovery_events import (
    CaseOpenedEvent,
    OriginPartRetryableFailure,
    OriginPartUnknown,
)
from market_briefing.telegram_recovery_identities import (
    CaseId,
    EventSequence,
    IdempotencyKeyDigest,
)
from market_briefing.telegram_recovery_reconciliation import (
    TelegramRecoveryReconciliationService,
)
from market_briefing.telegram_recovery_reconciliation_candidate import (
    TelegramRecoveryReconciliationCandidateService,
)
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationControls,
    ReconciliationIntent,
    ReconciliationPreview,
    ReconciliationPreviewRequest,
    ReconciliationResult,
    ReconciliationSources,
)
from market_briefing.telegram_recovery_reconciliation_preview import (
    TelegramRecoveryReconciliationPreviewService,
)
from market_briefing.telegram_recovery_store import (
    RecoveryOwnerIndex,
    StoredRecoveryCase,
    StoredRecoveryCatalog,
    StoredRecoveryEvent,
)
from tests.telegram_recovery_coordinator_store_support import UpdateAction
from tests.telegram_recovery_coordinator_support import CoordinatorRig


@final
class MemoryReconciliationIntentRepository:
    """Create-only in-memory intent repository shared across service restarts."""

    def __init__(self) -> None:
        self.values: dict[str, ReconciliationIntent] = {}
        self._lock = Lock()

    def create(self, intent: ReconciliationIntent) -> None:
        with self._lock:
            if intent.token_digest in self.values:
                raise OSError("reconciliation_intent_conflict")
            self.values[intent.token_digest] = intent

    def read(self, token_digest: str) -> ReconciliationIntent | None:
        with self._lock:
            return self.values.get(token_digest)


@final
class OriginUnknownCoordinatorStore:
    """Read-only transformed aggregate proving origin UNKNOWN is ineligible."""

    def __init__(self, delegate: RecoveryCoordinatorStore) -> None:
        self._delegate = delegate
        stored = delegate.read_case(delegate.read_catalog().catalog.cases[0].case_id)
        opened = CaseOpenedEvent.model_validate(stored.envelope.events[0])
        stopped = OriginPartRetryableFailure.model_validate(opened.outcomes[1])
        transformed = opened.model_copy(
            update={
                "outcomes": (
                    opened.outcomes[0],
                    OriginPartUnknown(
                        outcome_type="UNKNOWN",
                        part=stopped.part,
                        attempt_id=stopped.attempt_id,
                        uncertainty_code="prefeature_unknown",
                    ),
                    *opened.outcomes[2:],
                )
            }
        )
        envelope = stored.envelope.model_copy(update={"events": (transformed,)})
        self._stored = StoredRecoveryCase(envelope, stored.generation)

    def read_case(self, case_id: CaseId) -> StoredRecoveryCase:
        if case_id != self._stored.envelope.case_id:
            return self._delegate.read_case(case_id)
        return self._stored

    def read_catalog(self) -> StoredRecoveryCatalog:
        return self._delegate.read_catalog()

    def read_owner(
        self,
        idempotency_key_digest: IdempotencyKeyDigest,
    ) -> RecoveryOwnerIndex:
        return self._delegate.read_owner(idempotency_key_digest)

    def read_event(
        self, case_id: CaseId, sequence: EventSequence
    ) -> StoredRecoveryEvent:
        stored = self._delegate.read_event(case_id, sequence)
        if sequence != EventSequence(1):
            return stored
        return StoredRecoveryEvent(stored.object_key, self._stored.envelope.events[0])

    def compare_and_swap_events(self, update: RecoveryCaseUpdate) -> StoredRecoveryCase:
        return self._delegate.compare_and_swap_events(update)


@final
class ReconciliationRig:
    """Compose the Task 9 rig with deterministic Task 10 boundaries."""

    def __init__(self) -> None:
        self.coordinator = CoordinatorRig()
        self.intents = MemoryReconciliationIntentRepository()
        self._identity = 0
        self._lock = Lock()
        self.controls = ReconciliationControls(
            clock=self.coordinator.clock,
            token_factory=self._token,
            event_id_factory=self._event_id,
            reconciliation_id_factory=self._reconciliation_id,
        )

    def preview(self, actor: str = "actor-1") -> ReconciliationPreview | None:
        sources = self.sources()
        candidate = (
            TelegramRecoveryReconciliationCandidateService(sources)
            .read(
                self.coordinator.case_id,
                self.coordinator.clock(),
            )
            .candidate
        )
        if candidate is None:
            return None
        return TelegramRecoveryReconciliationPreviewService(
            sources, self.intents, self.controls
        ).preview(
            ReconciliationPreviewRequest(
                self.coordinator.case_id,
                actor,
                candidate.reference,
                self.coordinator.clock(),
            )
        )

    def confirm(
        self,
        token: RecoveryConfirmationToken,
        actor: str = "actor-1",
    ) -> ReconciliationResult:
        digest = hashlib.sha256(token.reveal().encode()).hexdigest()
        intent = self.intents.read(digest)
        if intent is None:
            raise AssertionError("fixture must have reconciliation intent")
        request = ReconciliationConfirmRequest.model_validate(
            {
                "case_id": self.coordinator.case_id,
                "actor_subject": actor,
                "token": token,
                "evidence_reference": intent.binding.evidence_reference,
            }
        )
        return TelegramRecoveryReconciliationService(
            self.sources(), self.intents, self.controls
        ).confirm(request)

    def sources(self) -> ReconciliationSources:
        return ReconciliationSources(
            self.coordinator.store,
            self.coordinator.artifacts,
            self.coordinator.audit,
            self.coordinator.response_evidence,
            self.coordinator.resolver,
        )

    def origin_unknown_sources(self) -> ReconciliationSources:
        return ReconciliationSources(
            OriginUnknownCoordinatorStore(self.coordinator.store),
            self.coordinator.artifacts,
            self.coordinator.audit,
            self.coordinator.response_evidence,
            self.coordinator.resolver,
        )

    def make_part_two_unknown(self) -> None:
        self.coordinator.transports.actions.append(
            TimeoutError("remote accepted then response lost")
        )
        _ = self.coordinator.coordinator().confirm(
            self.coordinator.request(self.coordinator.issue())
        )

    def make_part_two_prepared_with_call_started(self) -> None:
        self.coordinator.store.actions[3] = UpdateAction.OUTAGE
        self.coordinator.queue_response(202)
        _ = self.coordinator.coordinator().confirm(
            self.coordinator.request(self.coordinator.issue())
        )

    def make_part_two_evidenced(self) -> None:
        self.make_part_two_prepared_with_call_started()

    def make_final_part_unknown(self) -> None:
        self.coordinator.queue_response(202)
        _ = self.coordinator.coordinator().confirm(
            self.coordinator.request(self.coordinator.issue())
        )
        self.coordinator.store.actions[6] = UpdateAction.OUTAGE
        self.coordinator.queue_response(303)
        _ = self.coordinator.coordinator().confirm(
            self.coordinator.request(self.coordinator.issue())
        )

    def _next_identity(self, prefix: str) -> str:
        with self._lock:
            self._identity += 1
            return f"task10-{prefix}-{self._identity}"

    def _token(self) -> str:
        return self._next_identity("token")

    def _event_id(self) -> str:
        return self._next_identity("event")

    def _reconciliation_id(self) -> str:
        return self._next_identity("reconciliation")
