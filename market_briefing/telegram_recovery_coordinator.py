from __future__ import annotations


from pydantic import ValidationError

from .telegram_recovery_confirmation import (
    RecoveryConfirmationError,
    RecoveryConfirmationLookupRequest,
)
from .telegram_recovery_coordinator_call import (
    RecoveryAuthorizedCall,
    RecoveryPreparedCallExecutor,
)
from .telegram_recovery_coordinator_closure import RecoveryTargetDriftClosure
from .telegram_recovery_coordinator_events import authority_from_intent
from .telegram_recovery_coordinator_models import (
    RecoveryCheckpointHook,
    RecoveryConfirmRequest,
    RecoveryCoordinatorCheckpoint,
    RecoveryCoordinatorControls,
    RecoveryCoordinatorExecution,
    RecoveryCoordinatorPersistence,
    RecoveryCoordinatorResult,
    RecoveryCoordinatorStatus,
    RecoveryTransportFactory,
    checkpoint,
)
from .telegram_recovery_coordinator_outcome import (
    authority_window_allows,
    plan_failure_result,
)
from .telegram_recovery_coordinator_plan import (
    RecoveryCoordinatorPlanError,
    RecoveryPlanSources,
    load_exact_recovery_payload,
    rebuild_recovery_execution_plan,
)
from .telegram_recovery_coordinator_target_check import (
    RecoveryTargetCheckCoordinator,
)
from .telegram_recovery_identities import RecoveryContractError
from .telegram_recovery_reducer_error import RecoveryTransitionError
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)
from .telegram_recovery_target_capture import (
    RecoveryTargetCaptureError,
    telegram_send_command,
)


class TelegramRecoveryCoordinator:
    """Coordinate one irrecoverably fenced Telegram recovery call."""

    def __init__(
        self,
        persistence: RecoveryCoordinatorPersistence,
        execution: RecoveryCoordinatorExecution,
        controls: RecoveryCoordinatorControls,
    ) -> None:
        self._persistence: RecoveryCoordinatorPersistence = persistence
        self._execution: RecoveryCoordinatorExecution = execution
        self._controls: RecoveryCoordinatorControls = controls
        closures = RecoveryTargetDriftClosure(
            persistence.store,
            controls.clock,
        )
        self._target_checks: RecoveryTargetCheckCoordinator = (
            RecoveryTargetCheckCoordinator(
                execution,
                controls,
                closures,
            )
        )
        self._calls: RecoveryPreparedCallExecutor = RecoveryPreparedCallExecutor(
            persistence,
            execution,
            controls,
        )

    def confirm(self, request: RecoveryConfirmRequest) -> RecoveryCoordinatorResult:
        poison = self._target_checks.poison_result(request.case_id)
        if poison is not None:
            return poison
        now = self._controls.clock()
        try:
            plan = rebuild_recovery_execution_plan(
                RecoveryPlanSources(
                    self._persistence.store,
                    self._persistence.artifacts,
                ),
                request.case_id,
                now,
            )
        except RecoveryCoordinatorPlanError:
            return plan_failure_result(
                self._persistence.store,
                request.case_id,
            )
        except (
            KeyError,
            OSError,
            ValidationError,
            RecoveryContractError,
            RecoveryStoreConflictError,
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
            RecoveryTransitionError,
        ):
            return _failure(
                RecoveryCoordinatorStatus.UNAVAILABLE,
                "plan_unavailable",
            )
        try:
            lookup = self._persistence.confirmations.lookup(
                request.token,
                RecoveryConfirmationLookupRequest(
                    actor_subject=request.actor_subject,
                    current_binding=plan.binding,
                    now=now,
                ),
            )
        except (OSError, RecoveryConfirmationError):
            return _failure(
                RecoveryCoordinatorStatus.UNAVAILABLE,
                "confirmation_lookup_unavailable",
            )
        intent = lookup.valid_intent
        if intent is None:
            status, safe_code = {
                "ACTOR_MISMATCH": (
                    RecoveryCoordinatorStatus.REJECTED,
                    "confirmation_actor_mismatch",
                ),
                "EXPIRED": (
                    RecoveryCoordinatorStatus.STALE,
                    "confirmation_stale",
                ),
                "NOT_FOUND": (
                    RecoveryCoordinatorStatus.STALE,
                    "confirmation_stale",
                ),
                "STALE": (
                    RecoveryCoordinatorStatus.STALE,
                    "confirmation_stale",
                ),
            }[lookup.status]
            return _failure(status, safe_code)
        checkpoint(self._controls, RecoveryCoordinatorCheckpoint.LOOKUP)
        target_result = self._target_checks.verify(plan, intent)
        failure = target_result.failure_result
        if failure is not None:
            return failure
        target = target_result.verified_target
        if target is None:
            return _failure(
                RecoveryCoordinatorStatus.REJECTED,
                "target_verification_invalid",
            )
        try:
            payload = load_exact_recovery_payload(
                plan,
                self._persistence.artifacts,
            )
            command = telegram_send_command(target, payload)
        except (
            KeyError,
            OSError,
            ValidationError,
            RecoveryCoordinatorPlanError,
            RecoveryTargetCaptureError,
        ):
            return _failure(
                RecoveryCoordinatorStatus.REJECTED,
                "payload_or_options_invalid",
            )
        authority_time = self._controls.clock()
        if not authority_window_allows(plan.view, target, authority_time):
            return _failure(
                RecoveryCoordinatorStatus.REJECTED,
                "transport_budget_exhausted",
            )
        return self._calls.execute(
            RecoveryAuthorizedCall(
                plan,
                authority_from_intent(intent),
                target,
                authority_time,
                command,
            )
        )


def _failure(
    status: RecoveryCoordinatorStatus,
    code: str,
) -> RecoveryCoordinatorResult:
    return RecoveryCoordinatorResult(status, False, False, code)


__all__ = [
    "RecoveryCheckpointHook",
    "RecoveryConfirmRequest",
    "RecoveryCoordinatorCheckpoint",
    "RecoveryCoordinatorControls",
    "RecoveryCoordinatorExecution",
    "RecoveryCoordinatorPersistence",
    "RecoveryCoordinatorResult",
    "RecoveryCoordinatorStatus",
    "RecoveryTransportFactory",
    "TelegramRecoveryCoordinator",
]
