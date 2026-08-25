from __future__ import annotations

import hashlib
import unittest
from dataclasses import replace
from datetime import timedelta

from market_briefing.telegram_recovery_confirmation import RecoveryConfirmationStore
from market_briefing.telegram_recovery_identities import CaseId, TargetFingerprint
from market_briefing.telegram_recovery_identity_inputs import PinnedObject
from market_briefing.telegram_recovery_preview import (
    RecoveryArtifact,
    RecoveryPreview,
    RecoveryPreviewRequest,
    TelegramRecoveryPreviewService,
)
from market_briefing.telegram_recovery_store import (
    InMemoryTelegramRecoveryStore,
    RecoveryStoreOperation,
)
from tests.telegram_recovery_preview_support import (
    NOW,
    CatalogDriftStore,
    ExactArtifactReader,
    MemoryIntentRepository,
    preview_fixture,
)


class TelegramRecoveryPreviewTests(unittest.TestCase):
    def test_preview_point_reads_exact_case_events_and_every_pin_twice(self) -> None:
        # Given
        store, artifacts, case_id, target = preview_fixture()
        intents = MemoryIntentRepository()
        service = TelegramRecoveryPreviewService(
            store,
            artifacts,
            RecoveryConfirmationStore(intents, token_factory=lambda: "token-one"),
        )

        # When
        preview = service.preview(
            RecoveryPreviewRequest(case_id, "actor-1", target, NOW)
        )

        # Then
        self.assertIsNotNone(preview)
        assert preview is not None
        self.assertEqual(tuple(item.part.part_index for item in preview.suffix), (2, 3))
        self.assertEqual(preview.authorized_part.part_index, 2)
        self.assertEqual(preview.max_api_calls, 1)
        self.assertTrue(all(count == 2 for count in artifacts.read_counts.values()))
        self.assertEqual(len(artifacts.read_counts), 8)
        self.assertEqual(artifacts.list_calls, 0)
        self.assertEqual(intents.create_calls, 1)

    def test_preview_plan_digest_is_stable_and_payload_is_redacted(self) -> None:
        # Given
        first_store, first_artifacts, case_id, target = preview_fixture()
        second_store, second_artifacts, _, _ = preview_fixture()
        first_service = TelegramRecoveryPreviewService(
            first_store,
            first_artifacts,
            RecoveryConfirmationStore(
                MemoryIntentRepository(), token_factory=lambda: "first-token"
            ),
        )
        second_service = TelegramRecoveryPreviewService(
            second_store,
            second_artifacts,
            RecoveryConfirmationStore(
                MemoryIntentRepository(), token_factory=lambda: "second-token"
            ),
        )
        request = RecoveryPreviewRequest(case_id, "actor-1", target, NOW)

        # When
        first = first_service.preview(request)
        second = second_service.preview(request)

        # Then
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        assert first is not None and second is not None
        self.assertEqual(first.plan_digest, second.plan_digest)
        rendered = repr(first)
        self.assertNotIn("part one", rendered)
        self.assertNotIn("part two", rendered)
        self.assertNotIn("token-one", rendered)

    def test_generation_and_hash_toctou_close_without_intent(self) -> None:
        # Given
        store, artifacts, case_id, target = preview_fixture()
        object_name = next(iter(artifacts.values))
        artifacts.mutate_on_read = (object_name, 2)
        intents = MemoryIntentRepository()
        service = TelegramRecoveryPreviewService(
            store,
            artifacts,
            RecoveryConfirmationStore(intents, token_factory=lambda: "token"),
        )

        # When
        result = service.preview(RecoveryPreviewRequest(case_id, "actor", target, NOW))

        # Then
        self.assertIsNone(result)
        self.assertEqual(intents.create_calls, 0)
        self.assertEqual(artifacts.list_calls, 0)

    def test_catalog_drift_is_never_authority(self) -> None:
        # Given
        store, artifacts, case_id, target = preview_fixture()
        intents = MemoryIntentRepository()
        service = TelegramRecoveryPreviewService(
            CatalogDriftStore(store),
            artifacts,
            RecoveryConfirmationStore(intents, token_factory=lambda: "token"),
        )

        # When
        result = service.preview(RecoveryPreviewRequest(case_id, "actor", target, NOW))

        # Then
        self.assertIsNone(result)
        self.assertEqual(intents.create_calls, 0)
        self.assertEqual(artifacts.list_calls, 0)

    def test_target_deadline_not_before_unknown_outage_matrix_issues_no_token(
        self,
    ) -> None:
        # Given
        scenarios: list[
            tuple[
                InMemoryTelegramRecoveryStore,
                ExactArtifactReader,
                RecoveryPreviewRequest,
            ]
        ] = []
        for name in (
            "target",
            "deadline",
            "not_before",
            "event_outage",
            "artifact_outage",
        ):
            store, artifacts, case_id, target = preview_fixture()
            request = RecoveryPreviewRequest(case_id, "actor", target, NOW)
            if name == "target":
                request = replace(
                    request, current_target_fingerprint=TargetFingerprint("e" * 64)
                )
            if name == "deadline":
                request = replace(request, now=NOW + timedelta(hours=1))
            if name == "not_before":
                request = replace(request, now=NOW - timedelta(minutes=3))
            if name == "event_outage":
                store.inject_outage(RecoveryStoreOperation.READ_EVENT)
            if name == "artifact_outage":
                artifacts.outage_object = next(iter(artifacts.values))
            scenarios.append((store, artifacts, request))

        # When
        results: list[RecoveryPreview | None] = []
        token_counts: list[int] = []
        for store, artifacts, request in scenarios:
            intents = MemoryIntentRepository()
            service = TelegramRecoveryPreviewService(
                store,
                artifacts,
                RecoveryConfirmationStore(intents, token_factory=lambda: "token"),
            )
            results.append(service.preview(request))
            token_counts.append(intents.create_calls)

        # Then
        self.assertEqual(results, [None] * len(scenarios))
        self.assertEqual(token_counts, [0] * len(scenarios))
        self.assertTrue(all(artifacts.list_calls == 0 for _, artifacts, _ in scenarios))

    def test_payload_order_or_required_metadata_mismatch_issues_no_intent(self) -> None:
        # Given
        scenarios: list[
            tuple[
                InMemoryTelegramRecoveryStore,
                ExactArtifactReader,
                CaseId,
                TargetFingerprint,
            ]
        ] = []
        for basename, payload in (
            ("final_briefing.json", b'{"parts":["part two","part one","part three"]}'),
            ("telegram_send_manifest.json", b"{}"),
        ):
            store, artifacts, case_id, target = preview_fixture()
            object_name = next(
                name for name in artifacts.values if name.endswith(basename)
            )
            original = artifacts.values[object_name]
            artifacts.values[object_name] = RecoveryArtifact(
                object_name, original.generation, payload
            )
            artifacts.pins = tuple(
                PinnedObject(
                    object_name=pin.object_name,
                    generation=pin.generation,
                    byte_sha256=(
                        hashlib.sha256(payload).hexdigest()
                        if pin.object_name == object_name
                        else pin.byte_sha256
                    ),
                )
                for pin in artifacts.pins
            )
            scenarios.append((store, artifacts, case_id, target))

        # When
        token_counts: list[int] = []
        for store, artifacts, case_id, target in scenarios:
            intents = MemoryIntentRepository()
            service = TelegramRecoveryPreviewService(
                store,
                artifacts,
                RecoveryConfirmationStore(intents, token_factory=lambda: "token"),
            )
            self.assertIsNone(
                service.preview(RecoveryPreviewRequest(case_id, "actor", target, NOW))
            )
            token_counts.append(intents.create_calls)

        # Then
        self.assertEqual(token_counts, [0, 0])
        self.assertTrue(
            all(artifacts.list_calls == 0 for _, artifacts, _, _ in scenarios)
        )

    def test_missing_aggregate_is_read_only(self) -> None:
        # Given
        store, artifacts, _, target = preview_fixture()
        case_id = CaseId("case-missing")
        intents = MemoryIntentRepository()
        service = TelegramRecoveryPreviewService(
            store,
            artifacts,
            RecoveryConfirmationStore(intents, token_factory=lambda: "token"),
        )

        # When
        result = service.preview(RecoveryPreviewRequest(case_id, "actor", target, NOW))

        # Then
        self.assertIsNone(result)
        self.assertEqual(intents.create_calls, 0)


if __name__ == "__main__":
    _ = unittest.main()
