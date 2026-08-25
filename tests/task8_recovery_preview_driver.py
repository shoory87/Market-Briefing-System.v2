from __future__ import annotations

from datetime import timedelta

from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationStore
from market_briefing.telegram_recovery_eligibility import (
    RecoveryEligible,
    evaluate_recovery_eligibility,
)
from market_briefing.telegram_recovery_evidence_gcs import (
    GcsRecoveryEvidencePointReader,
    pin_document_object_key,
)
from market_briefing.telegram_recovery_preview import (
    RecoveryPreviewRequest,
    TelegramRecoveryPreviewService,
)
from market_briefing.telegram_recovery_reducer import replay_recovery
from market_briefing.telegram_recovery_store import (
    RecoveryStoreOperation,
    TelegramRecoveryStore,
)
from tests.telegram_recovery_gcs_test_support import FakeStoredObject
from tests.telegram_recovery_preview_support import (
    NOW,
    CatalogDriftStore,
    ExactArtifactReader,
    MemoryIntentRepository,
    preview_fixture,
)
from tests.telegram_recovery_test_support import (
    START,
    attested,
    recovery_envelope,
    terminal_opened_event,
    unknown_opened_event,
)
from tests.test_telegram_recovery_evidence_reader import persisted_case_fixture


def main() -> None:
    store, artifacts, case_id, target = preview_fixture()
    intents = MemoryIntentRepository()
    preview = TelegramRecoveryPreviewService(
        store,
        artifacts,
        RecoveryConfirmationStore(intents, token_factory=lambda: "driver-token"),
    ).preview(RecoveryPreviewRequest(case_id, "driver-actor", target, NOW))
    if preview is None:
        raise AssertionError("eligible preview missing")
    print(
        "SUFFIX="
        + ",".join(str(item.part.part_index) for item in preview.suffix)
        + f" AUTH={preview.authorized_part.part_index} CALLS=0"
    )

    reconciled = evaluate_recovery_eligibility(
        replay_recovery(recovery_envelope((unknown_opened_event(), attested(2)))),
        START + timedelta(minutes=3),
    )
    assert isinstance(reconciled, RecoveryEligible)
    print(
        "SUFFIX="
        + ",".join(str(item.part_index) for item in reconciled.suffix)
        + f" AUTH={reconciled.authorized_part.part_index}"
    )

    tokens = 0
    scenarios: list[
        tuple[TelegramRecoveryStore, ExactArtifactReader, RecoveryPreviewRequest]
    ] = []
    for mode in ("stale", "deadline", "not_before", "target", "outage"):
        candidate_store, candidate_artifacts, candidate_case, candidate_target = (
            preview_fixture()
        )
        request = RecoveryPreviewRequest(
            candidate_case,
            "driver-actor",
            candidate_target,
            NOW,
        )
        scenario_store: TelegramRecoveryStore = candidate_store
        if mode == "stale":
            scenario_store = CatalogDriftStore(candidate_store)
        if mode == "deadline":
            request = RecoveryPreviewRequest(
                candidate_case,
                "driver-actor",
                candidate_target,
                NOW + timedelta(hours=1),
            )
        if mode == "not_before":
            request = RecoveryPreviewRequest(
                candidate_case,
                "driver-actor",
                candidate_target,
                NOW - timedelta(minutes=3),
            )
        if mode == "target":
            request = RecoveryPreviewRequest(
                candidate_case,
                "driver-actor",
                type(candidate_target)("e" * 64),
                NOW,
            )
        if mode == "outage":
            candidate_store.inject_outage(RecoveryStoreOperation.READ_EVENT)
        scenarios.append((scenario_store, candidate_artifacts, request))
    for candidate_store, candidate_artifacts, request in scenarios:
        repository = MemoryIntentRepository()
        result = TelegramRecoveryPreviewService(
            candidate_store,
            candidate_artifacts,
            RecoveryConfirmationStore(repository, token_factory=lambda: "closed-token"),
        ).preview(request)
        if result is not None:
            raise AssertionError("closed matrix exposed authority")
        tokens += repository.create_calls
    terminal = evaluate_recovery_eligibility(
        replay_recovery(recovery_envelope((terminal_opened_event(),))),
        START + timedelta(minutes=2),
    )
    unknown = evaluate_recovery_eligibility(
        replay_recovery(recovery_envelope((unknown_opened_event(),))),
        START + timedelta(minutes=2),
    )
    assert not isinstance(terminal, RecoveryEligible)
    assert not isinstance(unknown, RecoveryEligible)
    print(f"TOKENS={tokens} CALLS=0")
    print(
        f"LIST_CALLS={sum(item.list_calls for _, item, _ in scenarios) + artifacts.list_calls}"
    )

    shared_client, shared_store, shared_case, _, shared_target = (
        persisted_case_fixture()
    )
    shared_intents = MemoryIntentRepository()
    shared = TelegramRecoveryPreviewService(
        shared_store,
        GcsRecoveryEvidencePointReader(shared_client, "briefing-artifacts"),
        RecoveryConfirmationStore(
            shared_intents, token_factory=lambda: "shared-driver"
        ),
    ).preview(RecoveryPreviewRequest(shared_case, "driver", shared_target, NOW))
    if shared is None:
        raise AssertionError("cross-instance pin document unavailable")
    print("PIN_DOC=GCS_SHARED")

    corrupt_client, corrupt_store, corrupt_case, _, corrupt_target = (
        persisted_case_fixture()
    )
    corrupt_key = pin_document_object_key(corrupt_case)
    corrupt = corrupt_client.objects[corrupt_key]
    corrupt_client.objects[corrupt_key] = FakeStoredObject(b"{}", corrupt.generation)
    corrupt_intents = MemoryIntentRepository()
    _ = TelegramRecoveryPreviewService(
        corrupt_store,
        GcsRecoveryEvidencePointReader(corrupt_client, "briefing-artifacts"),
        RecoveryConfirmationStore(
            corrupt_intents, token_factory=lambda: "corrupt-driver"
        ),
    ).preview(RecoveryPreviewRequest(corrupt_case, "driver", corrupt_target, NOW))
    print(f"PIN_CORRUPT=TOKENS={corrupt_intents.create_calls}")

    mutated_client, mutated_store, mutated_case, _, mutated_target = (
        persisted_case_fixture()
    )
    mutated_name = next(
        name for name in mutated_client.objects if name.endswith("final_briefing.json")
    )
    mutated = mutated_client.objects[mutated_name]
    mutated_client.objects[mutated_name] = FakeStoredObject(
        mutated.payload + b"mutation",
        mutated.generation,
    )
    mutated_intents = MemoryIntentRepository()
    _ = TelegramRecoveryPreviewService(
        mutated_store,
        GcsRecoveryEvidencePointReader(mutated_client, "briefing-artifacts"),
        RecoveryConfirmationStore(
            mutated_intents, token_factory=lambda: "mutated-driver"
        ),
    ).preview(RecoveryPreviewRequest(mutated_case, "driver", mutated_target, NOW))
    print(f"PIN_MUTATED=TOKENS={mutated_intents.create_calls}")


if __name__ == "__main__":
    main()
