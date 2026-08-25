from __future__ import annotations

from .dashboard_telegram_recovery_deployment_models import (
    TelegramRecoveryDeploymentContext,
)
from .dashboard_telegram_recovery_enable_scripts import (
    build_recovery_deployment_enable_script as _build_deployment_enable,
)
from .dashboard_telegram_recovery_rollback_scripts import (
    build_recovery_rollback_script as _build_rollback,
)
from .dashboard_telegram_recovery_secret_scripts import (
    build_recovery_secret_bindings_script as _build_secret_bindings,
)


def build_recovery_secret_bindings_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    return _build_secret_bindings(context)


def build_recovery_deployment_enable_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    return _build_deployment_enable(context)


def build_recovery_rollback_script(
    context: TelegramRecoveryDeploymentContext,
) -> str:
    return _build_rollback(context)
