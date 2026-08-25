from __future__ import annotations

from collections.abc import Mapping
from typing import final

from market_briefing.dashboard_telegram_recovery_config import RecoveryRuntimeConfig
from market_briefing.dashboard_telegram_recovery_services import (
    DashboardTelegramRecoveryRouteContext,
)
from market_briefing.telegram_recovery_target_capture import RecoveryTargetCapture
from tests.dashboard_telegram_recovery_candidate_support import (
    FakeReconciliationCandidate,
)
from tests.telegram_recovery_dashboard_fixture_support import (
    FIXTURE_CSRF,
    FIXTURE_NOW,
    FixtureCoordinator,
    FixtureIdentityVerifier,
    FixtureReconciliation,
    FixtureRecoveryBackend,
)


def complete_recovery_environment() -> dict[str, str]:
    return {
        "APP_ENV": "cloud",
        "DASHBOARD_ACTIONS_ENABLED": "false",
        "DASHBOARD_OPERATIONS_ENABLED": "false",
        "DASHBOARD_AUDIT_GCS_BUCKET": "dashboard-audit-bucket",
        "DASHBOARD_GCS_BUCKET": "briefing-artifacts",
        "DASHBOARD_IAP_AUDIENCE": "/projects/123/global/backendServices/456",
        "GCP_PROJECT_ID": "marketsignalnote-v2",
        "TELEGRAM_PARTIAL_RECOVERY_ENABLED": "true",
        "TELEGRAM_PARTIAL_RECOVERY_GCS_BUCKET": "briefing-artifacts",
        "TELEGRAM_PARTIAL_RECOVERY_GCS_PREFIX": "telegram_recovery/",
        "TELEGRAM_PARTIAL_RECOVERY_BOT_TOKEN_SOURCE": "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_PARTIAL_RECOVERY_CHAT_ID_SOURCE": "TELEGRAM_CHAT_ID",
        "TELEGRAM_PARTIAL_RECOVERY_THREAD_ID_SOURCE": "TELEGRAM_MESSAGE_THREAD_ID",
        "TELEGRAM_PARTIAL_RECOVERY_TIMEOUT_SOURCE": "TELEGRAM_TIMEOUT_SECONDS",
        "TELEGRAM_BOT_TOKEN": "request-time-bot-value",
        "TELEGRAM_CHAT_ID": "-1001234567890",
        "TELEGRAM_MESSAGE_THREAD_ID": "77",
        "TELEGRAM_TIMEOUT_SECONDS": "7",
    }


@final
class OutageResolver:
    def __init__(self) -> None:
        self.calls: int = 0

    def resolve(self) -> RecoveryTargetCapture:
        self.calls += 1
        raise OSError("raw-secret-marker")


@final
class ExecutableBundleFactory:
    def __init__(self) -> None:
        self.builds: int = 0

    def build(
        self,
        config: RecoveryRuntimeConfig,
        environment: Mapping[str, str],
    ) -> DashboardTelegramRecoveryRouteContext:
        del config, environment
        self.builds += 1
        backend = FixtureRecoveryBackend()
        return DashboardTelegramRecoveryRouteContext(
            enabled=True,
            iap_audience="fixture-audience",
            identity_verifier=FixtureIdentityVerifier(backend.ledger),
            status_reader=backend,
            preview_authority=backend,
            coordinator=FixtureCoordinator(backend),
            reconciliation_candidate=FakeReconciliationCandidate(),
            reconciliation_preview=backend,
            reconciliation=FixtureReconciliation(backend),
            clock=lambda: FIXTURE_NOW,
            csrf_token=FIXTURE_CSRF,
            secure_cookies=False,
        )


@final
class FreshBundleFactory:
    def __init__(self) -> None:
        self.builds: int = 0

    def build(
        self,
        config: RecoveryRuntimeConfig,
        environment: Mapping[str, str],
    ) -> DashboardTelegramRecoveryRouteContext:
        del config, environment
        self.builds += 1
        return DashboardTelegramRecoveryRouteContext(enabled=True)
