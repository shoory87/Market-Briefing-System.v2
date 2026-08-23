from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI

from market_briefing.dashboard_action_routes import DashboardActionServices
from market_briefing.dashboard_app_factory import build_default_dashboard_app
from market_briefing.dashboard_cache import CachedDashboardReader
from market_briefing.dashboard_channel_release_audit import (
    DashboardChannelReleaseAuditEvent,
)
from market_briefing.dashboard_channel_release_confirmation import (
    ChannelReleaseTransitionService,
)
from market_briefing.dashboard_channel_releases import (
    DashboardChannelReleaseRepository,
)
from market_briefing.dashboard_channel_release_storage import (
    GcsChannelReleaseStore,
    StoredChannelReleaseObject,
)
from market_briefing.dashboard_content import DashboardContentRepository
from market_briefing.dashboard_operation_routes import (
    DashboardOperationRouteServices,
)
from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditServices,
)
from market_briefing.dashboard_publications import DashboardPublicationRepository


class FakeChannelReleaseStore:
    def list_objects(
        self,
        prefix: str,
    ) -> tuple[StoredChannelReleaseObject, ...]:
        del prefix
        return ()

    def create_text(self, key: str, data: str) -> None:
        del key, data


class FakeChannelReleaseAuditStore:
    def append(self, event: DashboardChannelReleaseAuditEvent) -> None:
        del event

    def append_failed(self, event: DashboardChannelReleaseAuditEvent) -> None:
        del event


class FakeArtifactStore:
    pass


class DashboardChannelReleaseFactoryTests(unittest.TestCase):
    def test_factory_wires_release_services_when_audit_services_are_enabled(
        self,
    ) -> None:
        fake_release_store = FakeChannelReleaseStore()
        fake_audit_store = FakeChannelReleaseAuditStore()
        captured_repositories: list[DashboardChannelReleaseRepository | None] = []
        captured_services: list[ChannelReleaseTransitionService | None] = []

        def app_factory(
            repository: CachedDashboardReader,
            action_services: DashboardActionServices,
            content_reader: DashboardContentRepository,
            operation_services: DashboardOperationRouteServices | None,
            publication_reader: DashboardPublicationRepository,
            publication_audit_services: DashboardPublicationAuditServices | None,
            *,
            channel_release_repository: DashboardChannelReleaseRepository | None = None,
            channel_release_service: ChannelReleaseTransitionService | None = None,
        ) -> FastAPI:
            del (
                repository,
                action_services,
                content_reader,
                operation_services,
                publication_reader,
                publication_audit_services,
            )
            captured_repositories.append(channel_release_repository)
            captured_services.append(channel_release_service)
            return FastAPI()

        with (
            patch.dict(
                os.environ,
                {
                    "APP_ENV": "cloud",
                    "DASHBOARD_ACTIONS_ENABLED": "false",
                    "DASHBOARD_OPERATIONS_ENABLED": "false",
                    "DASHBOARD_AUDIT_GCS_BUCKET": "dashboard-audit-bucket",
                    "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
                    "DASHBOARD_IAP_AUDIENCE": "server-audience",
                    "GCP_PROJECT_ID": "marketsignalnote-v2",
                },
                clear=True,
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardArtifactStore.from_default_credentials",
                return_value=FakeArtifactStore(),
            ),
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardAuditStore.from_default_credentials",
                return_value=fake_audit_store,
            ),
            patch.object(
                GcsChannelReleaseStore,
                "from_default_credentials",
                return_value=fake_release_store,
            ) as release_store_factory,
        ):
            build_default_dashboard_app(app_factory)

        self.assertEqual(len(captured_repositories), 1)
        self.assertIsNotNone(captured_repositories[0])
        self.assertIs(captured_repositories[0]._store, fake_release_store)
        self.assertEqual(len(captured_services), 1)
        self.assertIsNotNone(captured_services[0])
        self.assertIs(
            captured_services[0]._dependencies.release_store,
            fake_release_store,
        )
        release_store_factory.assert_called_once_with(
            "briefing-artifacts",
            project_id="marketsignalnote-v2",
        )

    def test_factory_omits_release_services_without_audit_configuration(
        self,
    ) -> None:
        captured_repositories: list[DashboardChannelReleaseRepository | None] = []
        captured_services: list[ChannelReleaseTransitionService | None] = []

        def app_factory(
            repository: CachedDashboardReader,
            action_services: DashboardActionServices,
            content_reader: DashboardContentRepository,
            operation_services: DashboardOperationRouteServices | None,
            publication_reader: DashboardPublicationRepository,
            publication_audit_services: DashboardPublicationAuditServices | None,
            *,
            channel_release_repository: DashboardChannelReleaseRepository | None = None,
            channel_release_service: ChannelReleaseTransitionService | None = None,
        ) -> FastAPI:
            del (
                repository,
                action_services,
                content_reader,
                operation_services,
                publication_reader,
                publication_audit_services,
            )
            captured_repositories.append(channel_release_repository)
            captured_services.append(channel_release_service)
            return FastAPI()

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
            patch(
                "market_briefing.dashboard_app_factory."
                "GcsDashboardArtifactStore.from_default_credentials",
                return_value=FakeArtifactStore(),
            ),
            patch.object(
                GcsChannelReleaseStore,
                "from_default_credentials",
            ) as release_store_factory,
        ):
            build_default_dashboard_app(app_factory)

        self.assertEqual(captured_repositories, [None])
        self.assertEqual(captured_services, [None])
        release_store_factory.assert_not_called()
