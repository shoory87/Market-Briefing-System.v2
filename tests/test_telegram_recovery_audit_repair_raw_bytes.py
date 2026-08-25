from __future__ import annotations

import unittest
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import final

from market_briefing.telegram_recovery_audit_repair_candidate import (
    TelegramRecoveryAuditRepairCandidateService,
    audit_repair_candidate_reference,
)
from market_briefing.telegram_recovery_audit_repair_models import (
    AuditRepairConfirmRequest,
    AuditRepairControls,
    AuditRepairResultStatus,
)
from market_briefing.telegram_recovery_audit_repair_service import (
    TelegramRecoveryAuditRepairService,
)
from tests.telegram_recovery_audit_repair_support import (
    ACTOR,
    CASE_ID,
    NOW,
    TOKEN,
    MemoryAuditRepairBackend,
    MemoryEventStore,
    MemoryIntentStore,
    MemoryReceiptStore,
)


@final
class AuditRepairRawByteSecurityTests(unittest.TestCase):
    def test_source_raw_byte_drift_fails_before_claim_or_mutation(self) -> None:
        for mutation in _source_mutations():
            with self.subTest(mutation=mutation.name):
                self._assert_drift_rejected(mutation, failure=False)

    def test_failure_raw_byte_drift_fails_before_claim_or_mutation(self) -> None:
        for mutation in _failure_mutations():
            with self.subTest(mutation=mutation.name):
                self._assert_drift_rejected(mutation, failure=True)

    def _assert_drift_rejected(
        self, mutation: _PayloadMutation, *, failure: bool
    ) -> None:
        # Given
        backend, candidates, service = _rig()
        candidate = candidates.read(CASE_ID).candidate
        assert candidate is not None
        reference = audit_repair_candidate_reference(candidate.binding)
        preview = service.preview(CASE_ID, ACTOR, reference)
        assert preview is not None
        if failure:
            point = backend.failures[0]
            backend.failures[0] = replace(point, payload=mutation.apply(point.payload))
        else:
            point = backend.audits[-1]
            backend.audits[-1] = replace(point, payload=mutation.apply(point.payload))

        # When
        result = service.confirm(
            AuditRepairConfirmRequest(
                case_id=CASE_ID,
                actor_subject=ACTOR,
                candidate_reference=reference,
                token=preview.confirmation_token,
            )
        )

        # Then
        self.assertIn(
            result.status,
            (
                AuditRepairResultStatus.STALE,
                AuditRepairResultStatus.UNAVAILABLE,
            ),
        )
        self.assertEqual(len(backend.claims), 0)
        self.assertEqual(_repair_count(backend), 0)
        self.assertEqual(len(backend.receipts), 0)
        self.assertFalse(result.telegram_call_performed)


@dataclass(frozen=True, slots=True)
class _PayloadMutation:
    name: str
    apply: Callable[[bytes], bytes]


def _rig() -> tuple[
    MemoryAuditRepairBackend,
    TelegramRecoveryAuditRepairCandidateService,
    TelegramRecoveryAuditRepairService,
]:
    backend = MemoryAuditRepairBackend()
    candidates = TelegramRecoveryAuditRepairCandidateService(backend)
    service = TelegramRecoveryAuditRepairService(
        candidates,
        MemoryIntentStore(backend),
        MemoryEventStore(backend),
        MemoryReceiptStore(backend),
        AuditRepairControls(lambda: NOW, lambda: TOKEN),
    )
    return backend, candidates, service


def _repair_count(backend: MemoryAuditRepairBackend) -> int:
    return sum(point.document.audit_kind.value == "REPAIR" for point in backend.audits)


def _source_mutations() -> tuple[_PayloadMutation, ...]:
    return (
        _PayloadMutation("whitespace", lambda payload: payload + b" "),
        _PayloadMutation("payload_hash_mismatch", lambda payload: payload + b"\r"),
        _PayloadMutation("field_order", _reorder_source_header),
        _PayloadMutation(
            "changed_field_stale_model",
            lambda payload: payload.replace(
                b'"reason_code":null', b'"reason_code":"tampered"'
            ),
        ),
        _PayloadMutation(
            "duplicate_key",
            lambda payload: payload.replace(
                b'{"schema_version":',
                b'{"schema_version":"telegram_recovery_audit_event.v1","schema_version":',
                1,
            ),
        ),
        _PayloadMutation("malformed", lambda _: b"{"),
    )


def _failure_mutations() -> tuple[_PayloadMutation, ...]:
    return (
        _PayloadMutation("whitespace", lambda payload: payload + b"\n"),
        _PayloadMutation("payload_hash_mismatch", lambda payload: payload + b"\t"),
        _PayloadMutation("field_order", _reorder_failure_header),
        _PayloadMutation(
            "changed_field_stale_model",
            lambda payload: payload.replace(
                b'"failure_code":"audit_store_outage"',
                b'"failure_code":"audit_record_missing"',
            ),
        ),
        _PayloadMutation(
            "duplicate_key",
            lambda payload: payload.replace(
                b'{"schema_version":',
                b'{"schema_version":"telegram_recovery_audit_failure.v1","schema_version":',
                1,
            ),
        ),
        _PayloadMutation("malformed", lambda _: b"["),
    )


def _reorder_source_header(payload: bytes) -> bytes:
    prefix = b'{"schema_version":"telegram_recovery_audit_event.v1",'
    marker = b'"audit_event_id":"'
    if not payload.startswith(prefix + marker):
        raise AssertionError("unexpected source fixture encoding")
    identifier_end = payload.index(b'",', len(prefix + marker)) + 2
    identifier = payload[len(prefix) : identifier_end]
    return b"{" + identifier + prefix[1:] + payload[identifier_end:]


def _reorder_failure_header(payload: bytes) -> bytes:
    prefix = b'{"schema_version":"telegram_recovery_audit_failure.v1",'
    marker = b'"failure_id":"'
    if not payload.startswith(prefix + marker):
        raise AssertionError("unexpected failure fixture encoding")
    identifier_end = payload.index(b'",', len(prefix + marker)) + 2
    identifier = payload[len(prefix) : identifier_end]
    return b"{" + identifier + prefix[1:] + payload[identifier_end:]
