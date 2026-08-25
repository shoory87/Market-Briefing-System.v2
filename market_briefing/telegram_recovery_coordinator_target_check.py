from __future__ import annotations

import hashlib
from dataclasses import dataclass

from pydantic import ValidationError

from .telegram_recovery_audit import (
    RecoveryTargetCheckPassed,
    RecoveryTargetCheckStarted,
)
from .telegram_recovery_confirmation import RecoveryConfirmationIntent
from .telegram_recovery_coordinator_closure import RecoveryTargetDriftClosure
from .telegram_recovery_coordinator_models import (
    RecoveryCoordinatorCheckpoint,
    RecoveryCoordinatorControls,
    RecoveryCoordinatorExecution,
    RecoveryCoordinatorResult,
    RecoveryCoordinatorStatus,
    checkpoint,
)
from .telegram_recovery_coordinator_plan import RecoveryExecutionPlan
from .telegram_recovery_identities import CaseId, TargetFingerprint
from .telegram_recovery_identity import target_fingerprints_match
from .telegram_recovery_target_capture import (
    RecoveryTargetCapture,
    RecoveryTargetCaptureError,
    capture_recovery_target,
    captured_target_fingerprint,
)


@dataclass(frozen=True, slots=True)
class RecoveryVerifiedTarget:
    target: RecoveryTargetCapture
    fingerprint: TargetFingerprint

    @property
    def verified_target(self) -> RecoveryTargetCapture:
        return self.target

    @property
    def failure_result(self) -> None:
        return None


class RecoveryTargetCheckCoordinator:
    """Persist and verify the poison barrier around target resolution."""

    def __init__(
        self,
        execution: RecoveryCoordinatorExecution,
        controls: RecoveryCoordinatorControls,
        closures: RecoveryTargetDriftClosure,
    ) -> None:
        self._execution: RecoveryCoordinatorExecution = execution
        self._controls: RecoveryCoordinatorControls = controls
        self._closures: RecoveryTargetDriftClosure = closures

    def poison_result(self, case_id: CaseId) -> RecoveryCoordinatorResult | None:
        try:
            incomplete = self._execution.audits.read_incomplete_target_check(case_id)
        except OSError:
            return _failure("target_poison_lookup_unavailable")
        if incomplete is None:
            return None
        self._closures.mark(case_id)
        return self._closures.close(case_id)

    def verify(
        self,
        plan: RecoveryExecutionPlan,
        intent: RecoveryConfirmationIntent,
    ) -> RecoveryVerifiedTarget | RecoveryCoordinatorResult:
        started = _target_check_started(plan, intent)
        try:
            self._execution.audits.append_target_check_started(started)
            observed_start = self._execution.audits.read_target_check_started(
                started.check_id
            )
        except OSError:
            return _failure("target_check_started_unavailable")
        if observed_start != started:
            return _failure("target_check_started_unverified")
        checkpoint(self._controls, RecoveryCoordinatorCheckpoint.TARGET_CHECK_STARTED)
        try:
            target = capture_recovery_target(self._execution.targets)
            fingerprint = captured_target_fingerprint(
                target,
                tuple(part.payload_digest for part in plan.view.facts.parts),
            )
        except (OSError, RecoveryTargetCaptureError, ValidationError):
            return _failure("target_capture_unavailable")
        if not target_fingerprints_match(
            fingerprint,
            plan.view.facts.origin.target_fingerprint,
        ) or not target_fingerprints_match(
            fingerprint,
            intent.binding.target_fingerprint,
        ):
            self._closures.mark(plan.binding.case_id)
            return self._closures.close(plan.binding.case_id, plan.stored_case)
        passed = _target_check_passed(started, fingerprint)
        try:
            self._execution.audits.append_target_check_passed(passed)
            observed_pass = self._execution.audits.read_target_check_passed(
                passed.check_id
            )
        except OSError:
            return _failure("target_check_passed_unavailable")
        if observed_pass != passed:
            return _failure("target_check_passed_unverified")
        checkpoint(self._controls, RecoveryCoordinatorCheckpoint.TARGET_CHECK_PASSED)
        return RecoveryVerifiedTarget(target, fingerprint)


def _target_check_started(
    plan: RecoveryExecutionPlan,
    intent: RecoveryConfirmationIntent,
) -> RecoveryTargetCheckStarted:
    check_id = hashlib.sha256(
        (
            f"target-check:{plan.binding.case_id}:{int(plan.binding.logical_revision)}"
        ).encode()
    ).hexdigest()
    return RecoveryTargetCheckStarted(
        schema_version="telegram_recovery_target_check.v1",
        event_type="TARGET_CHECK_STARTED",
        check_id=check_id,
        recorded_at=intent.issued_at,
        case_id=plan.binding.case_id,
        origin_id=plan.binding.origin_id,
        confirmation_digest=intent.token_digest,
        logical_revision=plan.binding.logical_revision,
        expected_target_fingerprint=plan.binding.target_fingerprint,
        request_id=plan.binding.request_id,
        plan_digest=plan.binding.plan_digest,
    )


def _target_check_passed(
    started: RecoveryTargetCheckStarted,
    observed: TargetFingerprint,
) -> RecoveryTargetCheckPassed:
    return RecoveryTargetCheckPassed(
        schema_version="telegram_recovery_target_check.v1",
        event_type="TARGET_CHECK_PASSED",
        check_id=started.check_id,
        recorded_at=started.recorded_at,
        case_id=started.case_id,
        origin_id=started.origin_id,
        confirmation_digest=started.confirmation_digest,
        logical_revision=started.logical_revision,
        expected_target_fingerprint=started.expected_target_fingerprint,
        observed_target_fingerprint=observed,
        request_id=started.request_id,
        plan_digest=started.plan_digest,
    )


def _failure(code: str) -> RecoveryCoordinatorResult:
    return RecoveryCoordinatorResult(
        RecoveryCoordinatorStatus.UNAVAILABLE,
        False,
        False,
        code,
    )
