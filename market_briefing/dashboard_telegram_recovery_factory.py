from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from secrets import token_urlsafe
from typing import Final, Protocol, TypeGuard, final

from google.auth.exceptions import GoogleAuthError
from pydantic import ImportString, JsonValue, TypeAdapter

from .dashboard_iap import GoogleIapIdentityVerifier
from .dashboard_telegram_recovery_config import (
    RecoveryRuntimeConfig,
    parse_recovery_runtime_config,
)
from .dashboard_telegram_recovery_preview_factory import (
    RequestTimeRecoveryPreviewAuthority,
)
from .dashboard_telegram_recovery_reader import (
    GcsDashboardRecoveryStatusReader,
)
from .dashboard_telegram_recovery_repair_factory import (
    AuditRepairFactoryInputs,
    build_production_audit_repair,
)
from .dashboard_telegram_recovery_runtime import (
    EnvironmentRecoveryTargetResolver,
    HttpxRecoveryTransportFactory,
)
from .dashboard_telegram_recovery_services import (
    DashboardTelegramRecoveryRouteContext,
)
from .telegram_recovery_confirmation import RecoveryConfirmationStore
from .telegram_recovery_confirmation_gcs import (
    GcsRecoveryConfirmationIntentRepository,
)
from .telegram_recovery_coordinator import (
    RecoveryCoordinatorControls,
    RecoveryCoordinatorExecution,
    RecoveryCoordinatorPersistence,
    TelegramRecoveryCoordinator,
)
from .telegram_recovery_coordinator_gcs import GcsRecoveryCoordinatorStore
from .telegram_recovery_evidence_gcs import GcsRecoveryEvidencePointReader
from .telegram_recovery_gcs_boundary import RecoveryGcsConfigurationError
from .telegram_recovery_gcs_documents import RecoveryGcsClient
from .telegram_recovery_gcs_store import GcsTelegramRecoveryStore
from .telegram_recovery_pre_call_gcs import GcsRecoveryPreCallAuditStore
from .telegram_recovery_preview import TelegramRecoveryPreviewService
from .telegram_recovery_reconciliation import (
    TelegramRecoveryReconciliationService,
)
from .telegram_recovery_reconciliation_candidate import (
    TelegramRecoveryReconciliationCandidateService,
)
from .telegram_recovery_reconciliation_gcs import (
    GcsReconciliationIntentRepository,
)
from .telegram_recovery_reconciliation_models import (
    ReconciliationControls,
    ReconciliationSources,
)
from .telegram_recovery_reconciliation_preview import (
    TelegramRecoveryReconciliationPreviewService,
)
from .telegram_recovery_response_evidence_gcs import (
    GcsTransportResponseEvidenceStore,
)
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreUnavailableError,
)

_STORAGE_CLIENT_FACTORY: Final = TypeAdapter(
    ImportString[Callable[[str], RecoveryGcsClient]]
).validate_python("google.cloud.storage:Client")


class RecoveryBundleFactory(Protocol):
    def build(
        self,
        config: RecoveryRuntimeConfig,
        environment: Mapping[str, str],
    ) -> DashboardTelegramRecoveryRouteContext: ...


@final
class ProductionRecoveryBundleFactory:
    """Construct one isolated durable recovery authority bundle per app."""

    def build(
        self,
        config: RecoveryRuntimeConfig,
        environment: Mapping[str, str],
    ) -> DashboardTelegramRecoveryRouteContext:
        client = _STORAGE_CLIENT_FACTORY(config.project_id)
        coordinator_store = GcsRecoveryCoordinatorStore(
            client,
            config.bucket_name,
            prefix=config.prefix,
        )
        evidence = GcsRecoveryEvidencePointReader(client, config.bucket_name)
        confirmations = RecoveryConfirmationStore(
            GcsRecoveryConfirmationIntentRepository(client, config.bucket_name)
        )
        pre_call_audits = GcsRecoveryPreCallAuditStore(
            client,
            config.bucket_name,
        )
        targets = EnvironmentRecoveryTargetResolver(environment, config)
        response_evidence = GcsTransportResponseEvidenceStore(
            client,
            config.bucket_name,
        )
        clock = _utc_now
        coordinator = TelegramRecoveryCoordinator(
            RecoveryCoordinatorPersistence(
                coordinator_store,
                evidence,
                confirmations,
            ),
            RecoveryCoordinatorExecution(
                targets,
                pre_call_audits,
                HttpxRecoveryTransportFactory(clock),
                response_evidence,
            ),
            RecoveryCoordinatorControls(clock),
        )
        previews = TelegramRecoveryPreviewService(
            GcsTelegramRecoveryStore(
                client,
                config.bucket_name,
                prefix=config.prefix,
            ),
            evidence,
            confirmations,
        )
        reconciliation_intents = GcsReconciliationIntentRepository(
            client,
            config.bucket_name,
        )
        reconciliation_sources = ReconciliationSources(
            coordinator_store,
            evidence,
            pre_call_audits,
            response_evidence,
            targets,
        )
        reconciliation_controls = ReconciliationControls(
            clock=clock,
            token_factory=_token,
            event_id_factory=_event_id,
            reconciliation_id_factory=_reconciliation_id,
        )
        repair_candidates, repair_service, audit_store = build_production_audit_repair(
            AuditRepairFactoryInputs(
                client,
                config,
                coordinator_store,
                clock,
                _token,
            )
        )
        return DashboardTelegramRecoveryRouteContext(
            enabled=True,
            iap_audience=config.iap_audience,
            identity_verifier=GoogleIapIdentityVerifier(),
            status_reader=GcsDashboardRecoveryStatusReader(
                coordinator_store,
                audit_store,
            ),
            preview_authority=RequestTimeRecoveryPreviewAuthority(
                coordinator_store,
                targets,
                previews,
            ),
            coordinator=coordinator,
            reconciliation_candidate=TelegramRecoveryReconciliationCandidateService(
                reconciliation_sources
            ),
            reconciliation_preview=TelegramRecoveryReconciliationPreviewService(
                reconciliation_sources,
                reconciliation_intents,
                reconciliation_controls,
            ),
            reconciliation=TelegramRecoveryReconciliationService(
                reconciliation_sources,
                reconciliation_intents,
                reconciliation_controls,
            ),
            audit_repair_candidates=repair_candidates,
            audit_repair=repair_service,
            clock=clock,
            csrf_token=token_urlsafe(32),
            secure_cookies=True,
        )


def build_dashboard_telegram_recovery_context(
    environment: Mapping[str, JsonValue],
    bundle_factory: RecoveryBundleFactory | None = None,
) -> DashboardTelegramRecoveryRouteContext:
    config = parse_recovery_runtime_config(environment)
    if config is None or not _is_string_mapping(environment):
        return DashboardTelegramRecoveryRouteContext.disabled()
    factory = bundle_factory or ProductionRecoveryBundleFactory()
    try:
        return factory.build(config, environment)
    except (
        GoogleAuthError,
        OSError,
        RecoveryGcsConfigurationError,
        RecoveryStoreConflictError,
        RecoveryStoreUnavailableError,
    ):
        return DashboardTelegramRecoveryRouteContext.disabled()


def _is_string_mapping(
    environment: Mapping[str, JsonValue],
) -> TypeGuard[Mapping[str, str]]:
    return all(isinstance(value, str) for value in environment.values())


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _token() -> str:
    return token_urlsafe(32)


def _event_id() -> str:
    return token_urlsafe(24)


def _reconciliation_id() -> str:
    return token_urlsafe(24)
