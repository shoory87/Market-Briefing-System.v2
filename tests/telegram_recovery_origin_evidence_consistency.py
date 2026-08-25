from __future__ import annotations


from market_briefing.telegram_recovery_envelope import TelegramRecoveryEnvelope
from market_briefing.telegram_recovery_origin_evidence import (
    PostPersistenceOriginInput,
)
from market_briefing.telegram_recovery_origin_evidence import (
    capture_post_persistence_origin as _capture_post_persistence_origin,
)
from market_briefing.telegram_recovery_store import (
    TelegramRecoveryStore,
)
from tests.telegram_recovery_origin_support import (
    ConsistencyScenario,
    consistency_input,
    pin_writer,
)
from tests.telegram_sender_test_support import OrderedRecoveryStore


def capture_post_persistence_origin(
    value: PostPersistenceOriginInput,
    store: TelegramRecoveryStore,
) -> TelegramRecoveryEnvelope | None:
    return _capture_post_persistence_origin(value, store, pin_writer())


def consistency_driver_lines() -> tuple[str, ...]:
    stable, durable, idempotency, stable_events = consistency_input()
    stable_store = OrderedRecoveryStore(stable_events)
    stable_capture = capture_post_persistence_origin(stable, stable_store)
    final_indexes = [
        index
        for index, event in enumerate(stable_events)
        if event.startswith("durable:2:") or event == "idempotency:2"
    ]
    recovery_indexes = [
        index
        for index, event in enumerate(stable_events)
        if event.startswith("recovery:")
    ]
    ordered = bool(stable_capture) and max(final_indexes) < min(recovery_indexes)
    names = tuple(item.relative_path for item in stable.durable.pinned_objects)
    authorities = 0
    for name in names:
        value, _, _, events = consistency_input(
            ConsistencyScenario(mutate_after_first=(name,))
        )
        authorities += int(
            capture_post_persistence_origin(value, OrderedRecoveryStore(events))
            is not None
        )
    changed_idempotency, _, _, changed_events = consistency_input(
        ConsistencyScenario(mutate_idempotency_after_first=True)
    )
    authorities += int(
        capture_post_persistence_origin(
            changed_idempotency,
            OrderedRecoveryStore(changed_events),
        )
        is not None
    )
    changed_all, changed_reader, _, _ = consistency_input(
        ConsistencyScenario(mutate_after_first=names)
    )
    del changed_all
    during, _, _, during_events = consistency_input(
        ConsistencyScenario(mutate_during_second=(1, names[4]))
    )
    during_authority = capture_post_persistence_origin(
        during,
        OrderedRecoveryStore(during_events),
    )
    outage, _, _, outage_events = consistency_input(
        ConsistencyScenario(durable_failure=(4, "outage"))
    )
    outage_store = OrderedRecoveryStore(outage_events)
    outage_authority = capture_post_persistence_origin(outage, outage_store)
    counts = outage_store.resource_counts()
    return (
        (
            "FINAL_PASS_DURABLE_READS="
            f"{durable.second_read_count} FINAL_PASS_IDEMPOTENCY_READS="
            f"{idempotency.read_count - 1} ORDERING="
            f"{'PRECEDES_RECOVERY_MUTATION' if ordered else 'INVALID'}"
        ),
        f"POST_READ_MUTATION_SCENARIOS=8 AUTHORITY={'NONE' if not authorities else 'PRESENT'}",
        f"POST_READ_CURRENT_MISMATCHES={changed_reader.current_mismatches()}",
        (
            "SECOND_PASS_MUTATION="
            f"{'DETECTED' if during_authority is None else 'MISSED'} "
            "BEFORE_RECOVERY_MUTATION"
        ),
        (
            "SECOND_PASS_OUTAGE="
            f"{'FAIL_CLOSED' if outage_authority is None else 'OPEN'} AUTHORITY="
            f"{'NONE' if outage_authority is None else 'PRESENT'} "
            f"CATALOG={counts.catalog_cases} OWNER={counts.owners} "
            f"EVENT={counts.events} CASE={counts.cases}"
        ),
    )
