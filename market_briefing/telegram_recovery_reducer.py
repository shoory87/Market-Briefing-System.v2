from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Generic, Protocol, Self, TypeVar

from .telegram_recovery_event_dispatch import dispatch_recovery_event
from .telegram_recovery_events import RecoveryEvent
from .telegram_recovery_identities import CaseId, EventSequence
from .telegram_recovery_origin import RecoveryOrigin, RecoveryPartFact
from .telegram_recovery_projection import derive_case_state
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_view import CaseState, RecoveryFacts, RecoveryView


RecoveryEnvelopeUpdateValue = tuple[RecoveryEvent, ...] | EventSequence


class RecoveryEnvelope(Protocol):
    @property
    def case_id(self) -> CaseId: ...

    @property
    def origin(self) -> RecoveryOrigin: ...

    @property
    def parts(self) -> tuple[RecoveryPartFact, ...]: ...

    @property
    def events(self) -> tuple[RecoveryEvent, ...]: ...

    @property
    def logical_revision(self) -> EventSequence: ...

    def model_copy(
        self,
        *,
        update: Mapping[str, RecoveryEnvelopeUpdateValue] | None = None,
        deep: bool = False,
    ) -> Self: ...


EnvelopeT = TypeVar("EnvelopeT", bound=RecoveryEnvelope)


@dataclass(frozen=True, slots=True)
class RecoverySnapshot(Generic[EnvelopeT]):
    envelope: EnvelopeT
    view: RecoveryView


def transition_recovery(
    facts: RecoveryFacts,
    view: RecoveryView | None,
    event: RecoveryEvent,
) -> RecoveryView:
    _validate_event_header(facts, view, event)
    updated = dispatch_recovery_event(event, facts, view)
    recorded = replace(
        updated,
        logical_revision=event.sequence,
        last_occurred_at=event.occurred_at,
        event_ids=updated.event_ids | {event.event_id},
    )
    return replace(recorded, state=derive_case_state(recorded))


def replay_recovery(envelope: RecoveryEnvelope) -> RecoveryView:
    if int(envelope.logical_revision) != len(envelope.events):
        raise RecoveryTransitionError("logical_revision_mismatch")
    facts = RecoveryFacts(envelope.case_id, envelope.origin, envelope.parts)
    view: RecoveryView | None = None
    for event in envelope.events:
        view = transition_recovery(facts, view, event)
    return _require_opened(view)


def append_recovery_event(
    snapshot: RecoverySnapshot[EnvelopeT],
    event: RecoveryEvent,
) -> RecoverySnapshot[EnvelopeT]:
    envelope = snapshot.envelope
    facts = RecoveryFacts(envelope.case_id, envelope.origin, envelope.parts)
    if int(envelope.logical_revision) != len(envelope.events):
        raise RecoveryTransitionError("logical_revision_mismatch")
    if snapshot.view.logical_revision != envelope.logical_revision:
        raise RecoveryTransitionError("stale_runtime_view")
    if snapshot.view.facts != facts:
        raise RecoveryTransitionError("runtime_facts_mismatch")
    next_view = transition_recovery(facts, snapshot.view, event)
    next_envelope = envelope.model_copy(
        update={
            "events": (*envelope.events, event),
            "logical_revision": event.sequence,
        }
    )
    return RecoverySnapshot(next_envelope, next_view)


def _validate_event_header(
    facts: RecoveryFacts,
    view: RecoveryView | None,
    event: RecoveryEvent,
) -> None:
    if event.case_id != facts.case_id or event.origin_id != facts.origin.origin_id:
        raise RecoveryTransitionError("event_identity_mismatch")
    expected_sequence = 1 if view is None else int(view.logical_revision) + 1
    if int(event.sequence) != expected_sequence:
        raise RecoveryTransitionError("event_sequence_mismatch")
    if view is None:
        return
    if event.event_id in view.event_ids:
        raise RecoveryTransitionError("duplicate_event_id")
    if event.occurred_at < view.last_occurred_at:
        raise RecoveryTransitionError("event_time_regression")
    error_code = {
        CaseState.CLOSED: "event_after_closed",
        CaseState.RECOVERED: "event_after_recovered",
        CaseState.ACTION_REQUIRED: None,
        CaseState.APPROVAL_PENDING: None,
        CaseState.EXECUTING: None,
        CaseState.RETRY_WAIT: None,
        CaseState.RECONCILIATION_REQUIRED: None,
    }[view.state]
    if error_code is not None:
        raise RecoveryTransitionError(error_code)


def _require_opened(view: RecoveryView | None) -> RecoveryView:
    if view is None:
        raise RecoveryTransitionError("case_open_event_required")
    return view


__all__ = [
    "RecoverySnapshot",
    "RecoveryTransitionError",
    "append_recovery_event",
    "replay_recovery",
    "transition_recovery",
]
