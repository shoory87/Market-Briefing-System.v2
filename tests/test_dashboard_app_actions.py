from __future__ import annotations

from datetime import date
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from market_briefing.dashboard_action_catalog import IncidentActionCatalog
from market_briefing.dashboard_app import DashboardActionServices, create_dashboard_app
from market_briefing.dashboard_dry_run import DashboardDryRunCoordinator
from market_briefing.dashboard_models import DashboardStatus
from market_briefing.dashboard_repository import DashboardSnapshot
from tests.test_dashboard_app import FakeDashboardReader, _run


class FakeAuditStore:
    def append(self, event: object) -> None:
        del event


class FakeLauncher:
    def __init__(self) -> None:
        self.plans: list[object] = []

    def launch(self, plan: object) -> str:
        self.plans.append(plan)
        return "operations/dashboard-dry-run-1"


def _catalog() -> IncidentActionCatalog:
    root = Path(__file__).resolve().parents[1]
    return IncidentActionCatalog.from_file(
        root / "configs" / "incident_action_catalog.example.json"
    )


class DashboardActionRouteTests(unittest.TestCase):
    def test_actions_page_uses_catalog_guidance_and_safe_modes(self) -> None:
        run = _run().model_copy(update={"issue_codes": ("quota_exhausted",)})
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=run.date_kst, runs=(run,), issues=())
        )
        services = DashboardActionServices(catalog=_catalog(), coordinator=None)
        client = TestClient(create_dashboard_app(reader, services))

        response = client.get("/actions?date_kst=2026-07-21")

        self.assertEqual(response.status_code, 200)
        self.assertIn("LLM 제공자 사용 제한이 감지됐습니다", response.text)
        self.assertIn("빠른 dry-run", response.text)
        self.assertIn("Provider dry-run", response.text)
        self.assertIn("실행 기능은 아직 잠겨 있습니다", response.text)
        self.assertIn('href="/actions" aria-current="page"', response.text)

    def test_actions_page_maps_low_scores_to_quality_guidance(self) -> None:
        run = _run().model_copy(
            update={
                "status": DashboardStatus.FAILED,
                "quality_score": 75,
                "analyst_score": 75,
                "issue_codes": ("unverified_assertion",),
            }
        )
        services = DashboardActionServices(catalog=_catalog(), coordinator=None)
        client = TestClient(
            create_dashboard_app(
                FakeDashboardReader(
                    DashboardSnapshot(date_kst=run.date_kst, runs=(run,), issues=())
                ),
                services,
            )
        )

        response = client.get("/actions?date_kst=2026-07-21")

        self.assertEqual(response.status_code, 200)
        self.assertIn("브리핑 품질 기준을 통과하지 못했습니다", response.text)

    def test_dry_run_post_rejects_invalid_csrf(self) -> None:
        launcher = FakeLauncher()
        services = DashboardActionServices(
            catalog=_catalog(),
            coordinator=DashboardDryRunCoordinator(FakeAuditStore(), launcher),
        )
        client = TestClient(
            create_dashboard_app(
                FakeDashboardReader(
                    DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
                ),
                services,
            )
        )
        client.get("/actions?date_kst=2026-07-21")

        response = client.post(
            "/actions/dry-run",
            data={
                "csrf_token": "invalid",
                "date_kst": "2026-07-21",
                "briefing_type": "closing_briefing",
                "mode": "sample",
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(launcher.plans, [])

    def test_dry_run_post_launches_only_fixed_provider_profile(self) -> None:
        launcher = FakeLauncher()
        services = DashboardActionServices(
            catalog=_catalog(),
            coordinator=DashboardDryRunCoordinator(FakeAuditStore(), launcher),
        )
        client = TestClient(
            create_dashboard_app(
                FakeDashboardReader(
                    DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
                ),
                services,
            )
        )
        page = client.get("/actions?date_kst=2026-07-21")
        csrf_token = re.search(
            r'name="csrf_token" value="([^"]+)"', page.text
        ).group(1)

        response = client.post(
            "/actions/dry-run",
            data={
                "csrf_token": csrf_token,
                "date_kst": "2026-07-21",
                "briefing_type": "afternoon_briefing",
                "mode": "provider",
            },
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 303)
        self.assertEqual(len(launcher.plans), 1)
        plan = launcher.plans[0]
        self.assertEqual(getattr(plan, "llm_mode"), "live")
        self.assertEqual(getattr(plan, "llm_run_call_budget"), 6)
        self.assertEqual(getattr(plan, "telegram_mode"), "dry_run")
        self.assertFalse(getattr(plan, "confirm_live_send"))

    def test_cloud_dry_run_rejects_missing_iap_identity(self) -> None:
        launcher = FakeLauncher()
        services = DashboardActionServices(
            catalog=_catalog(),
            coordinator=DashboardDryRunCoordinator(FakeAuditStore(), launcher),
        )
        reader = FakeDashboardReader(
            DashboardSnapshot(date_kst=date(2026, 7, 21), runs=(), issues=())
        )
        with patch.dict("os.environ", {"APP_ENV": "cloud"}):
            client = TestClient(create_dashboard_app(reader, services))
            page = client.get("/actions?date_kst=2026-07-21")
            csrf_token = re.search(
                r'name="csrf_token" value="([^"]+)"', page.text
            ).group(1)
            response = client.post(
                "/actions/dry-run",
                data={
                    "csrf_token": csrf_token,
                    "date_kst": "2026-07-21",
                    "briefing_type": "closing_briefing",
                    "mode": "sample",
                },
                headers={"Cookie": f"msn_dashboard_csrf={csrf_token}"},
            )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(launcher.plans, [])


if __name__ == "__main__":
    unittest.main()
