from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from .dashboard_telegram_recovery_config import RecoveryRuntimeConfig
from .telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
)
from .telegram_recovery_audit_repair_gcs import (
    GcsAuditRepairEvidenceReader,
    GcsAuditRepairIntentRepository,
)
from .telegram_recovery_audit_repair_models import AuditRepairControls
from .telegram_recovery_audit_repair_receipt_gcs import (
    GcsAuditRepairReceiptStore,
)
from .telegram_recovery_audit_repair_service import (
    TelegramRecoveryAuditRepairService,
)
from .telegram_recovery_audit_store import GcsRecoveryAuditStore
from .telegram_recovery_coordinator_store import RecoveryCoordinatorStore
from .telegram_recovery_gcs_documents import RecoveryGcsClient


@dataclass(frozen=True, slots=True)
class AuditRepairFactoryInputs:
    client: RecoveryGcsClient
    config: RecoveryRuntimeConfig
    coordinator: RecoveryCoordinatorStore
    clock: Callable[[], datetime]
    token_factory: Callable[[], str]


def build_production_audit_repair(
    inputs: AuditRepairFactoryInputs,
) -> tuple[
    TelegramRecoveryAuditRepairCandidateService,
    TelegramRecoveryAuditRepairService,
    GcsRecoveryAuditStore,
]:
    audit_store = GcsRecoveryAuditStore(
        inputs.client,
        inputs.config.bucket_name,
    )
    candidates = TelegramRecoveryAuditRepairCandidateService(
        GcsAuditRepairEvidenceReader(
            inputs.coordinator,
            inputs.client,
            inputs.config.bucket_name,
        )
    )
    service = TelegramRecoveryAuditRepairService(
        candidates,
        GcsAuditRepairIntentRepository(
            inputs.client,
            inputs.config.bucket_name,
        ),
        audit_store,
        GcsAuditRepairReceiptStore(
            inputs.client,
            inputs.config.bucket_name,
        ),
        AuditRepairControls(inputs.clock, inputs.token_factory),
    )
    return candidates, service, audit_store
