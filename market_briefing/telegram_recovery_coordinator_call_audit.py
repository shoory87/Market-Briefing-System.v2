from __future__ import annotations

from typing_extensions import override
import hashlib
from dataclasses import dataclass

from .telegram_recovery_audit import RecoveryTransportCallStarted
from .telegram_recovery_coordinator_events import RecoveryAttemptAuthority
from .telegram_recovery_coordinator_plan import RecoveryExecutionPlan
from .telegram_recovery_reducer import replay_recovery
from .telegram_recovery_store import StoredRecoveryCase


@dataclass(frozen=True, slots=True)
class RecoveryTransportCallContext:
    plan: RecoveryExecutionPlan
    authority: RecoveryAttemptAuthority
    prepared: StoredRecoveryCase


@dataclass(frozen=True, slots=True)
class RecoveryTransportCallAuditError(ValueError):
    code: str

    @override
    def __str__(self) -> str:
        return self.code


def build_transport_call_started(
    context: RecoveryTransportCallContext,
) -> RecoveryTransportCallStarted:
    view = replay_recovery(context.prepared.envelope)
    prepared = view.prepared_attempt
    if prepared is None or prepared.attempt_id != context.authority.attempt_id:
        raise RecoveryTransportCallAuditError("prepared_attempt_mismatch")
    call_id = hashlib.sha256(
        (
            f"transport-call:{context.prepared.envelope.case_id}:"
            f"{context.authority.attempt_id}"
        ).encode()
    ).hexdigest()
    return RecoveryTransportCallStarted(
        schema_version="telegram_recovery_transport_call.v1",
        event_type="TRANSPORT_CALL_STARTED",
        call_id=call_id,
        recorded_at=prepared.prepared_at,
        case_id=context.prepared.envelope.case_id,
        origin_id=context.prepared.envelope.origin.origin_id,
        confirmation_digest=context.authority.confirmation_digest,
        logical_revision=context.prepared.envelope.logical_revision,
        approval_id=context.authority.approval_id,
        lease_id=context.authority.lease_id,
        attempt_id=context.authority.attempt_id,
        part=context.authority.part,
        request_id=context.plan.binding.request_id,
        plan_digest=context.plan.binding.plan_digest,
    )
