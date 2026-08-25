from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from market_briefing.dashboard_app import create_dashboard_app
from market_briefing.dashboard_app_factory import build_default_dashboard_app
from market_briefing.dashboard_telegram_recovery_factory import (
    build_dashboard_telegram_recovery_context,
)
from tests.dashboard_app_factory_test_support import (
    EmptyDashboardArtifactStore,
    RecordingPublicationAuditStore,
)
from tests.dashboard_telegram_recovery_factory_support import (
    ExecutableBundleFactory,
    FreshBundleFactory,
    complete_recovery_environment,
)
from tests.dashboard_telegram_recovery_http_types import recovery_test_client
from tests.dashboard_telegram_recovery_route_support import IAP_HEADERS

_ARTIFACT_FACTORY = "market_briefing.dashboard_app_factory.GcsDashboardArtifactStore.from_default_credentials"
_AUDIT_FACTORY = "market_briefing.dashboard_app_factory.GcsDashboardAuditStore.from_default_credentials"
_VERIFIER_FACTORY = "market_briefing.dashboard_app_factory.GoogleIapIdentityVerifier"
_BUNDLE_FACTORY = "market_briefing.dashboard_telegram_recovery_factory.ProductionRecoveryBundleFactory"


class DashboardTelegramRecoveryFactoryTests(unittest.TestCase):
    def test_complete_cloud_configuration_registers_executable_routes(self) -> None:
        environment = complete_recovery_environment()
        builder = ExecutableBundleFactory()
        with (
            patch.dict(os.environ, environment, clear=True),
            patch(
                _ARTIFACT_FACTORY,
                return_value=EmptyDashboardArtifactStore(),
            ),
            patch(
                _AUDIT_FACTORY,
                return_value=RecordingPublicationAuditStore(),
            ),
            patch(_VERIFIER_FACTORY),
            patch(_BUNDLE_FACTORY, return_value=builder) as bundle_factory,
        ):
            executable = build_dashboard_telegram_recovery_context(os.environ)
            self.assertTrue(executable.enabled)
            self.assertIsNotNone(executable.status_reader)
            self.assertIsNotNone(executable.coordinator)
            app = build_default_dashboard_app(create_dashboard_app)

        client = recovery_test_client(app)
        response = client.get(
            "/operations/telegram-recovery",
            headers=IAP_HEADERS,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(bundle_factory.call_count, 2)
        self.assertEqual(builder.builds, 2)

    def test_repeated_factory_builds_do_not_reuse_confirmation_state(self) -> None:
        builder = FreshBundleFactory()

        first = build_dashboard_telegram_recovery_context(
            complete_recovery_environment(),
            bundle_factory=builder,
        )
        second = build_dashboard_telegram_recovery_context(
            complete_recovery_environment(),
            bundle_factory=builder,
        )

        self.assertTrue(first.enabled)
        self.assertTrue(second.enabled)
        self.assertIsNot(first, second)
        self.assertEqual(builder.builds, 2)


if __name__ == "__main__":
    _ = unittest.main()
