from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum, unique
from typing import Protocol

from .telegram_recovery_audit import RecoveryPreCallAuditStore
from .telegram_recovery_confirmation import (
    RecoveryConfirmationStore,
    RecoveryConfirmationToken,
)
from .telegram_recovery_coordinator_store import RecoveryCoordinatorStore
from .telegram_recovery_identities import CaseId
from .telegram_recovery_preview_evidence import RecoveryEvidencePointReader
from .telegram_recovery_response_evidence import TransportResponseEvidenceStore
from .telegram_recovery_target_capture import RecoveryTargetResolver
from .telegram_recovery_transport import OneShotTelegramRecoveryTransport


@unique
class RecoveryCoordinatorStatus(StrEnum):
    ADVANCED = "ADVANCED"
    RECOVERED = "RECOVERED"
    RETRY_WAIT = "RETRY_WAIT"
    CLOSED = "CLOSED"
    RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"
    STALE = "STALE"
    UNAVAILABLE = "UNAVAILABLE"
    REJECTED = "REJECTED"


@unique
class RecoveryCoordinatorCheckpoint(StrEnum):
    LOOKUP = "lookup"
    TARGET_CHECK_STARTED = "target_check_started"
    TARGET_CHECK_PASSED = "target_check_passed"
    PRE_CALL_AUDIT = "pre_call_audit"
    AUTHORITY_COMMITTED = "authority_committed"
    ATTEMPT_PREPARED = "attempt_prepared"
    TRANSPORT_CALL_STARTED = "transport_call_started"
    TRANSPORT_RETURNED = "transport_returned"
    RESPONSE_EVIDENCE_COMMITTED = "response_evidence_committed"
    OUTCOME_COMMITTED = "outcome_committed"


@dataclass(frozen=True, slots=True)
class RecoveryConfirmRequest:
    case_id: CaseId
    actor_subject: str
    token: RecoveryConfirmationToken


@dataclass(frozen=True, slots=True)
class RecoveryCoordinatorResult:
    status: RecoveryCoordinatorStatus
    telegram_call_performed: bool
    next_authority_available: bool
    safe_code: str

    @property
    def verified_target(self) -> None:
        return None

    @property
    def failure_result(self) -> RecoveryCoordinatorResult:
        return self


class RecoveryTransportFactory(Protocol):
    def create(self) -> OneShotTelegramRecoveryTransport: ...


class RecoveryCheckpointHook(Protocol):
    def __call__(self, checkpoint: RecoveryCoordinatorCheckpoint) -> None: ...


@dataclass(frozen=True, slots=True)
class RecoveryCoordinatorPersistence:
    store: RecoveryCoordinatorStore
    artifacts: RecoveryEvidencePointReader
    confirmations: RecoveryConfirmationStore


@dataclass(frozen=True, slots=True)
class RecoveryCoordinatorExecution:
    targets: RecoveryTargetResolver
    audits: RecoveryPreCallAuditStore
    transports: RecoveryTransportFactory
    response_evidence: TransportResponseEvidenceStore


@dataclass(frozen=True, slots=True)
class RecoveryCoordinatorControls:
    clock: Callable[[], datetime]
    checkpoint: RecoveryCheckpointHook | None = None


def checkpoint(
    controls: RecoveryCoordinatorControls,
    value: RecoveryCoordinatorCheckpoint,
) -> None:
    hook = controls.checkpoint
    if hook is not None:
        hook(value)
