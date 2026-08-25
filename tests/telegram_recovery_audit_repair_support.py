from __future__ import annotations

from datetime import UTC, datetime
from threading import Lock
from typing import final

from market_briefing.telegram_recovery_audit_codec import (
    serialize_audit_document,
    serialize_audit_failure,
)
from market_briefing.telegram_recovery_audit_documents import (
    AuditFailureCode,
    RecoveryAuditEventDocument,
    build_failure_audit_document,
)
from market_briefing.telegram_recovery_audit_repair_models import (
    AuditDocumentPoint,
    AuditFailurePoint,
    AuditRepairEvidence,
    AuditRepairIntent,
    AuditRepairReceipt,
    AuditRepairReceiptPoint,
)
from market_briefing.telegram_recovery_audit_repair_receipt import (
    serialize_audit_repair_receipt,
)
from market_briefing.telegram_recovery_audit_store import (
    RecoveryAuditStoreConflictError,
    RecoveryAuditStoreUnavailableError,
)
from market_briefing.telegram_recovery_identities import CaseId
from market_briefing.telegram_recovery_store import (
    StorageGeneration,
    StoredRecoveryCase,
)
from tests.telegram_recovery_audit_support import complete_audit
from tests.telegram_recovery_test_support import (
    legal_recovery_events,
    recovery_envelope,
)

NOW = datetime(2026, 8, 24, 12, 0, tzinfo=UTC)
CASE_ID = CaseId("case-1")
ACTOR = "accounts.google.com:operator@example.com"
TOKEN = "audit-repair-confirmation-token-123456"


@final
class MemoryAuditRepairBackend:
    """Mutable durable fake shared by independently constructed repair services."""

    def __init__(self) -> None:
        envelope = recovery_envelope(legal_recovery_events())
        documents = complete_audit(envelope.events)
        source = documents[-1]
        failure = build_failure_audit_document(source, AuditFailureCode.STORE_OUTAGE)
        self.stored = StoredRecoveryCase(envelope, StorageGeneration("case-7"))
        self.case_payload = envelope.model_dump_json().encode()
        self.audits = [
            AuditDocumentPoint(
                document,
                StorageGeneration(f"audit-{index}"),
                serialize_audit_document(document),
            )
            for index, document in enumerate(documents, start=1)
        ]
        self.failures = [
            AuditFailurePoint(
                failure,
                StorageGeneration("failure-7"),
                serialize_audit_failure(failure),
            )
        ]
        self.intents: dict[str, AuditRepairIntent] = {}
        self.claims: set[str] = set()
        self.receipts: dict[str, AuditRepairReceiptPoint] = {}
        self.receipt_failures = 0
        self.event_failures = 0
        self.lock = Lock()

    def read(self, case_id: CaseId) -> AuditRepairEvidence:
        if case_id != self.stored.envelope.case_id:
            raise OSError("case unavailable")
        return AuditRepairEvidence(
            self.stored,
            self.case_payload,
            tuple(self.audits),
            tuple(self.failures),
        )

    def create_intent(self, intent: AuditRepairIntent) -> None:
        if intent.token_digest in self.intents:
            raise OSError("intent conflict")
        self.intents[intent.token_digest] = intent

    def create_receipt(self, receipt: AuditRepairReceipt) -> None:
        if self.receipt_failures:
            self.receipt_failures -= 1
            raise OSError("receipt unavailable")
        if receipt.receipt_id in self.receipts:
            raise OSError("receipt conflict")
        self.receipts[receipt.receipt_id] = AuditRepairReceiptPoint(
            receipt,
            StorageGeneration("receipt-1"),
            serialize_audit_repair_receipt(receipt),
        )

    def preload_receipt(self, receipt: AuditRepairReceipt, payload: bytes) -> None:
        self.receipts[receipt.receipt_id] = AuditRepairReceiptPoint(
            receipt,
            StorageGeneration("preloaded-receipt"),
            payload,
        )

    def create_event(self, document: RecoveryAuditEventDocument) -> None:
        if self.event_failures:
            self.event_failures -= 1
            raise RecoveryAuditStoreUnavailableError("event unavailable")
        with self.lock:
            if any(
                point.document.audit_event_id == document.audit_event_id
                for point in self.audits
            ):
                raise RecoveryAuditStoreConflictError("audit conflict")
            self.audits.append(
                AuditDocumentPoint(
                    document,
                    StorageGeneration("repair-1"),
                    serialize_audit_document(document),
                )
            )

    def read_intent(self, token_digest: str) -> AuditRepairIntent | None:
        return self.intents.get(token_digest)

    def read_receipt(self, receipt_id: str) -> AuditRepairReceiptPoint | None:
        return self.receipts.get(receipt_id)

    def read_event(
        self, case_id: CaseId, audit_event_id: str
    ) -> RecoveryAuditEventDocument:
        if case_id != CASE_ID:
            raise OSError("case unavailable")
        for point in self.audits:
            if point.document.audit_event_id == audit_event_id:
                return point.document
        raise RecoveryAuditStoreUnavailableError("event unavailable")

    def claim(self, token_digest: str) -> bool:
        with self.lock:
            if token_digest in self.claims:
                return False
            self.claims.add(token_digest)
            return True


@final
class MemoryIntentStore:
    def __init__(self, backend: MemoryAuditRepairBackend) -> None:
        self._backend = backend

    def create(self, intent: AuditRepairIntent) -> None:
        self._backend.create_intent(intent)

    def read(self, token_digest: str) -> AuditRepairIntent | None:
        return self._backend.read_intent(token_digest)

    def claim(self, token_digest: str) -> bool:
        return self._backend.claim(token_digest)


@final
class MemoryReceiptStore:
    def __init__(self, backend: MemoryAuditRepairBackend) -> None:
        self._backend = backend

    def create(self, receipt: AuditRepairReceipt) -> None:
        self._backend.create_receipt(receipt)

    def read(self, receipt_id: str) -> AuditRepairReceiptPoint | None:
        return self._backend.read_receipt(receipt_id)


@final
class MemoryEventStore:
    def __init__(self, backend: MemoryAuditRepairBackend) -> None:
        self._backend = backend

    def create(self, document: RecoveryAuditEventDocument) -> None:
        self._backend.create_event(document)

    def read(self, case_id: CaseId, audit_event_id: str) -> RecoveryAuditEventDocument:
        return self._backend.read_event(case_id, audit_event_id)
