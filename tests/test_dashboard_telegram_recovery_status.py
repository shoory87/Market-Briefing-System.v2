from __future__ import annotations

import unittest
from dataclasses import FrozenInstanceError

from market_briefing.dashboard_telegram_recovery_status import (
    DashboardRecoveryState,
    build_dashboard_recovery_status,
    summarize_dashboard_recovery_statuses,
)
from market_briefing.telegram_recovery_audit_models import (
    AuditEventKind,
    AuditFailureCode,
    RecoveryAuditFailureDocument,
    build_event_audit_document,
    build_failure_audit_document,
    build_stage_audit_document,
)
from market_briefing.telegram_recovery_audit_projection import (
    AuditIntegrity,
    RecoveryCaseProjection,
    project_recovery_case,
)
from market_briefing.telegram_recovery_events import RecoveryEvent
from tests.telegram_recovery_audit_support import complete_audit
from tests.telegram_recovery_test_support import (
    PART_TWO_AUTHORITY,
    approval_granted,
    approval_requested,
    attempt_prepared,
    attested,
    case_closed,
    lease_acquired,
    legal_recovery_events,
    recovery_envelope,
    retryable_opened_event,
    terminal_opened_event,
    unknown_opened_event,
)


def _project(
    events: tuple[RecoveryEvent, ...],
    failures: tuple[RecoveryAuditFailureDocument, ...] = (),
) -> RecoveryCaseProjection:
    envelope = recovery_envelope(events)
    documents = complete_audit(events)
    return project_recovery_case(envelope, documents, failures)


class DashboardTelegramRecoveryStatusTests(unittest.TestCase):
    def test_dashboard_status_is_frozen_and_contains_only_safe_projection_values(
        self,
    ) -> None:
        # Given
        events = legal_recovery_events()
        projection = _project(events)

        # When
        status = build_dashboard_recovery_status(projection)

        # Then
        self.assertEqual(status.state, DashboardRecoveryState.RECOVERED)
        self.assertEqual(status.integrity, AuditIntegrity.VERIFIED)
        self.assertEqual(status.actor_pseudonym, "actor-aaaaaaaaaaaa")
        self.assertEqual(status.message_ids, (101, 202, 203))
        with self.assertRaises(FrozenInstanceError):
            status.__setattr__("attempt_count", 99)

    def test_metrics_count_every_operational_state_and_reason_exactly(self) -> None:
        # Given
        action_events = (unknown_opened_event(), attested(2))
        executing_events = (
            retryable_opened_event(),
            approval_requested(2, PART_TWO_AUTHORITY),
            approval_granted(3, PART_TWO_AUTHORITY),
            lease_acquired(4, PART_TWO_AUTHORITY),
            attempt_prepared(5, PART_TWO_AUTHORITY),
        )
        retry_events = (retryable_opened_event(),)
        reconciliation_events = (unknown_opened_event(),)
        recovered_events = legal_recovery_events()
        closed_events = (terminal_opened_event(),)
        recovered_documents = tuple(
            build_event_audit_document(event) for event in recovered_events
        )
        failures = (
            build_failure_audit_document(
                recovered_documents[-1], AuditFailureCode.STALE_INTENT
            ),
            build_failure_audit_document(
                recovered_documents[-1], AuditFailureCode.APPEND_CONFLICT
            ),
            build_failure_audit_document(
                recovered_documents[-1], AuditFailureCode.STORE_OUTAGE
            ),
        )
        recovered_audit = complete_audit(recovered_events)
        repair = build_stage_audit_document(recovered_audit[-1], AuditEventKind.REPAIR)
        executing_audit = tuple(
            build_event_audit_document(event) for event in executing_events
        )
        projections = (
            _project(action_events),
            project_recovery_case(recovery_envelope(executing_events), executing_audit),
            _project(retry_events),
            _project(reconciliation_events),
            project_recovery_case(
                recovery_envelope(recovered_events),
                (*recovered_audit, repair),
                failures,
            ),
            _project(closed_events),
        )
        statuses = tuple(build_dashboard_recovery_status(item) for item in projections)

        # When
        metrics = summarize_dashboard_recovery_statuses(statuses)

        # Then
        self.assertEqual(metrics.action_required, 1)
        self.assertEqual(metrics.executing, 1)
        self.assertEqual(metrics.retry_wait, 1)
        self.assertEqual(metrics.reconciliation_required, 1)
        self.assertEqual(metrics.recovered, 1)
        self.assertEqual(metrics.closed, 1)
        self.assertEqual(metrics.integrity_unavailable, 0)
        self.assertEqual(metrics.attempts, 3)
        self.assertEqual(metrics.confirmations, 3)
        self.assertEqual(metrics.unknowns, 1)
        self.assertEqual(metrics.stale_reasons, 1)
        self.assertEqual(metrics.conflict_reasons, 1)
        self.assertEqual(metrics.outage_reasons, 1)
        self.assertEqual(metrics.api_call_cases, 1)
        self.assertEqual(metrics.attempt_latency_ms_total, 2_000)

    def test_integrity_failure_has_no_authoritative_state_or_operator_message_ids(
        self,
    ) -> None:
        # Given
        events = legal_recovery_events()
        envelope = recovery_envelope(events)
        missing = tuple(build_event_audit_document(event) for event in events[:-1])
        projection = project_recovery_case(envelope, missing)

        # When
        status = build_dashboard_recovery_status(projection)
        metrics = summarize_dashboard_recovery_statuses((status,))

        # Then
        self.assertEqual(status.integrity, AuditIntegrity.UNAVAILABLE)
        self.assertIsNone(status.state)
        self.assertEqual(status.message_ids, ())
        self.assertEqual(status.history, ())
        self.assertEqual(metrics.integrity_unavailable, 1)
        self.assertEqual(metrics.recovered, 0)

    def test_close_and_retry_reasons_are_safe_typed_counts(self) -> None:
        # Given
        retry = build_dashboard_recovery_status(_project((retryable_opened_event(),)))
        closed = build_dashboard_recovery_status(
            _project((retryable_opened_event(), case_closed(2)))
        )

        # When
        metrics = summarize_dashboard_recovery_statuses((retry, closed))

        # Then
        self.assertEqual(
            tuple((item.code, item.count) for item in metrics.reason_counts),
            (("operator_closed", 1),),
        )


if __name__ == "__main__":
    _ = unittest.main()
