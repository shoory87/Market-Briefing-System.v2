from __future__ import annotations

from dataclasses import dataclass

from market_briefing.dashboard_telegram_recovery_status import (
    DashboardRecoveryState,
    DashboardRecoveryStatus,
)
from market_briefing.telegram_recovery_audit_projection import AuditIntegrity
from market_briefing.telegram_recovery_audit_summary import (
    AttemptCertainty,
    RecoveryNextAction,
)
from market_briefing.telegram_recovery_identities import (
    CaseId,
    TelegramMessageId,
)

ACTION_CASE = CaseId("case-action-required-" + "a" * 72)
RECONCILIATION_CASE = CaseId("case-reconciliation-required")
AUDIT_REPAIR_CASE = CaseId("case-1")


@dataclass(frozen=True, slots=True)
class FixtureStatusSpec:
    case_id: CaseId
    state: DashboardRecoveryState
    message_ids: tuple[int, ...]
    retry_at: str | None = None
    unknown_count: int = 0
    integrity: AuditIntegrity = AuditIntegrity.VERIFIED


def initial_statuses() -> dict[CaseId, DashboardRecoveryStatus]:
    specs = (
        FixtureStatusSpec(ACTION_CASE, DashboardRecoveryState.ACTION_REQUIRED, (101,)),
        FixtureStatusSpec(
            CaseId("case-executing"), DashboardRecoveryState.EXECUTING, (101,)
        ),
        FixtureStatusSpec(
            CaseId("case-retry-wait"),
            DashboardRecoveryState.RETRY_WAIT,
            (101,),
            retry_at="2026-08-23T12:17:00+00:00",
        ),
        FixtureStatusSpec(
            RECONCILIATION_CASE,
            DashboardRecoveryState.RECONCILIATION_REQUIRED,
            (101,),
            unknown_count=1,
        ),
        FixtureStatusSpec(
            CaseId("case-recovered"), DashboardRecoveryState.RECOVERED, (101, 202)
        ),
        FixtureStatusSpec(CaseId("case-closed"), DashboardRecoveryState.CLOSED, (101,)),
        FixtureStatusSpec(
            AUDIT_REPAIR_CASE,
            DashboardRecoveryState.ACTION_REQUIRED,
            (101,),
            integrity=AuditIntegrity.UNAVAILABLE,
        ),
    )
    return {spec.case_id: _status(spec) for spec in specs}


def _status(spec: FixtureStatusSpec) -> DashboardRecoveryStatus:
    return DashboardRecoveryStatus(
        spec.case_id,
        spec.integrity,
        spec.state,
        RecoveryNextAction.REQUEST_APPROVAL,
        AttemptCertainty.PROVEN_UNATTEMPTED,
        (),
        0,
        0,
        spec.unknown_count,
        False,
        tuple(TelegramMessageId(item) for item in spec.message_ids),
        spec.retry_at,
        None,
        None,
        (),
        (),
    )
