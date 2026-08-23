from __future__ import annotations

import os
from pathlib import Path
from typing import Protocol

from fastapi import FastAPI

from .dashboard_action_catalog import IncidentActionCatalog
from .dashboard_action_routes import DashboardActionServices
from .dashboard_cache import CachedDashboardReader
from .dashboard_cloud_run import CloudRunDryRunLauncher
from .dashboard_confirmation import ConfirmationStore
from .dashboard_content import DashboardContentRepository
from .dashboard_dry_run import DashboardDryRunCoordinator
from .dashboard_gcp_executor import GcpDashboardOperationExecutor
from .dashboard_gcp_inventory import GcpDashboardRuntimeInventory
from .dashboard_gcs_audit import GcsDashboardAuditStore
from .dashboard_gcs_store import GcsDashboardArtifactStore
from .dashboard_iap import GoogleIapIdentityVerifier
from .dashboard_live_eligibility import DashboardLiveEligibilityGate
from .dashboard_operation_executor import DashboardOperationCoordinator
from .dashboard_operation_routes import DashboardOperationRouteServices
from .dashboard_publication_audit import DashboardPublicationAuditServices
from .dashboard_repository import DashboardRunRepository
from .dashboard_publications import DashboardPublicationRepository
from .dashboard_channel_release_confirmation import (
    ChannelReleaseConfirmationStore,
    ChannelReleaseTransitionDependencies,
    ChannelReleaseTransitionService,
)
from .dashboard_channel_release_audit import DashboardChannelReleaseAuditStore
from .dashboard_channel_releases import (
    DashboardChannelReleaseRepository,
)
from .dashboard_channel_release_storage import GcsChannelReleaseStore
from .errors import MarketBriefingError
from .market_calendar import load_market_calendar


_PACKAGE_DIR = Path(__file__).resolve().parent


class DashboardAppConfigError(MarketBriefingError):
    """Raised when an enabled Dashboard service lacks required safe config."""


class DashboardAppFactory(Protocol):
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
    ) -> FastAPI: ...


def build_default_dashboard_app(
    app_factory: DashboardAppFactory,
) -> FastAPI:
    _validate_cloud_publication_security_config()
    bucket_name = os.environ.get(
        "DASHBOARD_GCS_BUCKET",
        "marketsignalnote-v2-briefing-artifacts",
    )
    root_prefix = os.environ.get("DASHBOARD_GCS_PREFIX", "scheduled_outputs")
    project_id = os.environ.get("GCP_PROJECT_ID", "").strip() or None
    store = GcsDashboardArtifactStore.from_default_credentials(
        bucket_name,
        project_id=project_id,
    )
    catalog = IncidentActionCatalog.from_file(
        _PACKAGE_DIR.parent / "configs" / "incident_action_catalog.example.json"
    )
    reader = CachedDashboardReader(DashboardRunRepository(store, root_prefix))
    publication_audit_services = _default_publication_audit_services()
    publication_reader = DashboardPublicationRepository(
        store,
        os.environ.get(
            "DASHBOARD_PUBLICATION_GCS_PREFIX",
            "publications",
        ),
    )
    base_args = (
        reader,
        _default_action_services(catalog, publication_audit_services),
        DashboardContentRepository(store, root_prefix),
        _default_operation_services(reader, publication_audit_services),
        publication_reader,
        publication_audit_services,
    )
    release_services = _default_channel_release_services(
        bucket_name,
        publication_reader,
        publication_audit_services,
    )
    if release_services is None:
        return app_factory(*base_args)
    release_repository, release_service = release_services
    return app_factory(
        *base_args,
        channel_release_repository=release_repository,
        channel_release_service=release_service,
    )


def _default_channel_release_services(
    bucket_name: str,
    publication_reader: DashboardPublicationRepository,
    audit_services: DashboardPublicationAuditServices | None,
) -> tuple[DashboardChannelReleaseRepository, ChannelReleaseTransitionService] | None:
    if (
        audit_services is None
        or not isinstance(
            audit_services.audit_store,
            DashboardChannelReleaseAuditStore,
        )
    ):
        return None
    project_id = os.environ.get("GCP_PROJECT_ID", "").strip() or None
    release_store = GcsChannelReleaseStore.from_default_credentials(
        bucket_name,
        project_id=project_id,
    )
    repository = DashboardChannelReleaseRepository(release_store)
    service = ChannelReleaseTransitionService(
        ChannelReleaseTransitionDependencies(
            publication_reader=publication_reader,
            release_store=release_store,
            confirmation_store=ChannelReleaseConfirmationStore(),
            audit_store=audit_services.audit_store,
        )
    )
    return repository, service


def _default_publication_audit_services(
) -> DashboardPublicationAuditServices | None:
    audit_bucket = os.environ.get("DASHBOARD_AUDIT_GCS_BUCKET", "").strip()
    if not audit_bucket:
        return None
    project_id = (
        os.environ.get("GCP_PROJECT_ID", "marketsignalnote-v2").strip()
        or "marketsignalnote-v2"
    )
    return DashboardPublicationAuditServices(
        identity_verifier=GoogleIapIdentityVerifier(),
        audit_store=GcsDashboardAuditStore.from_default_credentials(
            audit_bucket,
            project_id=project_id,
        ),
    )


def _validate_cloud_publication_security_config() -> None:
    if os.environ.get("APP_ENV", "").strip().lower() != "cloud":
        return
    if not os.environ.get("DASHBOARD_AUDIT_GCS_BUCKET", "").strip():
        raise DashboardAppConfigError(
            "dashboard_audit_gcs_bucket_required"
        )
    if not os.environ.get("DASHBOARD_IAP_AUDIENCE", "").strip():
        raise DashboardAppConfigError("dashboard_iap_audience_required")


def _default_action_services(
    catalog: IncidentActionCatalog,
    audit_services: DashboardPublicationAuditServices | None = None,
) -> DashboardActionServices:
    if os.environ.get("DASHBOARD_ACTIONS_ENABLED", "false").lower() != "true":
        return DashboardActionServices(catalog=catalog, coordinator=None)
    if audit_services is None:
        raise DashboardAppConfigError(
            "dashboard_audit_gcs_bucket_required"
        )
    project_id = os.environ.get("GCP_PROJECT_ID", "marketsignalnote-v2")
    region = os.environ.get("GCP_REGION", "asia-northeast3")
    return DashboardActionServices(
        catalog=catalog,
        coordinator=DashboardDryRunCoordinator(
            audit_services.audit_store,
            CloudRunDryRunLauncher.from_default_credentials(project_id, region),
        ),
        identity_verifier=audit_services.identity_verifier,
    )


def _default_operation_services(
    reader: CachedDashboardReader,
    audit_services: DashboardPublicationAuditServices | None = None,
) -> DashboardOperationRouteServices | None:
    if (
        os.environ.get("DASHBOARD_OPERATIONS_ENABLED", "false").lower()
        != "true"
    ):
        return None
    if audit_services is None:
        raise DashboardAppConfigError(
            "dashboard_audit_gcs_bucket_required"
        )
    project_id = os.environ.get("GCP_PROJECT_ID", "marketsignalnote-v2")
    region = os.environ.get("GCP_REGION", "asia-northeast3")
    inventory = GcpDashboardRuntimeInventory.from_default_credentials(
        project_id=project_id,
        region=region,
    )
    coordinator = DashboardOperationCoordinator(
        inventory=inventory,
        audit_store=audit_services.audit_store,
        executor=GcpDashboardOperationExecutor.from_default_credentials(
            project_id=project_id,
            region=region,
        ),
        confirmation_store=ConfirmationStore(),
        live_eligibility=DashboardLiveEligibilityGate(
            repository=reader,
            market_calendar=load_market_calendar(
                _PACKAGE_DIR.parent
                / "configs"
                / "market_calendar.example.json"
            ),
        ),
    )
    return DashboardOperationRouteServices(
        inventory=inventory,
        coordinator=coordinator,
        identity_verifier=audit_services.identity_verifier,
    )
