from __future__ import annotations

import unittest

from market_briefing.telegram_recovery_coordinator import (
    RecoveryCoordinatorCheckpoint,
    RecoveryCoordinatorStatus,
)
from market_briefing.telegram_recovery_identities import EventSequence
from tests.telegram_recovery_coordinator_store_support import (
    InjectedStoreCrash,
    UpdateAction,
)
from tests.telegram_recovery_coordinator_support import (
    CoordinatorRig,
    InjectedCoordinatorCrash,
    changed_target,
    matching_target,
)


class TelegramRecoveryCoordinatorPoisonTests(unittest.TestCase):
    def test_target_started_write_or_verify_failure_resolves_nothing(self) -> None:
        # Given / When / Then
        for phase in ("write", "verify"):
            with self.subTest(phase=phase):
                rig = CoordinatorRig()
                token = rig.issue()
                rig.queue_response(202)
                if phase == "write":
                    rig.audit.target_start_write_outages = 1
                if phase == "verify":
                    rig.audit.target_start_read_outages = 1
                result = rig.coordinator().confirm(rig.request(token))
                self.assertEqual(result.status, RecoveryCoordinatorStatus.UNAVAILABLE)
                self.assertEqual(rig.resolver.calls, 0)
                self.assertEqual(len(rig.transports.requests), 0)
                self.assertEqual(rig.store.update_calls, 0)

    def test_crash_after_target_started_permanently_poisons_case(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.queue_response(202)
        rig.checkpoints.crash_at = RecoveryCoordinatorCheckpoint.TARGET_CHECK_STARTED

        # When
        with self.assertRaises(InjectedCoordinatorCrash):
            _ = rig.coordinator().confirm(rig.request(token))
        rig.checkpoints.crash_at = None
        restarted = rig.coordinator().confirm(rig.request(token))

        # Then
        self.assertEqual(restarted.status, RecoveryCoordinatorStatus.CLOSED)
        self.assertEqual(len(rig.audit.target_starts), 1)
        self.assertEqual(len(rig.audit.target_passes), 0)
        self.assertEqual(rig.resolver.calls, 0)
        self.assertEqual(len(rig.transports.requests), 0)

    def test_close_and_followup_audit_failures_cannot_unpoison_rotate_back(
        self,
    ) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.resolver.target = changed_target("bot_token")
        rig.store.actions[1] = UpdateAction.OUTAGE
        rig.audit.target_pass_write_outages = 1
        coordinator = rig.coordinator()

        # When
        first = coordinator.confirm(rig.request(token))
        rig.resolver.target = matching_target()
        rig.queue_response(202)
        restarted = rig.coordinator().confirm(rig.request(token))

        # Then
        self.assertEqual(first.status, RecoveryCoordinatorStatus.UNAVAILABLE)
        self.assertEqual(restarted.status, RecoveryCoordinatorStatus.CLOSED)
        self.assertEqual(len(rig.audit.target_starts), 1)
        self.assertEqual(len(rig.audit.target_passes), 0)
        self.assertEqual(rig.resolver.calls, 1)
        self.assertEqual(len(rig.transports.requests), 0)

    def test_target_started_survives_close_crash_and_rotate_back(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.resolver.target = changed_target("bot_token")
        rig.store.actions[1] = UpdateAction.CRASH
        rig.audit.target_pass_write_outages = 1

        # When
        with self.assertRaises(InjectedStoreCrash):
            _ = rig.coordinator().confirm(rig.request(token))
        rig.resolver.target = matching_target()
        rig.queue_response(202)
        restarted = rig.coordinator().confirm(rig.request(token))

        # Then
        self.assertEqual(restarted.status, RecoveryCoordinatorStatus.CLOSED)
        self.assertEqual(len(rig.audit.target_starts), 1)
        self.assertEqual(len(rig.audit.target_passes), 0)
        self.assertEqual(rig.resolver.calls, 1)
        self.assertEqual(len(rig.transports.requests), 0)

    def test_target_passed_write_or_verify_failure_grants_no_authority(self) -> None:
        # Given / When / Then
        for phase in ("write", "verify"):
            with self.subTest(phase=phase):
                rig = CoordinatorRig()
                token = rig.issue()
                rig.queue_response(202)
                if phase == "write":
                    rig.audit.target_pass_write_outages = 1
                if phase == "verify":
                    rig.audit.target_pass_read_outages = 1
                result = rig.coordinator().confirm(rig.request(token))
                self.assertEqual(result.status, RecoveryCoordinatorStatus.UNAVAILABLE)
                self.assertEqual(rig.resolver.calls, 1)
                self.assertEqual(len(rig.transports.requests), 0)
                self.assertEqual(rig.store.update_calls, 0)

    def test_target_passed_is_verified_before_authority_cas(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.queue_response(202)
        rig.checkpoints.crash_at = RecoveryCoordinatorCheckpoint.TARGET_CHECK_PASSED

        # When
        with self.assertRaises(InjectedCoordinatorCrash):
            _ = rig.coordinator().confirm(rig.request(token))

        # Then
        started = next(iter(rig.audit.target_starts.values()))
        passed = next(iter(rig.audit.target_passes.values()))
        self.assertEqual(started.check_id, passed.check_id)
        self.assertEqual(
            started.expected_target_fingerprint, passed.observed_target_fingerprint
        )
        self.assertEqual(rig.store.update_calls, 0)
        self.assertEqual(len(rig.transports.requests), 0)

    def test_corrupt_authoritative_event_stops_before_target_resolution(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.store.corrupt_authoritative_event(EventSequence(1))

        # When
        result = rig.coordinator().confirm(rig.request(token))

        # Then
        self.assertEqual(result.status, RecoveryCoordinatorStatus.REJECTED)
        self.assertEqual(rig.resolver.calls, 0)
        self.assertEqual(len(rig.transports.requests), 0)
