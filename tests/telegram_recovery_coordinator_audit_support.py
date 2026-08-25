from __future__ import annotations

from threading import Lock

from market_briefing.telegram_recovery_audit import (
    RecoveryPreCallAuditError,
    RecoveryPreCallAuditEvent,
    RecoveryTargetCheckPassed,
    RecoveryTargetCheckStarted,
    RecoveryTransportCallStarted,
)
from market_briefing.telegram_recovery_identities import CaseId


class MemoryPreCallAuditStore:
    """Mutable create-only audit fake with exact replay acceptance."""

    def __init__(self) -> None:
        self.values: dict[str, RecoveryPreCallAuditEvent] = {}
        self.target_starts: dict[str, RecoveryTargetCheckStarted] = {}
        self.target_passes: dict[str, RecoveryTargetCheckPassed] = {}
        self.call_starts: dict[str, RecoveryTransportCallStarted] = {}
        self.outages: int = 0
        self.target_poison_read_outages: int = 0
        self.target_start_write_outages: int = 0
        self.target_start_read_outages: int = 0
        self.target_pass_write_outages: int = 0
        self.target_pass_read_outages: int = 0
        self.call_start_write_outages: int = 0
        self.call_start_read_outages: int = 0
        self.calls: int = 0
        self._lock: Lock = Lock()

    def append_pre_call(self, event: RecoveryPreCallAuditEvent) -> None:
        with self._lock:
            self.calls += 1
            if self.outages > 0:
                self.outages -= 1
                raise RecoveryPreCallAuditError("pre_call_audit_unavailable")
            existing = self.values.get(event.audit_id)
            if existing is not None and existing != event:
                raise RecoveryPreCallAuditError("pre_call_audit_conflict")
            self.values[event.audit_id] = event

    def append_target_check_started(
        self,
        record: RecoveryTargetCheckStarted,
    ) -> None:
        with self._lock:
            if self.target_start_write_outages > 0:
                self.target_start_write_outages -= 1
                raise RecoveryPreCallAuditError("target_check_started_unavailable")
            existing = self.target_starts.get(record.check_id)
            if existing is not None and existing != record:
                raise RecoveryPreCallAuditError("target_check_started_conflict")
            self.target_starts[record.check_id] = record

    def read_target_check_started(
        self,
        check_id: str,
    ) -> RecoveryTargetCheckStarted | None:
        with self._lock:
            if self.target_start_read_outages > 0:
                self.target_start_read_outages -= 1
                raise RecoveryPreCallAuditError("target_check_started_unavailable")
            return self.target_starts.get(check_id)

    def append_target_check_passed(
        self,
        record: RecoveryTargetCheckPassed,
    ) -> None:
        with self._lock:
            if self.target_pass_write_outages > 0:
                self.target_pass_write_outages -= 1
                raise RecoveryPreCallAuditError("target_check_passed_unavailable")
            existing = self.target_passes.get(record.check_id)
            if existing is not None and existing != record:
                raise RecoveryPreCallAuditError("target_check_passed_conflict")
            self.target_passes[record.check_id] = record

    def read_target_check_passed(
        self,
        check_id: str,
    ) -> RecoveryTargetCheckPassed | None:
        with self._lock:
            if self.target_pass_read_outages > 0:
                self.target_pass_read_outages -= 1
                raise RecoveryPreCallAuditError("target_check_passed_unavailable")
            return self.target_passes.get(check_id)

    def read_incomplete_target_check(
        self,
        case_id: CaseId,
    ) -> RecoveryTargetCheckStarted | None:
        with self._lock:
            if self.target_poison_read_outages > 0:
                self.target_poison_read_outages -= 1
                raise RecoveryPreCallAuditError("target_poison_lookup_unavailable")
            for check_id in sorted(self.target_starts):
                started = self.target_starts[check_id]
                passed = self.target_passes.get(check_id)
                if started.case_id == case_id and not _target_check_matches(
                    started,
                    passed,
                ):
                    return started
            return None

    def append_transport_call_started(
        self,
        record: RecoveryTransportCallStarted,
    ) -> None:
        with self._lock:
            if self.call_start_write_outages > 0:
                self.call_start_write_outages -= 1
                raise RecoveryPreCallAuditError("transport_call_started_unavailable")
            existing = self.call_starts.get(record.call_id)
            if existing is not None and existing != record:
                raise RecoveryPreCallAuditError("transport_call_started_conflict")
            self.call_starts[record.call_id] = record

    def read_transport_call_started(
        self,
        call_id: str,
    ) -> RecoveryTransportCallStarted | None:
        with self._lock:
            if self.call_start_read_outages > 0:
                self.call_start_read_outages -= 1
                raise RecoveryPreCallAuditError("transport_call_started_unavailable")
            return self.call_starts.get(call_id)


def _target_check_matches(
    started: RecoveryTargetCheckStarted,
    passed: RecoveryTargetCheckPassed | None,
) -> bool:
    return (
        passed is not None
        and passed.check_id == started.check_id
        and passed.case_id == started.case_id
        and passed.origin_id == started.origin_id
        and passed.confirmation_digest == started.confirmation_digest
        and passed.logical_revision == started.logical_revision
        and passed.expected_target_fingerprint == started.expected_target_fingerprint
        and passed.observed_target_fingerprint == started.expected_target_fingerprint
        and passed.request_id == started.request_id
        and passed.plan_digest == started.plan_digest
    )
