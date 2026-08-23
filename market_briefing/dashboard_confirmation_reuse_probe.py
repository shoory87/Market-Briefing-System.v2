from __future__ import annotations

from pathlib import Path
import re
from typing import Literal, TypedDict

from fastapi.testclient import TestClient

from .dashboard_app import create_dashboard_app
from .dashboard_confirmation import ConfirmationStore
from .dashboard_operation_audit import DashboardOperationAuditEvent
from .dashboard_operation_executor import (
    DashboardOperationCoordinator,
    DashboardOperationExecutionResult,
)
from .dashboard_operation_models import DashboardOperationPlan
from .dashboard_operation_routes import DashboardOperationRouteServices
from .dashboard_repository import DashboardSnapshot
from .dashboard_runtime_inventory import (
    BriefingRuntimeState,
    DashboardRuntimeSnapshot,
)
from .jsonio import write_json_file


SCHEMA_VERSION = "dashboard_confirmation_reuse_contract.v1"
_CSRF_PATTERN = re.compile(r'name="csrf_token" value="([^"]+)"')
_CONFIRMATION_PATTERN = re.compile(
    r'name="confirmation_token" value="([^"]+)"'
)


class ConfirmationReuseContractReport(TypedDict):
    schema_version: Literal["dashboard_confirmation_reuse_contract.v1"]
    status: Literal["PASS", "FAIL"]
    first_confirmation_status: int
    reused_confirmation_status: int
    executor_call_count: int
    audit_statuses: list[str]
    cloud_api_call_count: int
    telegram_api_call_count: int
    secret_output: bool
    raw_payload_persisted: bool


class _Inventory:
    def load(self) -> DashboardRuntimeSnapshot:
        return DashboardRuntimeSnapshot(
            states=(
                BriefingRuntimeState(
                    briefing_type="morning_briefing",
                    job_name="market-briefing-morning-briefing",
                    scheduler_name=(
                        "scheduler-market-briefing-morning-briefing"
                    ),
                    llm_mode="sample",
                    llm_run_call_budget=2,
                    llm_max_retries=0,
                    telegram_mode="dry_run",
                    scheduler_state="enabled",
                    next_run_time=None,
                    safety_violation=False,
                    safety_issue_codes=(),
                ),
            ),
            has_safety_violation=False,
        )


class _Audit:
    def __init__(self) -> None:
        self.events: list[DashboardOperationAuditEvent] = []

    def append(self, event: DashboardOperationAuditEvent) -> None:
        self.events.append(event)


class _Executor:
    def __init__(self) -> None:
        self.calls: list[DashboardOperationPlan] = []

    def execute(
        self,
        plan: DashboardOperationPlan,
    ) -> DashboardOperationExecutionResult:
        self.calls.append(plan)
        return DashboardOperationExecutionResult(
            operation_name="operations/confirmation-reuse-probe"
        )


class _Reader:
    def load_date(self, date_kst):
        return DashboardSnapshot(date_kst=date_kst, runs=(), issues=())


def create_confirmation_reuse_contract_report(
    output_path: Path,
) -> ConfirmationReuseContractReport:
    audit = _Audit()
    executor = _Executor()
    inventory = _Inventory()
    coordinator = DashboardOperationCoordinator(
        inventory=inventory,
        audit_store=audit,
        executor=executor,
        confirmation_store=ConfirmationStore(
            token_factory=lambda: "probe-confirmation-token"
        ),
        request_id_factory=lambda: "confirmation-reuse-probe",
    )
    app = create_dashboard_app(
        _Reader(),
        operation_services=DashboardOperationRouteServices(
            inventory=inventory,
            coordinator=coordinator,
        ),
    )
    client = TestClient(app)
    page = client.get("/operations")
    csrf_token = _required_match(_CSRF_PATTERN, page.text)
    preview = client.post(
        "/operations/preview",
        data={
            "csrf_token": csrf_token,
            "operation_kind": "pause_scheduler",
            "briefing_type": "morning_briefing",
        },
    )
    confirmation_token = _required_match(
        _CONFIRMATION_PATTERN,
        preview.text,
    )
    first = client.post(
        "/operations/confirm",
        data={
            "csrf_token": csrf_token,
            "confirmation_token": confirmation_token,
        },
        follow_redirects=False,
    )
    reused = client.post(
        "/operations/confirm",
        data={
            "csrf_token": csrf_token,
            "confirmation_token": confirmation_token,
        },
        follow_redirects=False,
    )
    report: ConfirmationReuseContractReport = {
        "schema_version": SCHEMA_VERSION,
        "status": "PASS"
        if (
            page.status_code == 200
            and preview.status_code == 200
            and first.status_code == 303
            and reused.status_code == 409
            and len(executor.calls) == 1
        )
        else "FAIL",
        "first_confirmation_status": first.status_code,
        "reused_confirmation_status": reused.status_code,
        "executor_call_count": len(executor.calls),
        "audit_statuses": [event.status for event in audit.events],
        "cloud_api_call_count": 0,
        "telegram_api_call_count": 0,
        "secret_output": False,
        "raw_payload_persisted": False,
    }
    write_json_file(output_path, report)
    return report


def _required_match(pattern: re.Pattern[str], content: str) -> str:
    match = pattern.search(content)
    if match is None:
        raise RuntimeError("expected transient form token was not rendered")
    return match.group(1)
