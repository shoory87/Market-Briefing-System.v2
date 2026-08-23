from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from market_briefing.dashboard_action_catalog import IncidentActionCatalog
from market_briefing.dashboard_action_routes import DashboardActionServices
from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_confirmation import ConfirmationStore
from market_briefing.dashboard_dry_run import BRIEFING_TYPES
from market_briefing.dashboard_operation_audit import (
    DashboardOperationAuditEvent,
)
from market_briefing.dashboard_operation_executor import (
    DashboardOperationCoordinator,
    DashboardOperationExecutionResult,
)
from market_briefing.dashboard_operation_models import DashboardOperationPlan
from market_briefing.dashboard_operation_routes import (
    DashboardOperationRouteServices,
)
from market_briefing.dashboard_repository import DashboardSnapshot
from market_briefing.dashboard_runtime_inventory import (
    BriefingRuntimeState,
    DashboardRuntimeSnapshot,
)


class _PreviewReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


class _FailingPreviewReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        del date_kst
        raise OSError("local browser QA synthetic storage error")


class _PreviewInventory:
    def load(self) -> DashboardRuntimeSnapshot:
        states = tuple(
            BriefingRuntimeState(
                briefing_type=briefing_type,
                job_name=f"market-briefing-{briefing_type.replace('_', '-')}",
                scheduler_name=(
                    f"scheduler-market-briefing-"
                    f"{briefing_type.replace('_', '-')}"
                ),
                llm_mode="sample",
                llm_run_call_budget=2,
                llm_max_retries=0,
                telegram_mode="dry_run",
                scheduler_state="enabled",
                next_run_time=None,
                safety_violation=False,
                safety_issue_codes=(),
            )
            for briefing_type in BRIEFING_TYPES
        )
        return DashboardRuntimeSnapshot(
            states=states,
            has_safety_violation=False,
        )


class _PreviewAudit:
    def append(self, event: DashboardOperationAuditEvent) -> None:
        del event


class _PreviewExecutor:
    def execute(
        self,
        plan: DashboardOperationPlan,
    ) -> DashboardOperationExecutionResult:
        del plan
        return DashboardOperationExecutionResult(
            operation_name="preview/no-network"
        )


class _PreviewEligibility:
    def ensure_eligible(
        self,
        plan: DashboardOperationPlan,
        *,
        now: datetime,
    ) -> None:
        del plan, now


_inventory = _PreviewInventory()
_catalog = IncidentActionCatalog.from_file(
    Path(__file__).resolve().parents[1]
    / "configs"
    / "incident_action_catalog.example.json"
)
_action_services = DashboardActionServices(
    catalog=_catalog,
    coordinator=None,
)
_coordinator = DashboardOperationCoordinator(
    inventory=_inventory,
    audit_store=_PreviewAudit(),
    executor=_PreviewExecutor(),
    confirmation_store=ConfirmationStore(),
    request_id_factory=lambda: "local-browser-qa",
    live_eligibility=_PreviewEligibility(),
)

app = create_dashboard_app(
    _PreviewReader(),
    action_services=_action_services,
    operation_services=DashboardOperationRouteServices(
        inventory=_inventory,
        coordinator=_coordinator,
    ),
)

disabled_app = create_dashboard_app(
    _PreviewReader(),
    action_services=_action_services,
    operation_services=DashboardOperationRouteServices(
        inventory=_inventory,
        coordinator=None,
    ),
)

error_app = create_dashboard_app(
    _FailingPreviewReader(),
    action_services=_action_services,
)
