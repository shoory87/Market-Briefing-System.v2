from __future__ import annotations

import hashlib
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from pydantic import SecretStr

from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationToken
from market_briefing.telegram_recovery_coordinator import (
    RecoveryCoordinatorCheckpoint,
    RecoveryCoordinatorStatus,
)
from market_briefing.telegram_recovery_preview import RecoveryArtifact
from market_briefing.telegram_recovery_view import CaseState
from tests.telegram_recovery_coordinator_attestation_case import (
    TelegramRecoveryCoordinatorAttestationTests,
)
from tests.telegram_recovery_coordinator_call_started_cases import (
    TelegramRecoveryCoordinatorCallStartedTests,
)
from tests.telegram_recovery_coordinator_fault_cases import (
    TelegramRecoveryCoordinatorFaultTests,
)
from tests.telegram_recovery_coordinator_poison_cases import (
    TelegramRecoveryCoordinatorPoisonTests,
)
from tests.telegram_recovery_coordinator_store_support import UpdateAction
from tests.telegram_recovery_coordinator_support import (
    CoordinatorRig,
    changed_target,
    matching_target,
)


class TelegramRecoveryCoordinatorTests(unittest.TestCase):
    def test_successive_fresh_approvals_recover_exact_suffix_once_each(self) -> None:
        # Given
        rig = CoordinatorRig()
        coordinator = rig.coordinator()
        first = rig.issue()
        rig.queue_response(202)

        # When
        part_two = coordinator.confirm(rig.request(first))
        second = rig.issue()
        rig.queue_response(203)
        part_three = coordinator.confirm(rig.request(second))

        # Then
        self.assertEqual(part_two.status, RecoveryCoordinatorStatus.ADVANCED)
        self.assertEqual(part_three.status, RecoveryCoordinatorStatus.RECOVERED)
        self.assertEqual(rig.view().state, CaseState.RECOVERED)
        self.assertEqual(rig.view().telegram_message_ids, {101, 202, 203})
        self.assertEqual(len(rig.transports.requests), 2)
        self.assertEqual(
            tuple(len(batch) for batch in rig.store.batches),
            (3, 1, 1, 3, 1, 1),
        )

    def test_duplicate_and_concurrent_operators_have_one_cas_winner_and_one_call(
        self,
    ) -> None:
        # Given
        rig = CoordinatorRig()
        tokens = (rig.issue("actor-1"), rig.issue("actor-2"))
        rig.queue_response(202)
        rig.checkpoints.barrier_at = RecoveryCoordinatorCheckpoint.LOOKUP
        rig.checkpoints.barrier = Barrier(2)
        coordinators = (rig.coordinator(), rig.coordinator())

        # When
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = tuple(
                pool.submit(
                    coordinators[index].confirm,
                    rig.request(tokens[index], f"actor-{index + 1}"),
                )
                for index in range(2)
            )
            outcomes = tuple(future.result(timeout=2).status for future in futures)

        # Then
        self.assertEqual(outcomes.count(RecoveryCoordinatorStatus.ADVANCED), 1)
        self.assertEqual(
            sum(
                status
                in (
                    RecoveryCoordinatorStatus.STALE,
                    RecoveryCoordinatorStatus.UNAVAILABLE,
                )
                for status in outcomes
            ),
            1,
        )
        self.assertEqual(len(rig.transports.requests), 1)
        self.assertEqual(rig.view().telegram_message_ids, {101, 202})

    def test_concurrent_duplicate_click_has_one_winner_and_one_call(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        rig.queue_response(202)
        rig.checkpoints.barrier_at = RecoveryCoordinatorCheckpoint.PRE_CALL_AUDIT
        rig.checkpoints.barrier = Barrier(2)
        coordinators = (rig.coordinator(), rig.coordinator())

        # When
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = tuple(
                pool.submit(coordinator.confirm, rig.request(token))
                for coordinator in coordinators
            )
            outcomes = tuple(future.result(timeout=2).status for future in futures)

        # Then
        self.assertEqual(outcomes.count(RecoveryCoordinatorStatus.ADVANCED), 1)
        self.assertEqual(outcomes.count(RecoveryCoordinatorStatus.STALE), 1)
        self.assertEqual(len(rig.transports.requests), 1)

    def test_token_revision_pin_and_actor_drift_make_zero_calls(self) -> None:
        # Given
        scenarios: list[tuple[CoordinatorRig, RecoveryConfirmationToken, str]] = []
        missing = CoordinatorRig()
        scenarios.append(
            (
                missing,
                RecoveryConfirmationToken(raw=SecretStr("missing")),
                "actor-1",
            )
        )
        wrong_actor = CoordinatorRig()
        scenarios.append((wrong_actor, wrong_actor.issue(), "actor-2"))
        revision = CoordinatorRig()
        revision_token = revision.issue()
        revision.store.force_generation_drift()
        scenarios.append((revision, revision_token, "actor-1"))
        for drift_kind in ("generation", "bytes"):
            pin = CoordinatorRig()
            pin_token = pin.issue()
            name = next(iter(pin.artifacts.values))
            value = pin.artifacts.values[name]
            pin.artifacts.values[name] = RecoveryArtifact(
                name,
                (
                    f"{value.generation}-drift"
                    if drift_kind == "generation"
                    else value.generation
                ),
                value.payload if drift_kind == "generation" else b"mutated",
            )
            scenarios.append((pin, pin_token, "actor-1"))

        # When / Then
        for rig, token, actor in scenarios:
            with self.subTest(actor=actor, case=rig.case_id):
                result = rig.coordinator().confirm(rig.request(token, actor))
                self.assertIn(
                    result.status,
                    (
                        RecoveryCoordinatorStatus.STALE,
                        RecoveryCoordinatorStatus.REJECTED,
                    ),
                )
                self.assertEqual(len(rig.transports.requests), 0)

    def test_every_wire_target_drift_closes_before_payload_or_transport(self) -> None:
        # Given / When / Then
        for field in ("bot_token", "chat_id", "thread", "options"):
            with self.subTest(field=field):
                rig = CoordinatorRig()
                token = rig.issue()
                final_name = next(
                    name
                    for name in rig.artifacts.values
                    if name.endswith("final_briefing.json")
                )
                reads_before = rig.artifacts.read_counts[final_name]
                rig.resolver.target = changed_target(field)
                result = rig.coordinator().confirm(rig.request(token))
                self.assertEqual(result.status, RecoveryCoordinatorStatus.CLOSED)
                self.assertEqual(rig.view().state, CaseState.CLOSED)
                self.assertEqual(len(rig.transports.requests), 0)
                self.assertEqual(
                    rig.artifacts.read_counts[final_name] - reads_before,
                    2,
                )

    def test_close_outage_stays_latched_when_credentials_rotate_back(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        coordinator = rig.coordinator()
        rig.resolver.target = changed_target("bot_token")
        rig.store.actions[1] = UpdateAction.OUTAGE

        # When
        failed_close = coordinator.confirm(rig.request(token))
        rig.resolver.target = matching_target()
        durable_close = rig.coordinator().confirm(rig.request(token))

        # Then
        self.assertEqual(failed_close.status, RecoveryCoordinatorStatus.UNAVAILABLE)
        self.assertEqual(durable_close.status, RecoveryCoordinatorStatus.CLOSED)
        self.assertEqual(rig.view().state, CaseState.CLOSED)
        self.assertEqual(rig.resolver.calls, 1)
        self.assertEqual(len(rig.audit.target_starts), 1)
        self.assertEqual(len(rig.audit.target_passes), 0)
        self.assertEqual(len(rig.transports.requests), 0)

    def test_audit_and_state_are_redacted(self) -> None:
        # Given
        rig = CoordinatorRig()
        token = rig.issue()
        raw_token = token.reveal()
        rig.queue_response(202)

        # When
        result = rig.coordinator().confirm(rig.request(token))
        rendered = repr(
            (
                result,
                rig.audit.values,
                rig.audit.target_starts,
                rig.audit.target_passes,
                rig.audit.call_starts,
                rig.store.read_case(rig.case_id),
            )
        )

        # Then
        for raw in (raw_token, "bot-token", "chat-id", "thread-7", "part two"):
            self.assertNotIn(raw, rendered)
        confirmation_digest = hashlib.sha256(raw_token.encode()).hexdigest()
        self.assertEqual(
            next(iter(rig.audit.values)),
            hashlib.sha256(f"audit:{confirmation_digest}".encode()).hexdigest(),
        )
        self.assertEqual(len(rig.transports.requests), 1)


__all__ = [
    "TelegramRecoveryCoordinatorAttestationTests",
    "TelegramRecoveryCoordinatorCallStartedTests",
    "TelegramRecoveryCoordinatorFaultTests",
    "TelegramRecoveryCoordinatorPoisonTests",
    "TelegramRecoveryCoordinatorTests",
]


if __name__ == "__main__":
    _ = unittest.main()
