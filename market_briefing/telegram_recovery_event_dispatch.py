from __future__ import annotations

from functools import singledispatch

from .telegram_recovery_authority import (
    acquire_lease,
    grant_approval,
    prepare_attempt,
    request_approval,
)
from .telegram_recovery_events import (
    ApprovalGrantedEvent,
    ApprovalRequestedEvent,
    AttemptPreparedEvent,
    CaseClosedEvent,
    CaseOpenedEvent,
    LeaseAcquiredEvent,
    PartRetryableFailureEvent,
    PartSentEvent,
    PartTerminalFailureEvent,
    PartUnknownEvent,
    RecoveryEvent,
    RemoteSentAttestedEvent,
)
from .telegram_recovery_opening import open_recovery
from .telegram_recovery_outcomes import (
    record_attestation,
    record_close,
    record_part_sent,
    record_retryable_failure,
    record_terminal_failure,
    record_unknown,
)
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_view import RecoveryFacts, RecoveryView


@singledispatch
def dispatch_recovery_event(
    event: RecoveryEvent,
    facts: RecoveryFacts,
    view: RecoveryView | None,
) -> RecoveryView:
    del event, facts, view
    raise RecoveryTransitionError("unsupported_recovery_event")


@dispatch_recovery_event.register
def _(
    event: CaseOpenedEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    if view is not None:
        raise RecoveryTransitionError("case_already_opened")
    return open_recovery(facts, event)


@dispatch_recovery_event.register
def _(
    event: ApprovalRequestedEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return request_approval(_require_opened(view), event)


@dispatch_recovery_event.register
def _(
    event: ApprovalGrantedEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return grant_approval(_require_opened(view), event)


@dispatch_recovery_event.register
def _(
    event: LeaseAcquiredEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return acquire_lease(_require_opened(view), event)


@dispatch_recovery_event.register
def _(
    event: AttemptPreparedEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return prepare_attempt(_require_opened(view), event)


@dispatch_recovery_event.register
def _(
    event: PartSentEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return record_part_sent(_require_opened(view), event)


@dispatch_recovery_event.register
def _(
    event: PartRetryableFailureEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return record_retryable_failure(_require_opened(view), event)


@dispatch_recovery_event.register
def _(
    event: PartTerminalFailureEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return record_terminal_failure(_require_opened(view), event)


@dispatch_recovery_event.register
def _(
    event: PartUnknownEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return record_unknown(_require_opened(view), event)


@dispatch_recovery_event.register
def _(
    event: RemoteSentAttestedEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return record_attestation(_require_opened(view), event)


@dispatch_recovery_event.register
def _(
    event: CaseClosedEvent, facts: RecoveryFacts, view: RecoveryView | None
) -> RecoveryView:
    del facts
    return record_close(_require_opened(view), event)


def _require_opened(view: RecoveryView | None) -> RecoveryView:
    if view is None:
        raise RecoveryTransitionError("case_open_event_required")
    return view
