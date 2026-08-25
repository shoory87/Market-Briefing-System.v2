from __future__ import annotations

from threading import Lock
from typing import final

from .telegram_recovery_response_evidence import (
    StoredTransportResponseEvidence,
    TransportResponseEvidence,
    TransportResponseEvidenceConflictError,
    TransportResponseEvidenceIdentity,
    TransportResponseEvidenceUnavailableError,
    encode_transport_response_evidence,
    stored_transport_response_evidence,
)
from .telegram_recovery_store import StorageGeneration


@final
class MemoryTransportResponseEvidenceStore:
    """Thread-safe create-only fake with exact point reads and fault injection."""

    def __init__(self) -> None:
        self._values: dict[
            TransportResponseEvidenceIdentity, StoredTransportResponseEvidence
        ] = {}
        self._next_generation = 1
        self._lock = Lock()
        self.create_outage = False
        self.read_outage = False
        self.create_calls = 0
        self.read_calls = 0

    def create(
        self, evidence: TransportResponseEvidence
    ) -> StoredTransportResponseEvidence:
        with self._lock:
            self.create_calls += 1
            if self.create_outage:
                raise TransportResponseEvidenceUnavailableError("create")
            current = self._values.get(evidence.identity)
            if current is not None:
                if encode_transport_response_evidence(
                    current.evidence
                ) == encode_transport_response_evidence(evidence):
                    return current
                raise TransportResponseEvidenceConflictError(evidence.identity)
            stored = stored_transport_response_evidence(
                evidence, StorageGeneration(str(self._next_generation))
            )
            self._next_generation += 1
            self._values[evidence.identity] = stored
            return stored

    def read(
        self, identity: TransportResponseEvidenceIdentity
    ) -> StoredTransportResponseEvidence | None:
        with self._lock:
            self.read_calls += 1
            if self.read_outage:
                raise TransportResponseEvidenceUnavailableError("read")
            return self._values.get(identity)
