from __future__ import annotations

from fastapi import FastAPI

from .dashboard_action_routes import DashboardActionServices
from .dashboard_app_core_routes import (
    DashboardContentReader,
    DashboardCoreRouteContext,
    DashboardReader,
    register_dashboard_core_routes,
)
from .dashboard_app_feature_routes import (
    DashboardFeatureRouteContext,
    register_dashboard_feature_routes,
    youtube_availability,
)
from .dashboard_app_shell import DashboardShellFeatures, create_dashboard_shell
from .dashboard_channel_release_confirmation import ChannelReleaseTransitionService
from .dashboard_channel_releases import DashboardChannelReleaseRepository
from .dashboard_operation_routes import DashboardOperationRouteServices
from .dashboard_publication_audit import DashboardPublicationAuditServices
from .dashboard_publication_routes import DashboardPublicationReader
from .dashboard_subscriber_routes import DashboardSubscriberRouteContext
from .dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
)


def create_dashboard_app(
    repository: DashboardReader,
    action_services: DashboardActionServices | None = None,
    content_reader: DashboardContentReader | None = None,
    operation_services: DashboardOperationRouteServices | None = None,
    publication_reader: DashboardPublicationReader | None = None,
    publication_audit_services: DashboardPublicationAuditServices | None = None,
    subscriber_routes: DashboardSubscriberRouteContext | None = None,
    channel_release_repository: DashboardChannelReleaseRepository | None = None,
    channel_release_service: ChannelReleaseTransitionService | None = None,
    telegram_recovery: DashboardTelegramRecoveryRouteContext | None = None,
) -> FastAPI:
    app = FastAPI(title="MarketSignalNote Operations", docs_url=None, redoc_url=None)
    templates = create_dashboard_shell(
        app,
        DashboardShellFeatures(
            operations_available=operation_services is not None,
            publications_available=publication_reader is not None,
            youtube_available=youtube_availability(
                publication_reader,
                publication_audit_services,
            ),
        ),
    )

    register_dashboard_feature_routes(
        app,
        DashboardFeatureRouteContext(
            templates=templates,
            repository=repository,
            action_services=action_services,
            operation_services=operation_services,
            publication_reader=publication_reader,
            publication_audit_services=publication_audit_services,
            subscriber_routes=subscriber_routes,
            channel_release_repository=channel_release_repository,
            channel_release_service=channel_release_service,
            telegram_recovery=telegram_recovery,
        ),
    )

    register_dashboard_core_routes(
        app,
        DashboardCoreRouteContext(templates, repository, content_reader),
    )
    return app


def create_default_dashboard_app() -> FastAPI:
    from .dashboard_app_factory import build_default_dashboard_app

    return build_default_dashboard_app(
        create_dashboard_app,
        wire_recovery_unavailable=True,
    )
