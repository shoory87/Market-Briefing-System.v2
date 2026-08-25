from __future__ import annotations

from typing import final

from .dashboard_telegram_recovery_status import (
    DashboardRecoveryStatus,
    build_dashboard_recovery_status,
)
from .telegram_recovery_audit_builders import build_event_audit_document
from .telegram_recovery_audit_models import RecoveryAuditEventDocument
from .telegram_recovery_audit_projection import project_recovery_case
from .telegram_recovery_audit_store import (
    GcsRecoveryAuditStore,
    RecoveryAuditStoreUnavailableError,
)
from .telegram_recovery_coordinator_store import RecoveryCoordinatorStore
from .telegram_recovery_identities import CaseId
from .telegram_recovery_store import (
    RecoveryStoreConflictError,
    RecoveryStoreNotFoundError,
    RecoveryStoreUnavailableError,
)


@final
class GcsDashboardRecoveryStatusReader:
    """Project only exact durable aggregate and canonical audit point reads."""

    def __init__(
        self,
        store: RecoveryCoordinatorStore,
        audits: GcsRecoveryAuditStore,
    ) -> None:
        self._store = store
        self._audits = audits

    def list_statuses(self) -> tuple[DashboardRecoveryStatus, ...]:
        catalog = self._store.read_catalog().catalog
        case_ids = tuple(item.case_id for item in catalog.cases)
        if case_ids != tuple(sorted(case_ids)) or len(case_ids) != len(set(case_ids)):
            raise RecoveryStoreUnavailableError("recovery_catalog_invalid")
        return tuple(self._read_existing(case_id) for case_id in case_ids)

    def read_status(self, case_id: CaseId) -> DashboardRecoveryStatus | None:
        catalog = self._store.read_catalog().catalog
        case_ids = tuple(item.case_id for item in catalog.cases)
        if case_ids != tuple(sorted(case_ids)) or len(case_ids) != len(set(case_ids)):
            raise RecoveryStoreUnavailableError("recovery_catalog_invalid")
        if case_id not in case_ids:
            return None
        return self._read_existing(case_id)

    def _read_existing(self, case_id: CaseId) -> DashboardRecoveryStatus:
        stored = self._store.read_case(case_id)
        envelope = stored.envelope
        documents: list[RecoveryAuditEventDocument] = []
        try:
            for event in envelope.events:
                expected = build_event_audit_document(event)
                documents.append(self._audits.read(case_id, expected.audit_event_id))
        except (
            RecoveryAuditStoreUnavailableError,
            RecoveryStoreConflictError,
            RecoveryStoreNotFoundError,
            RecoveryStoreUnavailableError,
        ):
            documents = []
        return build_dashboard_recovery_status(
            project_recovery_case(envelope, tuple(documents))
        )
