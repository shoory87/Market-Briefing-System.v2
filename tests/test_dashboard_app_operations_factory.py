from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from market_briefing.dashboard_app import create_default_dashboard_app


class DashboardOperationsFactoryTests(unittest.TestCase):
    def test_operations_are_not_constructed_by_default(self) -> None:
        with (
            patch.dict(
                os.environ,
                {
                    "DASHBOARD_ACTIONS_ENABLED": "false",
                    "DASHBOARD_OPERATIONS_ENABLED": "false",
                    "GCP_PROJECT_ID": "marketsignalnote-v2",
                },
                clear=False,
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardArtifactStore.from_default_credentials",
                return_value=object(),
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcpDashboardRuntimeInventory.from_default_credentials",
            ) as inventory_factory,
        ):
            app = create_default_dashboard_app()

        self.assertNotIn("/operations", {route.path for route in app.routes})
        inventory_factory.assert_not_called()

    def test_enabled_operations_wire_all_fail_closed_services(self) -> None:
        inventory = object()
        executor = object()
        audit_store = object()
        calendar = object()
        env = {
            "DASHBOARD_ACTIONS_ENABLED": "false",
            "DASHBOARD_OPERATIONS_ENABLED": "true",
            "DASHBOARD_AUDIT_GCS_BUCKET": "dashboard-audit-bucket",
            "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
            "GCP_PROJECT_ID": "marketsignalnote-v2",
            "GCP_REGION": "asia-northeast3",
        }

        with (
            patch.dict(os.environ, env, clear=False),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardArtifactStore.from_default_credentials",
                return_value=object(),
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcpDashboardRuntimeInventory.from_default_credentials",
                return_value=inventory,
            ) as inventory_factory,
            patch(
                "market_briefing.dashboard_app_factory."
                "GcpDashboardOperationExecutor.from_default_credentials",
                return_value=executor,
            ) as executor_factory,
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardAuditStore.from_default_credentials",
                return_value=audit_store,
            ) as audit_factory,
            patch(
                "market_briefing.dashboard_app_factory.load_market_calendar",
                return_value=calendar,
            ) as calendar_loader,
        ):
            app = create_default_dashboard_app()

        self.assertIn("/operations", {route.path for route in app.routes})
        inventory_factory.assert_called_once_with(
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
        )
        executor_factory.assert_called_once_with(
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
        )
        audit_factory.assert_called_once_with(
            "dashboard-audit-bucket",
            project_id="marketsignalnote-v2",
        )
        calendar_loader.assert_called_once()


if __name__ == "__main__":
    unittest.main()
