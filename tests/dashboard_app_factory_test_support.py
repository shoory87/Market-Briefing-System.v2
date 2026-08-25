from __future__ import annotations

from typing import final

from fastapi import FastAPI

from market_briefing.dashboard_action_routes import DashboardActionServices
from market_briefing.dashboard_cache import CachedDashboardReader
from market_briefing.dashboard_channel_release_confirmation import (
    ChannelReleaseTransitionService,
)
from market_briefing.dashboard_channel_releases import (
    DashboardChannelReleaseRepository,
)
from market_briefing.dashboard_content import DashboardContentRepository
from market_briefing.dashboard_dry_run import DryRunPlan
from market_briefing.dashboard_iap import IapIdentity
from market_briefing.dashboard_operation_routes import (
    DashboardOperationRouteServices,
)
from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditEvent,
    DashboardPublicationAuditServices,
)
from market_briefing.dashboard_publications import DashboardPublicationRepository
from market_briefing.dashboard_telegram_recovery_services import (
    DashboardTelegramRecoveryRouteContext,
)


@final
class EmptyDashboardArtifactStore:
    def list_keys(self, prefix: str) -> tuple[str, ...]:
        del prefix
        return ()

    def read_text(self, key: str) -> str:
        raise KeyError(key)


@final
class RecordingPublicationAuditStore:
    def __init__(self) -> None:
        self.events: list[DashboardPublicationAuditEvent] = []

    def append(self, event: DashboardPublicationAuditEvent) -> None:
        self.events.append(event)


@final
class FakeIapVerifier:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def verify(self, token: str, audience: str) -> IapIdentity:
        self.calls.append((token, audience))
        return IapIdentity("factory-subject", "factory@example.test")


@final
class FakeDryRunLauncher:
    def __init__(self) -> None:
        self.plans: list[DryRunPlan] = []

    def launch(self, plan: DryRunPlan) -> str:
        self.plans.append(plan)
        return "operations/factory-dry-run"


@final
class CapturingDashboardAppFactory:
    def __init__(self) -> None:
        self.publication_audit_services: DashboardPublicationAuditServices | None = None
        self.telegram_recovery: DashboardTelegramRecoveryRouteContext | None = None

    def __call__(
        self,
        repository: CachedDashboardReader,
        action_services: DashboardActionServices,
        content_reader: DashboardContentRepository,
        operation_services: DashboardOperationRouteServices | None,
        publication_reader: DashboardPublicationRepository,
        publication_audit_services: DashboardPublicationAuditServices | None,
        *,
        channel_release_repository: DashboardChannelReleaseRepository | None = None,
        channel_release_service: ChannelReleaseTransitionService | None = None,
        telegram_recovery: DashboardTelegramRecoveryRouteContext | None = None,
    ) -> FastAPI:
        del (
            repository,
            action_services,
            content_reader,
            operation_services,
            publication_reader,
            channel_release_repository,
            channel_release_service,
        )
        self.publication_audit_services = publication_audit_services
        self.telegram_recovery = telegram_recovery
        return FastAPI()
