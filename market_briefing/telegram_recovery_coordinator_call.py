from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import final

from .telegram_recovery_coordinator_call_audit import (
    RecoveryTransportCallContext,
    build_transport_call_started,
)
from .telegram_recovery_coordinator_events import (
    RecoveryAttemptAuthority,
    RecoveryAttemptEventContext,
    RecoveryAuthorityEventContext,
    build_attempt_prepared,
    build_authority_events,
    build_pre_call_audit,
)
from .telegram_recovery_coordinator_models import (
    RecoveryCoordinatorCheckpoint,
    RecoveryCoordinatorControls,
    RecoveryCoordinatorExecution,
    RecoveryCoordinatorPersistence,
    RecoveryCoordinatorResult,
    RecoveryCoordinatorStatus,
    checkpoint,
)
from .telegram_recovery_coordinator_outcome import (
    RecoveryOutcomeCommit,
    RecoveryPreparedWindow,
    persist_recovery_outcome,
    prepared_window_allows,
    result_from_stored,
)
from .telegram_recovery_coordinator_plan import RecoveryExecutionPlan
from .telegram_recovery_coordinator_store import RecoveryCaseUpdate
from .telegram_recovery_response_evidence import (
    TransportResponseEvidenceConflictError,
    TransportResponseEvidenceUnavailableError,
)
from .telegram_recovery_response_evidence_builder import (
    TransportResponseEvidenceInput,
    build_transport_response_evidence,
)
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)
from .telegram_recovery_target_capture import RecoveryTargetCapture
from .telegram_recovery_transport import SendCertainty, TelegramSendCommand


@dataclass(frozen=True, slots=True)
class RecoveryAuthorizedCall:
    plan: RecoveryExecutionPlan
    authority: RecoveryAttemptAuthority
    target: RecoveryTargetCapture
    authority_time: datetime
    command: TelegramSendCommand = field(repr=False)


@final
class RecoveryPreparedCallExecutor:
    """Consume authority, prepare once, invoke Task 5, and persist its outcome."""

    def __init__(
        self,
        persistence: RecoveryCoordinatorPersistence,
        execution: RecoveryCoordinatorExecution,
        controls: RecoveryCoordinatorControls,
    ) -> None:
        self._persistence = persistence
        self._execution = execution
        self._controls = controls

    def execute(self, call: RecoveryAuthorizedCall) -> RecoveryCoordinatorResult:
        context = RecoveryAuthorityEventContext(
            call.plan,
            call.authority,
            call.authority_time,
        )
        try:
            self._execution.audits.append_pre_call(build_pre_call_audit(context))
        except OSError:
            return _result(
                RecoveryCoordinatorStatus.UNAVAILABLE,
                "pre_call_audit_unavailable",
            )
        checkpoint(self._controls, RecoveryCoordinatorCheckpoint.PRE_CALL_AUDIT)
        try:
            authorized = self._persistence.store.compare_and_swap_events(
                RecoveryCaseUpdate(
                    call.plan.stored_case,
                    build_authority_events(context),
                )
            )
        except RecoveryStoreConflictError:
            return _result(
                RecoveryCoordinatorStatus.STALE,
                "authority_conflict",
            )
        except (RecoveryStoreNotFoundError, RecoveryStoreUnavailableError):
            return _result(
                RecoveryCoordinatorStatus.UNAVAILABLE,
                "authority_unavailable",
            )
        checkpoint(self._controls, RecoveryCoordinatorCheckpoint.AUTHORITY_COMMITTED)
        try:
            current = self._persistence.store.read_case(call.plan.binding.case_id)
        except (RecoveryStoreNotFoundError, RecoveryStoreUnavailableError):
            return _result(
                RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                "authority_reread_unavailable",
            )
        prepare_time = self._controls.clock()
        window = RecoveryPreparedWindow(call.authority, call.target, prepare_time)
        if current != authorized or not prepared_window_allows(current, window):
            return _result(
                RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                "prepared_window_closed",
            )
        prepared_event = build_attempt_prepared(
            RecoveryAttemptEventContext(current, call.authority, prepare_time)
        )
        try:
            prepared = self._persistence.store.compare_and_swap_events(
                RecoveryCaseUpdate(current, (prepared_event,))
            )
        except (
            RecoveryStoreConflictError,
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
        ):
            return _result(
                RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                "prepared_write_failed",
            )
        checkpoint(self._controls, RecoveryCoordinatorCheckpoint.ATTEMPT_PREPARED)
        send_time = self._controls.clock()
        window = RecoveryPreparedWindow(call.authority, call.target, send_time)
        if not prepared_window_allows(prepared, window):
            return _result(
                RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                "prepared_without_transport_call",
            )
        call_started = build_transport_call_started(
            RecoveryTransportCallContext(call.plan, call.authority, prepared)
        )
        try:
            self._execution.audits.append_transport_call_started(call_started)
            observed_call = self._execution.audits.read_transport_call_started(
                call_started.call_id
            )
        except OSError:
            return _result(
                RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                "transport_call_started_unavailable",
            )
        if observed_call != call_started:
            return _result(
                RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                "transport_call_started_unverified",
            )
        checkpoint(self._controls, RecoveryCoordinatorCheckpoint.TRANSPORT_CALL_STARTED)
        outcome = self._execution.transports.create().send(call.command)
        checkpoint(self._controls, RecoveryCoordinatorCheckpoint.TRANSPORT_RETURNED)
        outcome_time = self._controls.clock()
        if outcome.certainty is SendCertainty.SENT:
            try:
                _ = self._execution.response_evidence.create(
                    build_transport_response_evidence(
                        TransportResponseEvidenceInput(
                            call.plan,
                            call.authority.attempt_id,
                            call.target,
                            prepared,
                            outcome,
                            outcome_time,
                        )
                    )
                )
            except (
                TransportResponseEvidenceConflictError,
                TransportResponseEvidenceUnavailableError,
            ):
                return RecoveryCoordinatorResult(
                    RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                    True,
                    False,
                    "transport_response_evidence_unresolved",
                )
            checkpoint(
                self._controls,
                RecoveryCoordinatorCheckpoint.RESPONSE_EVIDENCE_COMMITTED,
            )
        stored = persist_recovery_outcome(
            self._persistence.store,
            prepared,
            RecoveryOutcomeCommit(call.authority, outcome, outcome_time),
        )
        if stored is None:
            return RecoveryCoordinatorResult(
                RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                True,
                False,
                "prepared_outcome_unresolved",
            )
        checkpoint(self._controls, RecoveryCoordinatorCheckpoint.OUTCOME_COMMITTED)
        return result_from_stored(stored, True, outcome_time)


def _result(
    status: RecoveryCoordinatorStatus,
    code: str,
) -> RecoveryCoordinatorResult:
    return RecoveryCoordinatorResult(status, False, False, code)
