from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from .dashboard_iap import IapIdentityVerifier
from .dashboard_telegram_recovery_status import DashboardRecoveryStatus
from .telegram_recovery_audit_repair_models import (
    AuditRepairCandidateResult,
    AuditRepairConfirmRequest,
    AuditRepairPreview,
    AuditRepairResult,
)
from .telegram_recovery_coordinator_models import (
    RecoveryConfirmRequest,
    RecoveryCoordinatorResult,
)
from .telegram_recovery_identities import CaseId
from .telegram_recovery_preview import RecoveryPreview
from .telegram_recovery_reconciliation_candidate import (
    ReconciliationCandidateResult,
)
from .telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationPreview,
    ReconciliationPreviewRequest,
    ReconciliationResult,
)


class DashboardRecoveryStatusReader(Protocol):
    def list_statuses(self) -> tuple[DashboardRecoveryStatus, ...]: ...

    def read_status(self, case_id: CaseId) -> DashboardRecoveryStatus | None: ...


class RecoveryPreviewAuthority(Protocol):
    def request_preview(
        self,
        case_id: CaseId,
        actor_subject: str,
        now: datetime,
    ) -> RecoveryPreview | None: ...


class RecoveryConfirmAuthority(Protocol):
    def confirm(self, request: RecoveryConfirmRequest) -> RecoveryCoordinatorResult: ...


class ReconciliationCandidateAuthority(Protocol):
    def read(self, case_id: CaseId, now: datetime) -> ReconciliationCandidateResult: ...


class ReconciliationPreviewAuthority(Protocol):
    def preview(
        self,
        request: ReconciliationPreviewRequest,
    ) -> ReconciliationPreview | None: ...


class ReconciliationConfirmAuthority(Protocol):
    def confirm(
        self, request: ReconciliationConfirmRequest
    ) -> ReconciliationResult: ...


class AuditRepairCandidateAuthority(Protocol):
    def read(self, case_id: CaseId) -> AuditRepairCandidateResult: ...


class AuditRepairAuthority(Protocol):
    def preview(
        self,
        case_id: CaseId,
        actor_subject: str,
        candidate_reference: str,
    ) -> AuditRepairPreview | None: ...

    def confirm(self, request: AuditRepairConfirmRequest) -> AuditRepairResult: ...


@dataclass(frozen=True, slots=True)
class DashboardTelegramRecoveryRouteContext:
    """Complete authority bundle required to expose recovery operations."""

    enabled: bool = False
    iap_audience: str | None = None
    identity_verifier: IapIdentityVerifier | None = None
    status_reader: DashboardRecoveryStatusReader | None = None
    preview_authority: RecoveryPreviewAuthority | None = None
    coordinator: RecoveryConfirmAuthority | None = None
    reconciliation_candidate: ReconciliationCandidateAuthority | None = None
    reconciliation_preview: ReconciliationPreviewAuthority | None = None
    reconciliation: ReconciliationConfirmAuthority | None = None
    audit_repair_candidates: AuditRepairCandidateAuthority | None = None
    audit_repair: AuditRepairAuthority | None = None
    clock: Callable[[], datetime] | None = None
    csrf_token: str | None = None
    secure_cookies: bool = True

    @classmethod
    def disabled(cls) -> DashboardTelegramRecoveryRouteContext:
        return cls()
