from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from pydantic import ValidationError

from market_briefing.telegram_recovery_coordinator import RecoveryCoordinatorCheckpoint
from market_briefing.telegram_recovery_coordinator_store import RecoveryCaseUpdate
from market_briefing.telegram_recovery_reconciliation_gcs import (
    RECONCILIATION_INTENT_GCS_PREFIX,
    GcsReconciliationIntentRepository,
)
from market_briefing.telegram_recovery_reconciliation_models import (
    ReconciliationConfirmRequest,
    ReconciliationStatus,
)
from market_briefing.telegram_recovery_store import RecoveryStoreConflictError
from market_briefing.telegram_recovery_view import CaseState
from tests.telegram_recovery_coordinator_support import InjectedCoordinatorCrash
from tests.telegram_recovery_gcs_test_support import FakeStorageClient
from tests.telegram_recovery_reconciliation_race_cases import prepared_race
from tests.telegram_recovery_reconciliation_support import ReconciliationRig


def main() -> int:
    final = ReconciliationRig()
    final.make_final_part_unknown()
    final_preview = final.preview()
    _require(final_preview is not None)
    assert final_preview is not None
    final_calls = len(final.coordinator.transports.requests)
    final_result = final.confirm(final_preview.token)
    _require(final_result.case_state == CaseState.RECOVERED)
    print(f"RECOVERED CALLS={len(final.coordinator.transports.requests) - final_calls}")

    prepared = ReconciliationRig()
    prepared.make_part_two_prepared_with_call_started()
    prepared_preview = prepared.preview()
    _require(prepared_preview is not None)
    assert prepared_preview is not None
    prepared_calls = len(prepared.coordinator.transports.requests)
    prepared_result = prepared.confirm(prepared_preview.token)
    _require(prepared_result.case_state == CaseState.ACTION_REQUIRED)
    _require(prepared_result.next_part is not None)
    assert prepared_result.next_part is not None
    prepared_delta = len(prepared.coordinator.transports.requests) - prepared_calls
    print(
        f"ACTION_REQUIRED NEXT={prepared_result.next_part.part_index} "
        + f"CALLS={prepared_delta}"
    )

    invalid = ReconciliationRig()
    invalid.make_part_two_evidenced()
    invalid_preview = invalid.preview()
    _require(invalid_preview is not None)
    assert invalid_preview is not None
    invalid_calls = len(invalid.coordinator.transports.requests)
    collision = invalid.confirm(invalid_preview.token)
    deadline = ReconciliationRig()
    deadline.make_part_two_evidenced()
    deadline.coordinator.clock.set(
        deadline.coordinator.view().facts.origin.case_deadline
    )
    missing = ReconciliationRig()
    missing_preview = missing.preview()
    no_audit = ReconciliationRig()
    token = no_audit.coordinator.issue()
    no_audit.coordinator.checkpoints.crash_at = (
        RecoveryCoordinatorCheckpoint.ATTEMPT_PREPARED
    )
    crashed = False
    try:
        _ = no_audit.coordinator.coordinator().confirm(
            no_audit.coordinator.request(token)
        )
    except InjectedCoordinatorCrash:
        crashed = True
    _require(crashed)
    boundary_rejected = False
    try:
        _ = ReconciliationConfirmRequest.model_validate(
            {
                "case_id": invalid.coordinator.case_id,
                "actor_subject": "actor-1",
                "token": invalid_preview.token,
                "evidence_reference": invalid_preview.evidence_reference,
                "telegram_message_id": True,
            }
        )
    except ValidationError:
        boundary_rejected = True
    rejected = (
        collision.status is ReconciliationStatus.RECONCILED
        and deadline.preview() is None
        and missing_preview is None
        and no_audit.preview() is None
        and boundary_rejected
    )
    _require(rejected)
    _require(len(invalid.coordinator.transports.requests) == invalid_calls)
    print("REJECTED=ALL CALLS=0")

    intent = next(iter(invalid.intents.values.values()))
    client = FakeStorageClient()
    key = f"{RECONCILIATION_INTENT_GCS_PREFIX}{intent.token_digest}.json"
    client.queue(key, "task10-intent-generation-7")
    GcsReconciliationIntentRepository(client, "briefing-artifacts").create(intent)
    restarted_intent = GcsReconciliationIntentRepository(
        client, "briefing-artifacts"
    ).read(intent.token_digest)
    _require(restarted_intent == intent)
    _require(client.list_calls == 0)
    print("INTENT_RESTART=GCS_SHARED")

    race = prepared_race()
    race.rig.coordinator.store.update_barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        attestation = pool.submit(race.rig.confirm, race.preview.token)
        outcome = pool.submit(
            race.rig.coordinator.store.compare_and_swap_events,
            RecoveryCaseUpdate(race.prepared, (race.outcome,)),
        )
        attestation_won = (
            attestation.result(timeout=2).status is ReconciliationStatus.RECONCILED
        )
        try:
            _ = outcome.result(timeout=2)
            outcome_won = True
        except RecoveryStoreConflictError:
            outcome_won = False
    winners = int(attestation_won) + int(outcome_won)
    _require(winners == 1)
    print(f"WINNERS={winners}")
    return 0


def _require(condition: bool) -> None:
    if not condition:
        raise AssertionError("task10 driver invariant failed")


if __name__ == "__main__":
    raise SystemExit(main())
