from __future__ import annotations

import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

from market_briefing.telegram_recovery_coordinator import (
    RecoveryCoordinatorCheckpoint,
    RecoveryCoordinatorStatus,
)
from market_briefing.telegram_recovery_transport import TelegramHttpResponse
from market_briefing.telegram_recovery_view import PartStatus
from tests.telegram_recovery_coordinator_store_support import UpdateAction
from tests.telegram_recovery_coordinator_support import (
    CoordinatorRig,
    InjectedCoordinatorCrash,
)


class TelegramRecoveryCoordinatorFaultTests(unittest.TestCase):
    def test_token_case_not_before_lease_and_timeout_equalities_fail_closed(
        self,
    ) -> None:
        # Given / When / Then: token and case equality
        for boundary in ("token", "case"):
            rig = CoordinatorRig()
            token = rig.issue()
            deadline = rig.view().facts.origin.case_deadline
            rig.clock.set(
                deadline if boundary == "case" else rig.clock() + timedelta(seconds=120)
            )
            result = rig.coordinator().confirm(rig.request(token))
            self.assertEqual(len(rig.transports.requests), 0)
            self.assertIn(
                result.status,
                (RecoveryCoordinatorStatus.STALE, RecoveryCoordinatorStatus.REJECTED),
            )

        # Given / When / Then: timeout equality
        timeout = CoordinatorRig()
        timeout.clock.set(
            timeout.view().facts.origin.case_deadline - timedelta(seconds=7)
        )
        timeout_token = timeout.issue()
        result = timeout.coordinator().confirm(timeout.request(timeout_token))
        self.assertEqual(result.status, RecoveryCoordinatorStatus.REJECTED)
        self.assertEqual(len(timeout.transports.requests), 0)

        # Given / When / Then: lease equality after atomic consumption
        lease = CoordinatorRig()
        lease_token = lease.issue()
        lease.checkpoints.advance_at = (
            RecoveryCoordinatorCheckpoint.AUTHORITY_COMMITTED,
            lease.clock() + timedelta(seconds=120),
        )
        result = lease.coordinator().confirm(lease.request(lease_token))
        self.assertEqual(
            result.status,
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
        )
        self.assertEqual(len(lease.transports.requests), 0)

        # Given / When / Then: a persisted 429 gate authorizes at equality only
        gate = CoordinatorRig()
        first = gate.issue()
        gate.transports.actions.append(
            TelegramHttpResponse(
                429,
                b"".join(
                    (
                        b'{"ok":false,"error_code":429,"description":"wait",',
                        b'"parameters":{"retry_after":60}}',
                    )
                ),
            )
        )
        waiting = gate.coordinator().confirm(gate.request(first))
        retry_gate = gate.view().retry_gate
        self.assertEqual(waiting.status, RecoveryCoordinatorStatus.RETRY_WAIT)
        assert retry_gate is not None
        gate.clock.set(retry_gate.not_before - timedelta(microseconds=1))
        with self.assertRaisesRegex(AssertionError, "fixture must issue"):
            _ = gate.issue()
        gate.clock.set(retry_gate.not_before)
        second = gate.issue()
        gate.queue_response(202)
        sent = gate.coordinator().confirm(gate.request(second))
        self.assertEqual(sent.status, RecoveryCoordinatorStatus.ADVANCED)
        self.assertEqual(len(gate.transports.requests), 2)

    def test_lookup_audit_authority_and_prepared_outages_make_zero_calls(self) -> None:
        # Given / When / Then
        for phase in ("poison_lookup", "lookup", "audit", "authority", "prepared"):
            with self.subTest(phase=phase):
                rig = CoordinatorRig()
                token = rig.issue()
                if phase == "poison_lookup":
                    rig.audit.target_poison_read_outages = 1
                if phase == "lookup":
                    rig.intents.read_outages = 1
                if phase == "audit":
                    rig.audit.outages = 1
                if phase == "authority":
                    rig.store.actions[1] = UpdateAction.OUTAGE
                if phase == "prepared":
                    rig.store.actions[2] = UpdateAction.OUTAGE
                result = rig.coordinator().confirm(rig.request(token))
                self.assertIn(
                    result.status,
                    (
                        RecoveryCoordinatorStatus.UNAVAILABLE,
                        RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
                    ),
                )
                self.assertEqual(len(rig.transports.requests), 0)

    def test_retryable_terminal_and_timeout_after_remote_success_are_durable(
        self,
    ) -> None:
        # Given / When / Then
        retry = CoordinatorRig()
        retry.transports.actions.append(
            TelegramHttpResponse(
                429,
                b"".join(
                    (
                        b'{"ok":false,"error_code":429,"description":"wait",',
                        b'"parameters":{"retry_after":60}}',
                    )
                ),
            )
        )
        retry_result = retry.coordinator().confirm(retry.request(retry.issue()))
        self.assertEqual(retry_result.status, RecoveryCoordinatorStatus.RETRY_WAIT)

        terminal = CoordinatorRig()
        terminal.transports.actions.append(
            TelegramHttpResponse(
                400,
                b'{"ok":false,"error_code":400,"description":"rejected"}',
            )
        )
        terminal_result = terminal.coordinator().confirm(
            terminal.request(terminal.issue())
        )
        self.assertEqual(terminal_result.status, RecoveryCoordinatorStatus.CLOSED)

        unknown = CoordinatorRig()
        unknown.transports.actions.append(
            TimeoutError("remote accepted then response lost")
        )
        unknown_result = unknown.coordinator().confirm(unknown.request(unknown.issue()))
        self.assertEqual(
            unknown_result.status,
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
        )
        self.assertEqual(unknown.view().parts[1].status, PartStatus.UNKNOWN)
        self.assertEqual(len(retry.transports.requests), 1)
        self.assertEqual(len(terminal.transports.requests), 1)
        self.assertEqual(len(unknown.transports.requests), 1)

    def test_outcome_conflict_rebases_and_outage_never_replays_transport(self) -> None:
        # Given / When
        conflict = CoordinatorRig()
        conflict.store.actions[3] = UpdateAction.CONFLICT
        conflict.queue_response(202)
        rebased = conflict.coordinator().confirm(conflict.request(conflict.issue()))
        outage = CoordinatorRig()
        outage.store.actions[3] = UpdateAction.OUTAGE
        outage.store.actions[4] = UpdateAction.OUTAGE
        outage.queue_response(202)
        token = outage.issue()
        unresolved = outage.coordinator().confirm(outage.request(token))
        retry = outage.coordinator().confirm(outage.request(token))

        # Then
        self.assertEqual(rebased.status, RecoveryCoordinatorStatus.ADVANCED)
        self.assertEqual(len(conflict.transports.requests), 1)
        self.assertEqual(
            unresolved.status,
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
        )
        self.assertEqual(
            retry.status,
            RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED,
        )
        self.assertEqual(len(outage.transports.requests), 1)
        self.assertIsNotNone(outage.view().prepared_attempt)

    def test_late_response_is_recorded_after_deadline_without_new_authority(
        self,
    ) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.queue_response(202)
        rig.transports.entered = Event()
        rig.transports.release = Event()
        coordinator = rig.coordinator()

        # When
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(coordinator.confirm, rig.request(token))
            self.assertTrue(rig.transports.entered.wait(timeout=2))
            rig.clock.set(rig.view().facts.origin.case_deadline)
            rig.transports.release.set()
            result = future.result(timeout=2)

        # Then
        self.assertEqual(result.status, RecoveryCoordinatorStatus.ADVANCED)
        self.assertFalse(result.next_authority_available)
        self.assertEqual(rig.view().telegram_message_ids, {101, 202})
        with self.assertRaisesRegex(AssertionError, "fixture must issue"):
            _ = rig.issue()

    def test_crash_matrix_and_restart_never_reuse_a_prepared_slot(self) -> None:
        # Given / When / Then
        before_slot = {
            RecoveryCoordinatorCheckpoint.LOOKUP,
            RecoveryCoordinatorCheckpoint.TARGET_CHECK_PASSED,
            RecoveryCoordinatorCheckpoint.PRE_CALL_AUDIT,
        }
        after_call = {
            RecoveryCoordinatorCheckpoint.TRANSPORT_RETURNED,
            RecoveryCoordinatorCheckpoint.RESPONSE_EVIDENCE_COMMITTED,
            RecoveryCoordinatorCheckpoint.OUTCOME_COMMITTED,
        }
        for checkpoint in RecoveryCoordinatorCheckpoint:
            with self.subTest(checkpoint=checkpoint):
                rig = CoordinatorRig()
                token = rig.issue()
                rig.queue_response(202)
                coordinator = rig.coordinator()
                rig.checkpoints.crash_at = checkpoint
                with self.assertRaises(InjectedCoordinatorCrash):
                    _ = coordinator.confirm(rig.request(token))
                if checkpoint is RecoveryCoordinatorCheckpoint.PRE_CALL_AUDIT:
                    rig.clock.set(rig.clock() + timedelta(seconds=1))
                rig.checkpoints.crash_at = None
                restarted = rig.coordinator()
                _ = restarted.confirm(rig.request(token))
                expected = 1 if checkpoint in before_slot | after_call else 0
                self.assertEqual(len(rig.transports.requests), expected)
                self.assertLessEqual(len(rig.transports.requests), 1)
