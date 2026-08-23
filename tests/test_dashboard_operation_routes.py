from __future__ import annotations

from datetime import UTC, datetime
import re
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_confirmation import ConfirmationStore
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
from tests.test_dashboard_app import FakeDashboardReader


def _runtime_snapshot() -> DashboardRuntimeSnapshot:
    return DashboardRuntimeSnapshot(
        states=(
            BriefingRuntimeState(
                briefing_type="closing_briefing",
                job_name="market-briefing-closing-briefing",
                scheduler_name="scheduler-market-briefing-closing-briefing",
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


class _Inventory:
    def load(self) -> DashboardRuntimeSnapshot:
        return _runtime_snapshot()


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
            operation_name="operations/dashboard-route-1"
        )


class _Eligibility:
    def ensure_eligible(
        self,
        plan: DashboardOperationPlan,
        *,
        now: datetime,
    ) -> None:
        del plan, now


class DashboardOperationRouteTests(unittest.TestCase):
    def _client(self) -> tuple[TestClient, _Executor]:
        inventory = _Inventory()
        executor = _Executor()
        coordinator = DashboardOperationCoordinator(
            inventory=inventory,
            audit_store=_Audit(),
            executor=executor,
            confirmation_store=ConfirmationStore(
                token_factory=lambda: "route-confirmation-token"
            ),
            request_id_factory=lambda: "route-request-1",
            live_eligibility=_Eligibility(),
        )
        services = DashboardOperationRouteServices(
            inventory=inventory,
            coordinator=coordinator,
        )
        reader = FakeDashboardReader(
            DashboardSnapshot(
                date_kst=datetime.now(UTC).date(),
                runs=(),
                issues=(),
            )
        )
        return (
            TestClient(
                create_dashboard_app(
                    reader,
                    operation_services=services,
                )
            ),
            executor,
        )

    def test_operations_page_lists_fixed_controls_and_runtime_state(
        self,
    ) -> None:
        client, _ = self._client()

        response = client.get("/operations")

        self.assertEqual(response.status_code, 200)
        self.assertIn("운영 제어", response.text)
        self.assertIn("장마감", response.text)
        self.assertIn("안전 프로필", response.text)
        self.assertIn("핵심 3종 자동 운영", response.text)
        self.assertIn('href="/operations" aria-current="page"', response.text)

    def test_non_core_live_preview_is_rejected(self) -> None:
        client, executor = self._client()
        page = client.get("/operations")
        csrf_token = _csrf_token(page.text)

        response = client.post(
            "/operations/preview",
            data={
                "csrf_token": csrf_token,
                "operation_kind": "run_live_due",
                "briefing_type": "morning_briefing",
            },
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(executor.calls, [])

    def test_l3_preview_requires_second_confirmation(self) -> None:
        client, executor = self._client()
        page = client.get("/operations")
        csrf_token = _csrf_token(page.text)

        response = client.post(
            "/operations/preview",
            data={
                "csrf_token": csrf_token,
                "operation_kind": "run_live_due",
                "briefing_type": "closing_briefing",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("최종 확인", response.text)
        self.assertIn("Telegram API를 호출할 수 있습니다", response.text)
        self.assertIn("route-confirmation-token", response.text)
        self.assertEqual(executor.calls, [])

    def test_l3_executes_only_after_confirm(self) -> None:
        client, executor = self._client()
        page = client.get("/operations")
        csrf_token = _csrf_token(page.text)
        client.post(
            "/operations/preview",
            data={
                "csrf_token": csrf_token,
                "operation_kind": "run_live_due",
                "briefing_type": "closing_briefing",
            },
        )

        response = client.post(
            "/operations/confirm",
            data={
                "csrf_token": csrf_token,
                "confirmation_token": "route-confirmation-token",
            },
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/operations?accepted=true")
        self.assertEqual(len(executor.calls), 1)

    def test_cloud_preview_rejects_missing_iap_identity(self) -> None:
        client, executor = self._client()
        page = client.get("/operations")
        csrf_token = _csrf_token(page.text)

        with patch.dict("os.environ", {"APP_ENV": "cloud"}):
            response = client.post(
                "/operations/preview",
                data={
                    "csrf_token": csrf_token,
                    "operation_kind": "run_sample",
                    "briefing_type": "closing_briefing",
                },
            )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(executor.calls, [])


def _csrf_token(page_text: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', page_text)
    if match is None:
        raise AssertionError("CSRF token not rendered")
    return match.group(1)


if __name__ == "__main__":
    unittest.main()
