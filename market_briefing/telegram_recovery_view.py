from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum, unique

from .telegram_recovery_identities import (
    ActorRefDigest,
    ApprovalId,
    AttemptId,
    CaseId,
    EventId,
    EventSequence,
    LeaseId,
    ReconciliationId,
    TelegramMessageId,
)
from .telegram_recovery_origin import PartReference, RecoveryOrigin, RecoveryPartFact


@unique
class PartStatus(StrEnum):
    SENT = "SENT"
    RETRYABLE_DEFINITE_FAILURE = "RETRYABLE_DEFINITE_FAILURE"
    TERMINAL_DEFINITE_FAILURE = "TERMINAL_DEFINITE_FAILURE"
    PROVEN_UNATTEMPTED = "PROVEN_UNATTEMPTED"
    UNKNOWN = "UNKNOWN"


@unique
class CaseState(StrEnum):
    ACTION_REQUIRED = "ACTION_REQUIRED"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    EXECUTING = "EXECUTING"
    RETRY_WAIT = "RETRY_WAIT"
    RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"
    RECOVERED = "RECOVERED"
    CLOSED = "CLOSED"


@unique
class ApprovalStatus(StrEnum):
    REQUESTED = "REQUESTED"
    GRANTED = "GRANTED"
    CONSUMED = "CONSUMED"


@dataclass(frozen=True, slots=True)
class RecoveryFacts:
    case_id: CaseId
    origin: RecoveryOrigin
    parts: tuple[RecoveryPartFact, ...]


@dataclass(frozen=True, slots=True)
class RetryGateView:
    part: PartReference
    not_before: datetime


@dataclass(frozen=True, slots=True)
class RecoveryPartView:
    part: PartReference
    status: PartStatus
    attempt_id: AttemptId | None
    telegram_message_id: TelegramMessageId | None


@dataclass(frozen=True, slots=True)
class RecoveryApprovalView:
    approval_id: ApprovalId
    part: PartReference
    actor_ref_digest: ActorRefDigest
    status: ApprovalStatus
    requested_at: datetime
    granted_at: datetime | None


@dataclass(frozen=True, slots=True)
class RecoveryLeaseView:
    lease_id: LeaseId
    approval_id: ApprovalId
    part: PartReference
    acquired_at: datetime
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class PreparedAttemptView:
    attempt_id: AttemptId
    approval_id: ApprovalId
    lease_id: LeaseId
    part: PartReference
    prepared_at: datetime


@dataclass(frozen=True, slots=True)
class RecoveryReconciliationView:
    reconciliation_id: ReconciliationId
    attempt_id: AttemptId
    part: PartReference
    actor_ref_digest: ActorRefDigest
    telegram_message_id: TelegramMessageId
    reconciled_at: datetime


@dataclass(frozen=True, slots=True)
class RecoveryView:
    facts: RecoveryFacts
    logical_revision: EventSequence
    last_occurred_at: datetime
    state: CaseState
    parts: tuple[RecoveryPartView, ...]
    approval: RecoveryApprovalView | None
    lease: RecoveryLeaseView | None
    prepared_attempt: PreparedAttemptView | None
    reconciliation: RecoveryReconciliationView | None
    retry_gate: RetryGateView | None
    close_code: str | None
    event_ids: frozenset[EventId]
    approval_ids: frozenset[ApprovalId]
    lease_ids: frozenset[LeaseId]
    attempt_ids: frozenset[AttemptId]
    reconciliation_ids: frozenset[ReconciliationId]
    telegram_message_ids: frozenset[TelegramMessageId]
