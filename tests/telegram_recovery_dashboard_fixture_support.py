from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from threading import Lock
from typing import TypedDict, final

from pydantic import SecretStr

from market_briefing.dashboard_iap import IapIdentity
from market_briefing.dashboard_telegram_recovery_status import (
    DashboardRecoveryState,
    DashboardRecoveryStatus,
)
from market_briefing.telegram_recovery_audit_projection import AuditIntegrity
from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationToken
from market_briefing.telegram_recovery_coordinator_models import (
    RecoveryConfirmRequest,
    RecoveryCoordinatorResult,
    RecoveryCoordinatorStatus,
)
from market_briefing.telegram_recovery_identities import (
    AttemptId,
    CaseId,
    PartId,
    PartIndex,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_identity import ApprovalPlanDigest
from market_briefing.telegram_recovery_origin import PartReference
from market_briefing.telegram_recovery_preview import (
    RecoveryPreview,
    RecoverySuffixPart,
)
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationPreview,
    ReconciliationPreviewRequest,
    ReconciliationResult,
    ReconciliationStatus,
)
from market_briefing.telegram_recovery_store import StorageGeneration
from tests.telegram_recovery_dashboard_status_fixtures import (
    ACTION_CASE,
    RECONCILIATION_CASE,
    initial_statuses,
)

FIXTURE_NOW = datetime(2026, 8, 23, 12, 0, tzinfo=UTC)
FIXTURE_CSRF = "fixture-csrf-token-1234567890"
_PREVIEW_TOKEN = "fixture-preview-token-123456789"
_RECONCILIATION_TOKEN = "fixture-reconcile-token-1234567"
_PART_TWO = PartReference(part_id=PartId("part-2"), part_index=PartIndex(2))
_PART_THREE = PartReference(part_id=PartId("part-3"), part_index=PartIndex(3))


class FixtureLedgerSnapshot(TypedDict):
    iap: int
    list_reads: int
    detail_reads: int
    preview: int
    confirm: int
    telegram: int
    reconciliation_preview: int
    reconciliation_confirm: int


@final
class FixtureLedger:
    """Mutable call ledger whose mutation is the fixture's observable purpose."""

    def __init__(self) -> None:
        self.iap = 0
        self.list_reads = 0
        self.detail_reads = 0
        self.preview = 0
        self.confirm = 0
        self.telegram = 0
        self.reconciliation_preview = 0
        self.reconciliation_confirm = 0

    def reset(self) -> None:
        self.iap = 0
        self.list_reads = 0
        self.detail_reads = 0
        self.preview = 0
        self.confirm = 0
        self.telegram = 0
        self.reconciliation_preview = 0
        self.reconciliation_confirm = 0

    def snapshot(self) -> FixtureLedgerSnapshot:
        return {
            "iap": self.iap,
            "list_reads": self.list_reads,
            "detail_reads": self.detail_reads,
            "preview": self.preview,
            "confirm": self.confirm,
            "telegram": self.telegram,
            "reconciliation_preview": self.reconciliation_preview,
            "reconciliation_confirm": self.reconciliation_confirm,
        }


@final
class FixtureIdentityVerifier:
    def __init__(self, ledger: FixtureLedger) -> None:
        self._ledger = ledger

    def verify(self, token: str, audience: str) -> IapIdentity:
        del audience
        self._ledger.iap += 1
        if token == "foreign-fixture":
            return IapIdentity("foreign-operator", "foreign@example.test")
        return IapIdentity("fixture-operator", "operator@example.test")


@final
class FixtureRecoveryBackend:
    """Deterministic in-memory recovery backend with no transport dependency."""

    def __init__(self) -> None:
        self.ledger = FixtureLedger()
        self.outage = False
        self.stale_next = False
        self._consumed = False
        self._lock = Lock()
        self._statuses = initial_statuses()

    def reset(self) -> None:
        self.outage = False
        self.stale_next = False
        self._consumed = False
        self._statuses = initial_statuses()
        self.ledger.reset()

    def list_statuses(self) -> tuple[DashboardRecoveryStatus, ...]:
        self.ledger.list_reads += 1
        self._ensure_available()
        return tuple(self._statuses[key] for key in sorted(self._statuses))

    def read_status(self, case_id: CaseId) -> DashboardRecoveryStatus | None:
        self.ledger.detail_reads += 1
        self._ensure_available()
        return self._statuses.get(case_id)

    def request_preview(
        self,
        case_id: CaseId,
        actor_subject: str,
        now: datetime,
    ) -> RecoveryPreview | None:
        del actor_subject, now
        self.ledger.preview += 1
        self._ensure_available()
        status = self._statuses.get(case_id)
        if status is None or status.state is not DashboardRecoveryState.ACTION_REQUIRED:
            return None
        return RecoveryPreview(
            StorageGeneration("fixture-generation"),
            (
                RecoverySuffixPart(_PART_TWO, "a" * 64),
                RecoverySuffixPart(_PART_THREE, "b" * 64),
            ),
            _PART_TWO,
            "c" * 64,
            1,
            RecoveryConfirmationToken(raw=SecretStr(_PREVIEW_TOKEN)),
        )

    def confirm_recovery(
        self,
        request: RecoveryConfirmRequest,
    ) -> RecoveryCoordinatorResult:
        self.ledger.confirm += 1
        self._ensure_available()
        with self._lock:
            stale = (
                self.stale_next
                or self._consumed
                or request.token.reveal() != _PREVIEW_TOKEN
            )
            self.stale_next = False
            if stale:
                return RecoveryCoordinatorResult(
                    RecoveryCoordinatorStatus.STALE,
                    False,
                    False,
                    "fixture_stale",
                )
            self._consumed = True
            self.ledger.telegram += 1
            self._statuses[ACTION_CASE] = replace(
                self._statuses[ACTION_CASE],
                state=DashboardRecoveryState.RECOVERED,
                api_call_performed=True,
                attempt_count=1,
                confirmation_count=1,
                message_ids=(TelegramMessageId(101), TelegramMessageId(202)),
            )
        return RecoveryCoordinatorResult(
            RecoveryCoordinatorStatus.RECOVERED,
            True,
            False,
            "fixture_recovered",
        )

    def preview(
        self,
        request: ReconciliationPreviewRequest,
    ) -> ReconciliationPreview | None:
        self.ledger.reconciliation_preview += 1
        self._ensure_available()
        if request.case_id != RECONCILIATION_CASE:
            return None
        return ReconciliationPreview(
            "ATTEST_REMOTE_SENT",
            _PART_TWO,
            AttemptId("fixture-attempt"),
            ApprovalPlanDigest("d" * 64),
            request.evidence_reference,
            TelegramMessageId(202),
            RecoveryConfirmationToken(raw=SecretStr(_RECONCILIATION_TOKEN)),
        )

    def confirm_reconciliation(
        self,
        request: ReconciliationConfirmRequest,
    ) -> ReconciliationResult:
        self.ledger.reconciliation_confirm += 1
        self._ensure_available()
        if request.token.reveal() != _RECONCILIATION_TOKEN:
            return ReconciliationResult(ReconciliationStatus.STALE, None, None)
        self._statuses[RECONCILIATION_CASE] = replace(
            self._statuses[RECONCILIATION_CASE],
            state=DashboardRecoveryState.RECOVERED,
            message_ids=(TelegramMessageId(101), TelegramMessageId(202)),
            confirmation_count=1,
        )
        return ReconciliationResult(
            ReconciliationStatus.RECONCILED,
            DashboardRecoveryState.RECOVERED.value,
            None,
        )

    def mark_audit_verified(self, case_id: CaseId) -> None:
        status = self._statuses[case_id]
        self._statuses[case_id] = replace(status, integrity=AuditIntegrity.VERIFIED)

    def _ensure_available(self) -> None:
        if self.outage:
            raise OSError("fixture storage outage")


@final
class FixtureCoordinator:
    def __init__(self, backend: FixtureRecoveryBackend) -> None:
        self._backend = backend

    def confirm(self, request: RecoveryConfirmRequest) -> RecoveryCoordinatorResult:
        return self._backend.confirm_recovery(request)


@final
class FixtureReconciliation:
    def __init__(self, backend: FixtureRecoveryBackend) -> None:
        self._backend = backend

    def confirm(self, request: ReconciliationConfirmRequest) -> ReconciliationResult:
        return self._backend.confirm_reconciliation(request)
