from __future__ import annotations

import hashlib
import hmac
from typing import final

from pydantic import ValidationError

from .telegram_recovery_coordinator_store import RecoveryCaseUpdate
from .telegram_recovery_events import (
    PartUnknownEvent,
    RecoveryEvent,
    RemoteSentAttestedEvent,
)
from .telegram_recovery_identities import (
    ActorRefDigest,
    EventId,
    EventSequence,
    ReconciliationId,
)
from .telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationControls,
    ReconciliationIntentRepository,
    ReconciliationResult,
    ReconciliationSources,
    ReconciliationStatus,
    proof_requires_unknown_event,
)
from .telegram_recovery_reconciliation_plan import (
    ReconciliationPlanError,
    rebuild_reconciliation_plan,
)
from .telegram_recovery_reducer import replay_recovery
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)
from .telegram_recovery_view import CaseState, PartStatus


@final
class TelegramRecoveryReconciliationService:
    """Atomically attest one positive remote Telegram message identity."""

    def __init__(
        self,
        sources: ReconciliationSources,
        intents: ReconciliationIntentRepository,
        controls: ReconciliationControls,
    ) -> None:
        self._sources = sources
        self._intents = intents
        self._controls = controls

    def confirm(self, request: ReconciliationConfirmRequest) -> ReconciliationResult:
        now = self._controls.clock()
        try:
            plan = rebuild_reconciliation_plan(
                self._sources,
                request.case_id,
                request.evidence_reference,
                now,
            )
        except ReconciliationPlanError:
            return _result(ReconciliationStatus.STALE)
        except (
            KeyError,
            OSError,
            ValidationError,
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
            RecoveryTransitionError,
        ):
            return _result(ReconciliationStatus.UNAVAILABLE)
        digest = hashlib.sha256(request.token.reveal().encode()).hexdigest()
        try:
            intent = self._intents.read(digest)
        except OSError:
            return _result(ReconciliationStatus.UNAVAILABLE)
        if intent is None:
            return _result(ReconciliationStatus.STALE)
        if not hmac.compare_digest(intent.actor_subject, request.actor_subject):
            return _result(ReconciliationStatus.REJECTED)
        if now >= intent.approval_expires_at or intent.binding != plan.binding:
            return _result(ReconciliationStatus.STALE)
        message_id = plan.response_evidence.evidence.telegram_message_id
        if message_id in plan.view.telegram_message_ids:
            return _result(ReconciliationStatus.REJECTED)
        sequence = int(plan.stored.envelope.logical_revision) + 1
        events: list[RecoveryEvent] = []
        if proof_requires_unknown_event(plan.binding.proof_kind):
            prepared = plan.view.prepared_attempt
            if prepared is None:
                return _result(ReconciliationStatus.STALE)
            events.append(
                PartUnknownEvent(
                    event_type="PART_UNKNOWN",
                    event_id=EventId(self._controls.event_id_factory()),
                    case_id=plan.binding.case_id,
                    origin_id=plan.binding.origin_id,
                    sequence=EventSequence(sequence),
                    occurred_at=now,
                    approval_id=prepared.approval_id,
                    lease_id=prepared.lease_id,
                    attempt_id=prepared.attempt_id,
                    part=prepared.part,
                    uncertainty_code="operator_remote_sent_proof",
                )
            )
            sequence += 1
        events.append(
            RemoteSentAttestedEvent(
                event_type="REMOTE_SENT_ATTESTED",
                event_id=EventId(self._controls.event_id_factory()),
                case_id=plan.binding.case_id,
                origin_id=plan.binding.origin_id,
                sequence=EventSequence(sequence),
                occurred_at=now,
                reconciliation_id=ReconciliationId(
                    self._controls.reconciliation_id_factory()
                ),
                attempt_id=plan.binding.attempt_id,
                part=plan.binding.part,
                actor_ref_digest=ActorRefDigest(
                    hashlib.sha256(request.actor_subject.encode()).hexdigest()
                ),
                telegram_message_id=message_id,
            )
        )
        try:
            stored = self._sources.store.compare_and_swap_events(
                RecoveryCaseUpdate(plan.stored, tuple(events))
            )
            view = replay_recovery(stored.envelope)
        except RecoveryStoreConflictError:
            return _result(ReconciliationStatus.STALE)
        except (
            ValidationError,
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
            RecoveryTransitionError,
        ):
            return _result(ReconciliationStatus.UNAVAILABLE)
        next_part = next(
            (
                part.part
                for part in view.parts
                if part.status is PartStatus.PROVEN_UNATTEMPTED
            ),
            None,
        )
        return ReconciliationResult(
            ReconciliationStatus.RECONCILED,
            view.state,
            next_part if view.state is CaseState.ACTION_REQUIRED else None,
        )


def _result(status: ReconciliationStatus) -> ReconciliationResult:
    return ReconciliationResult(status, None, None)
