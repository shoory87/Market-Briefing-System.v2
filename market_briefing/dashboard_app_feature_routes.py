from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, TypeAlias, TypeGuard

from fastapi import FastAPI
from fastapi.templating import Jinja2Templates

from .dashboard_action_routes import (
    DashboardActionRouteContext,
    DashboardActionServices,
    register_action_routes,
)
from .dashboard_app_core_routes import DashboardReader
from .dashboard_channel_release_confirmation import ChannelReleaseTransitionService
from .dashboard_channel_release_routes import (
    DashboardChannelReleaseRouteContext,
    register_channel_release_routes,
)
from .dashboard_channel_releases import DashboardChannelReleaseRepository
from .dashboard_history import DashboardHistoryService
from .dashboard_history_routes import (
    DashboardHistoryRouteContext,
    register_history_routes,
)
from .dashboard_instagram import DashboardInstagramBundle
from .dashboard_instagram_routes import register_instagram_routes
from .dashboard_labels import (
    BRIEFING_LABELS,
    DELIVERY_LABELS,
    DURABLE_LABELS,
    PIPELINE_LABELS,
    STATUS_LABELS,
    TELEGRAM_LABELS,
)
from .dashboard_operation_routes import (
    DashboardOperationRouteContext,
    DashboardOperationRouteServices,
    register_operation_routes,
)
from .dashboard_publication_audit import DashboardPublicationAuditServices
from .dashboard_publication_routes import (
    DashboardPublicationReader,
    DashboardPublicationRouteContext,
    register_publication_routes,
)
from .dashboard_publications import DashboardPublicationIdentity
from .dashboard_subscriber_routes import (
    DashboardSubscriberRouteContext,
    register_dashboard_subscriber_routes,
)
from .dashboard_telegram_recovery_routes import (
    DashboardTelegramRecoveryRouteContext,
    register_dashboard_telegram_recovery_routes,
)
from .dashboard_telegram_recovery_ui_routes import (
    DashboardTelegramRecoveryUiContext,
    register_dashboard_telegram_recovery_ui_routes,
)
from .dashboard_youtube import DashboardYouTubeBundle, DashboardYouTubeError
from .dashboard_youtube_routes import register_youtube_routes


class _InstagramCapablePublicationReader(DashboardPublicationReader, Protocol):
    def load_instagram(
        self,
        identity: DashboardPublicationIdentity,
    ) -> DashboardInstagramBundle: ...

    def read_instagram_asset(
        self,
        identity: DashboardPublicationIdentity,
        asset_id: str,
    ) -> bytes: ...


class _YouTubeCapablePublicationReader(DashboardPublicationReader, Protocol):
    def load_youtube(
        self,
        identity: DashboardPublicationIdentity,
    ) -> DashboardYouTubeBundle: ...

    def read_youtube_asset_from_bundle(
        self,
        bundle: DashboardYouTubeBundle,
        asset_id: str,
    ) -> bytes: ...


@dataclass(frozen=True, slots=True)
class DashboardFeatureRouteContext:
    templates: Jinja2Templates
    repository: DashboardReader
    action_services: DashboardActionServices | None
    operation_services: DashboardOperationRouteServices | None
    publication_reader: DashboardPublicationReader | None
    publication_audit_services: DashboardPublicationAuditServices | None
    subscriber_routes: DashboardSubscriberRouteContext | None
    channel_release_repository: DashboardChannelReleaseRepository | None
    channel_release_service: ChannelReleaseTransitionService | None
    telegram_recovery: DashboardTelegramRecoveryRouteContext | None


YouTubeAvailability: TypeAlias = Callable[[DashboardPublicationIdentity], bool]


def register_dashboard_feature_routes(
    app: FastAPI,
    context: DashboardFeatureRouteContext,
) -> None:
    if context.action_services is not None:
        register_action_routes(
            app,
            DashboardActionRouteContext(
                templates=context.templates,
                repository=context.repository,
                services=context.action_services,
                briefing_labels=BRIEFING_LABELS,
            ),
        )
    if context.operation_services is not None:
        register_operation_routes(
            app,
            DashboardOperationRouteContext(
                templates=context.templates,
                services=context.operation_services,
                briefing_labels=BRIEFING_LABELS,
            ),
        )
    _register_publication_routes(app, context)
    register_history_routes(
        app,
        DashboardHistoryRouteContext(
            templates=context.templates,
            service=DashboardHistoryService(context.repository),
            briefing_labels=BRIEFING_LABELS,
            status_labels=STATUS_LABELS,
            delivery_labels=DELIVERY_LABELS,
            pipeline_labels=PIPELINE_LABELS,
            telegram_labels=TELEGRAM_LABELS,
            durable_labels=DURABLE_LABELS,
        ),
    )
    if context.subscriber_routes is not None:
        register_dashboard_subscriber_routes(app, context.subscriber_routes)
    if context.telegram_recovery is not None:
        register_dashboard_telegram_recovery_ui_routes(
            app,
            DashboardTelegramRecoveryUiContext(
                context.templates,
                context.telegram_recovery,
            ),
        )
        register_dashboard_telegram_recovery_routes(app, context.telegram_recovery)


def youtube_availability(
    reader: DashboardPublicationReader | None,
    audit_services: DashboardPublicationAuditServices | None,
) -> YouTubeAvailability:
    youtube_reader = reader if reader is not None and _has_youtube(reader) else None

    def available(identity: DashboardPublicationIdentity) -> bool:
        if youtube_reader is None or audit_services is None:
            return False
        try:
            _ = youtube_reader.load_youtube(identity)
        except (DashboardYouTubeError, OSError, ValueError):
            return False
        return True

    return available


def _register_publication_routes(
    app: FastAPI,
    context: DashboardFeatureRouteContext,
) -> None:
    reader = context.publication_reader
    if reader is None:
        return
    active_release_repository = (
        context.channel_release_repository
        if context.channel_release_repository is not None
        and context.channel_release_service is not None
        and context.publication_audit_services is not None
        else None
    )
    register_publication_routes(
        app,
        DashboardPublicationRouteContext(
            templates=context.templates,
            reader=reader,
            briefing_labels=BRIEFING_LABELS,
            audit_services=context.publication_audit_services,
            release_repository=active_release_repository,
        ),
    )
    if (
        active_release_repository is not None
        and context.channel_release_service is not None
        and context.publication_audit_services is not None
    ):
        register_channel_release_routes(
            app,
            DashboardChannelReleaseRouteContext(
                templates=context.templates,
                reader=reader,
                repository=active_release_repository,
                service=context.channel_release_service,
                audit_services=context.publication_audit_services,
                briefing_labels=BRIEFING_LABELS,
            ),
        )
    if _has_instagram(reader):
        register_instagram_routes(
            app,
            templates=context.templates,
            reader=reader,
            audit_services=context.publication_audit_services,
        )
    if context.publication_audit_services is not None and _has_youtube(reader):
        register_youtube_routes(
            app,
            templates=context.templates,
            reader=reader,
            audit_services=context.publication_audit_services,
        )


def _has_instagram(
    reader: DashboardPublicationReader,
) -> TypeGuard[_InstagramCapablePublicationReader]:
    return all(
        callable(getattr(reader, name, None))
        for name in ("load_instagram", "read_instagram_asset")
    )


def _has_youtube(
    reader: DashboardPublicationReader,
) -> TypeGuard[_YouTubeCapablePublicationReader]:
    return all(
        callable(getattr(reader, name, None))
        for name in ("load_youtube", "read_youtube_asset_from_bundle")
    )
