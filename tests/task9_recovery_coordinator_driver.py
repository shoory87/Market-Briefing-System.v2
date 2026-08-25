from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from pydantic import SecretStr

from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationToken
from market_briefing.telegram_recovery_coordinator import (
    RecoveryCoordinatorCheckpoint,
    RecoveryCoordinatorStatus,
)
from tests.telegram_recovery_coordinator_store_support import UpdateAction
from tests.telegram_recovery_coordinator_support import (
    CoordinatorRig,
    InjectedCoordinatorCrash,
    changed_target,
)
from market_briefing.telegram_recovery_preview import RecoveryArtifact


def main() -> int:
    happy = CoordinatorRig()
    coordinator = happy.coordinator()
    first = happy.issue()
    happy.queue_response(202)
    _ = coordinator.confirm(happy.request(first))
    second = happy.issue()
    happy.queue_response(203)
    recovered = coordinator.confirm(happy.request(second))
    _require(recovered.status is RecoveryCoordinatorStatus.RECOVERED)
    print(f"RECOVERED CALLS={len(happy.transports.requests)}")

    duplicate = CoordinatorRig()
    token = duplicate.issue()
    duplicate.queue_response(202)
    duplicate.checkpoints.barrier_at = RecoveryCoordinatorCheckpoint.PRE_CALL_AUDIT
    duplicate.checkpoints.barrier = Barrier(2)
    coordinators = (duplicate.coordinator(), duplicate.coordinator())
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = tuple(
            pool.submit(value.confirm, duplicate.request(token))
            for value in coordinators
        )
        statuses = tuple(future.result(timeout=2).status for future in futures)
    winners = statuses.count(RecoveryCoordinatorStatus.ADVANCED)
    print(f"WINNER={winners} CALLS={len(duplicate.transports.requests)}")

    timeout = CoordinatorRig()
    timeout.transports.actions.append(
        TimeoutError("remote accepted then response lost")
    )
    ambiguous = timeout.coordinator().confirm(timeout.request(timeout.issue()))
    next_auth = "AVAILABLE" if ambiguous.next_authority_available else "NONE"
    print(
        "".join(
            (
                f"{ambiguous.status.value} CALLS={len(timeout.transports.requests)} ",
                f"NEXT_AUTH={next_auth}",
            )
        )
    )

    conflict = CoordinatorRig()
    conflict.store.actions[3] = UpdateAction.CONFLICT
    conflict.queue_response(202)
    rebased = conflict.coordinator().confirm(conflict.request(conflict.issue()))
    _require(rebased.status is RecoveryCoordinatorStatus.ADVANCED)
    print(f"REBASED CALLS={len(conflict.transports.requests)}")

    late = CoordinatorRig()
    late_token = late.issue()
    late.queue_response(202)
    late.checkpoints.crash_at = RecoveryCoordinatorCheckpoint.ATTEMPT_PREPARED
    crashed = False
    try:
        _ = late.coordinator().confirm(late.request(late_token))
    except InjectedCoordinatorCrash:
        crashed = True
    _require(crashed)
    late.checkpoints.crash_at = None
    _ = late.coordinator().confirm(late.request(late_token))
    _require(not late.transports.requests)
    print("SECOND_CALL=IMPOSSIBLE")

    calls = 0
    for field in ("bot_token", "chat_id", "thread", "options"):
        drift = CoordinatorRig()
        drift_token = drift.issue()
        drift.resolver.target = changed_target(field)
        _ = drift.coordinator().confirm(drift.request(drift_token))
        calls += len(drift.transports.requests)
    stale = CoordinatorRig()
    stale_token = stale.issue()
    stale.store.force_generation_drift()
    _ = stale.coordinator().confirm(stale.request(stale_token))
    calls += len(stale.transports.requests)
    missing = CoordinatorRig()
    _ = missing.coordinator().confirm(
        missing.request(RecoveryConfirmationToken(raw=SecretStr("missing-token")))
    )
    calls += len(missing.transports.requests)
    pin = CoordinatorRig()
    pin_token = pin.issue()
    name = next(iter(pin.artifacts.values))
    value = pin.artifacts.values[name]
    pin.artifacts.values[name] = RecoveryArtifact(
        name,
        value.generation,
        b"mutated",
    )
    _ = pin.coordinator().confirm(pin.request(pin_token))
    calls += len(pin.transports.requests)
    print(f"CALLS={calls}")

    poisoned = CoordinatorRig()
    poisoned_token = poisoned.issue()
    poisoned.checkpoints.crash_at = RecoveryCoordinatorCheckpoint.TARGET_CHECK_STARTED
    crashed = False
    try:
        _ = poisoned.coordinator().confirm(poisoned.request(poisoned_token))
    except InjectedCoordinatorCrash:
        crashed = True
    _require(crashed)
    poisoned.checkpoints.crash_at = None
    poison_result = poisoned.coordinator().confirm(poisoned.request(poisoned_token))
    _require(poison_result.status is RecoveryCoordinatorStatus.CLOSED)
    print(f"TARGET_POISONED CALLS={len(poisoned.transports.requests)}")

    unknown = CoordinatorRig()
    unknown.store.actions[3] = UpdateAction.OUTAGE
    unknown.queue_response(202)
    unknown_result = unknown.coordinator().confirm(unknown.request(unknown.issue()))
    call_started_unknown = (
        unknown_result.status is RecoveryCoordinatorStatus.RECONCILIATION_REQUIRED
        and bool(unknown.audit.call_starts)
        and unknown.view().prepared_attempt is not None
    )
    print(f"CALL_STARTED_UNKNOWN={str(call_started_unknown).upper()}")

    matrix = CoordinatorRig()
    matrix_tokens = (matrix.issue("actor-1"), matrix.issue("actor-2"))
    matrix.queue_response(202)
    matrix.checkpoints.barrier_at = RecoveryCoordinatorCheckpoint.LOOKUP
    matrix.checkpoints.barrier = Barrier(2)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = tuple(
            pool.submit(
                matrix.coordinator().confirm,
                matrix.request(matrix_tokens[index], f"actor-{index + 1}"),
            )
            for index in range(2)
        )
        matrix_results = tuple(future.result(timeout=2) for future in futures)
    _require(sum(result.telegram_call_performed for result in matrix_results) == 1)
    _require(len(matrix.transports.requests) == 1)
    print("BARRIER_MATRIX=PASS")
    return 0


def _require(condition: bool) -> None:
    if not condition:
        raise AssertionError("task9 driver invariant failed")


if __name__ == "__main__":
    raise SystemExit(main())
