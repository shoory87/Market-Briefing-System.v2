from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from market_briefing.dashboard_app import create_default_dashboard_app
from market_briefing.dashboard_app_factory import (
    DashboardAppConfigError,
    build_default_dashboard_app,
)
from tests.dashboard_app_factory_test_support import (
    CapturingDashboardAppFactory,
    EmptyDashboardArtifactStore,
    FakeDryRunLauncher,
    FakeIapVerifier,
    RecordingPublicationAuditStore,
)

_ARTIFACT_FACTORY = "market_briefing.dashboard_app_factory.GcsDashboardArtifactStore.from_default_credentials"
_AUDIT_FACTORY = "market_briefing.dashboard_app_factory.GcsDashboardAuditStore.from_default_credentials"
_VERIFIER_FACTORY = "market_briefing.dashboard_app_factory.GoogleIapIdentityVerifier"
_LAUNCHER_FACTORY = "market_briefing.dashboard_app_factory.CloudRunDryRunLauncher.from_default_credentials"


class DashboardAppFactoryTests(unittest.TestCase):
    def test_default_factory_wires_publication_audit_only_from_audit_bucket(
        self,
    ) -> None:
        fake_audit_store = RecordingPublicationAuditStore()
        fake_verifier = FakeIapVerifier()
        captured = CapturingDashboardAppFactory()

        with (
            patch.dict(
                os.environ,
                {
                    "DASHBOARD_ACTIONS_ENABLED": "false",
                    "DASHBOARD_OPERATIONS_ENABLED": "false",
                    "DASHBOARD_AUDIT_GCS_BUCKET": "dashboard-audit-bucket",
                    "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
                    "GCP_PROJECT_ID": "marketsignalnote-v2",
                },
                clear=True,
            ),
            patch(_ARTIFACT_FACTORY, return_value=EmptyDashboardArtifactStore()),
            patch(_AUDIT_FACTORY, return_value=fake_audit_store) as audit_factory,
            patch(_VERIFIER_FACTORY, return_value=fake_verifier) as verifier_factory,
        ):
            _ = build_default_dashboard_app(captured)

        services = captured.publication_audit_services
        self.assertIsNotNone(services)
        assert services is not None
        self.assertIs(services.audit_store, fake_audit_store)
        self.assertIs(services.identity_verifier, fake_verifier)
        audit_factory.assert_called_once_with(
            "dashboard-audit-bucket",
            project_id="marketsignalnote-v2",
        )
        verifier_factory.assert_called_once_with()

    def test_default_factory_omits_publication_audit_without_audit_bucket(
        self,
    ) -> None:
        captured = CapturingDashboardAppFactory()

        with (
            patch.dict(
                os.environ,
                {
                    "DASHBOARD_ACTIONS_ENABLED": "false",
                    "DASHBOARD_OPERATIONS_ENABLED": "false",
                    "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
                    "GCP_PROJECT_ID": "marketsignalnote-v2",
                },
                clear=True,
            ),
            patch(_ARTIFACT_FACTORY, return_value=EmptyDashboardArtifactStore()),
            patch(_AUDIT_FACTORY) as audit_factory,
            patch(_VERIFIER_FACTORY) as verifier_factory,
        ):
            _ = build_default_dashboard_app(captured)

        self.assertIsNone(captured.publication_audit_services)
        audit_factory.assert_not_called()
        verifier_factory.assert_not_called()

    def test_cloud_factory_requires_publication_audit_and_iap_audience(
        self,
    ) -> None:
        for environment, expected_code in (
            ({"APP_ENV": "cloud"}, "dashboard_audit_gcs_bucket_required"),
            (
                {
                    "APP_ENV": "cloud",
                    "DASHBOARD_AUDIT_GCS_BUCKET": "dashboard-audit-bucket",
                },
                "dashboard_iap_audience_required",
            ),
        ):
            with (
                self.subTest(expected_code=expected_code),
                patch.dict(os.environ, environment, clear=True),
                self.assertRaisesRegex(DashboardAppConfigError, expected_code),
            ):
                _ = build_default_dashboard_app(CapturingDashboardAppFactory())

    def test_default_app_passes_explicit_gcp_project_to_gcs_store(self) -> None:
        env = {
            "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
            "DASHBOARD_ACTIONS_ENABLED": "false",
            "GCP_PROJECT_ID": "marketsignalnote-v2",
        }

        with (
            patch.dict(os.environ, env, clear=False),
            patch(
                _ARTIFACT_FACTORY,
                return_value=EmptyDashboardArtifactStore(),
            ) as store_factory,
        ):
            app = create_default_dashboard_app()

        self.assertIsNotNone(app)
        store_factory.assert_called_once_with(
            "briefing-artifacts",
            project_id="marketsignalnote-v2",
        )

    def test_enabled_actions_pass_project_to_audit_store(self) -> None:
        env = {
            "DASHBOARD_ACTIONS_ENABLED": "true",
            "DASHBOARD_AUDIT_GCS_BUCKET": "dashboard-audit-bucket",
            "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
            "GCP_PROJECT_ID": "marketsignalnote-v2",
            "GCP_REGION": "asia-northeast3",
        }
        fake_audit_store = RecordingPublicationAuditStore()

        with (
            patch.dict(os.environ, env, clear=False),
            patch(_ARTIFACT_FACTORY, return_value=EmptyDashboardArtifactStore()),
            patch(_AUDIT_FACTORY, return_value=fake_audit_store) as audit_factory,
            patch(_LAUNCHER_FACTORY, return_value=FakeDryRunLauncher()),
        ):
            app = create_default_dashboard_app()

        self.assertIsNotNone(app)
        audit_factory.assert_called_once_with(
            "dashboard-audit-bucket",
            project_id="marketsignalnote-v2",
        )


if __name__ == "__main__":
    _ = unittest.main()
