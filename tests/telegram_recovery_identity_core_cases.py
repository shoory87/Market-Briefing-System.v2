from __future__ import annotations

import unittest


from market_briefing.telegram_recovery_identities import (
    PartIndex,
    RecoveryContractError,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_identity import (
    ApprovalPlanInput,
    KnownSentMessage,
    canonical_approval_plan,
    canonical_origin,
    canonical_part,
)
from market_briefing.telegram_recovery_identity_inputs import (
    RequestOption,
)
from tests.telegram_recovery_identity_test_support import (
    DIGEST_B,
    OriginFixtureChanges,
    origin_input,
    target_input,
)


class TelegramRecoveryIdentityCoreTests(unittest.TestCase):
    def test_identical_pinned_input_produces_stable_complete_identities(self) -> None:
        # Given
        first_input = origin_input()
        second_input = origin_input()

        # When
        first_origin = canonical_origin(first_input)
        second_origin = canonical_origin(second_input)
        first_part = canonical_part(first_origin, PartIndex(2))
        second_part = canonical_part(second_origin, PartIndex(2))
        first_plan = canonical_approval_plan(
            ApprovalPlanInput(
                origin=first_origin,
                part=first_part,
                known_sent=(
                    KnownSentMessage(
                        part_index=PartIndex(1),
                        telegram_message_id=TelegramMessageId(101),
                    ),
                ),
            )
        )
        second_plan = canonical_approval_plan(
            ApprovalPlanInput(
                origin=second_origin,
                part=second_part,
                known_sent=(
                    KnownSentMessage(
                        part_index=PartIndex(1),
                        telegram_message_id=TelegramMessageId(101),
                    ),
                ),
            )
        )

        # Then
        self.assertEqual(
            (first_origin.origin_id, first_part.part_id, first_plan.plan_digest),
            (second_origin.origin_id, second_part.part_id, second_plan.plan_digest),
        )
        self.assertEqual(len(first_origin.payload_digests), 2)
        self.assertEqual(first_plan.request_id, first_part.request_id)

    def test_origin_changes_for_every_authoritative_execution_field(self) -> None:
        # Given
        baseline_input = origin_input()
        baseline = canonical_origin(baseline_input).origin_id
        mutations = (
            origin_input(
                OriginFixtureChanges(
                    execution=baseline_input.execution.model_copy(
                        update={"execution_id": "execution-20260823-other"}
                    )
                )
            ),
            origin_input(
                OriginFixtureChanges(original_idempotency_key="closing:changed")
            ),
            origin_input(
                OriginFixtureChanges(
                    pinned_objects=(
                        baseline_input.pinned_objects[0].model_copy(
                            update={"object_name": "scheduled_outputs/run/other.json"}
                        ),
                        *baseline_input.pinned_objects[1:],
                    )
                )
            ),
            origin_input(
                OriginFixtureChanges(
                    pinned_objects=(
                        baseline_input.pinned_objects[0].model_copy(
                            update={"generation": "174922"}
                        ),
                        *baseline_input.pinned_objects[1:],
                    )
                )
            ),
            origin_input(
                OriginFixtureChanges(
                    pinned_objects=(
                        baseline_input.pinned_objects[0].model_copy(
                            update={"byte_sha256": DIGEST_B}
                        ),
                        *baseline_input.pinned_objects[1:],
                    )
                )
            ),
            origin_input(
                OriginFixtureChanges(payloads=(b"part one\n", b"part two\x01"))
            ),
            origin_input(
                OriginFixtureChanges(payloads=(b"part two\x00", b"part one\n"))
            ),
            origin_input(OriginFixtureChanges(payloads=(b"part one\n",))),
        )

        # When / Then
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                self.assertNotEqual(canonical_origin(mutation).origin_id, baseline)

    def test_target_binds_wire_values_method_options_and_payload_order(self) -> None:
        # Given
        baseline_input = origin_input()
        baseline = canonical_origin(baseline_input).target_fingerprint
        target = baseline_input.target
        mutations = (
            target_input(bot_token="123456:rotated"),
            target_input(chat_id="-100999"),
            target_input(message_thread_id="43"),
            target_input(request_method="PUT"),
            target_input(
                request_options=(
                    RequestOption(name="disable_web_page_preview", value=False),
                    RequestOption(name="parse_mode", value="none"),
                )
            ),
            target_input(
                request_options=(
                    *target.request_options,
                    RequestOption(name="protect_content", value=True),
                )
            ),
        )

        # When / Then
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                changed = canonical_origin(
                    origin_input(OriginFixtureChanges(target=mutation))
                ).target_fingerprint
                self.assertNotEqual(changed, baseline)
        reversed_payloads = origin_input(
            OriginFixtureChanges(payloads=(b"part two\x00", b"part one\n"))
        )
        self.assertNotEqual(
            canonical_origin(reversed_payloads).target_fingerprint, baseline
        )

    def test_empty_thread_normalizes_to_absent_but_nonempty_thread_is_exact(
        self,
    ) -> None:
        # Given
        absent = target_input(message_thread_id=None)
        empty = target_input(message_thread_id=" \t")
        exact = target_input(message_thread_id=" 42 ")
        normalized = target_input(message_thread_id="42")

        # When
        absent_fingerprint = canonical_origin(
            origin_input(OriginFixtureChanges(target=absent))
        ).target_fingerprint
        empty_fingerprint = canonical_origin(
            origin_input(OriginFixtureChanges(target=empty))
        ).target_fingerprint

        # Then
        self.assertEqual(empty_fingerprint, absent_fingerprint)
        exact_fingerprint = canonical_origin(
            origin_input(OriginFixtureChanges(target=exact))
        ).target_fingerprint
        normalized_fingerprint = canonical_origin(
            origin_input(OriginFixtureChanges(target=normalized))
        ).target_fingerprint
        self.assertEqual(exact_fingerprint, normalized_fingerprint)

    def test_namespace_and_run_dir_are_validated_metadata_not_authority(self) -> None:
        # Given
        baseline_input = origin_input()
        changed_context = baseline_input.execution.model_copy(
            update={
                "production_namespace": "2026-08-24/closing_briefing/display-only",
                "run_dir": "other/display/path",
            }
        )

        # When
        baseline = canonical_origin(baseline_input)
        changed = canonical_origin(
            origin_input(OriginFixtureChanges(execution=changed_context))
        )

        # Then
        self.assertEqual(changed.origin_id, baseline.origin_id)
        self.assertEqual(changed.target_fingerprint, baseline.target_fingerprint)

    def test_rejects_service_wide_missing_reused_or_malformed_execution_identity(
        self,
    ) -> None:
        # Given
        baseline = origin_input().execution
        invalid_contexts = (
            baseline.model_copy(update={"execution_id": ""}),
            baseline.model_copy(update={"execution_id": baseline.k_service}),
            baseline.model_copy(
                update={"used_execution_ids": (baseline.execution_id,)}
            ),
            baseline.model_copy(update={"production_namespace": "only/two"}),
            baseline.model_copy(update={"production_namespace": "one/two/three/four"}),
            baseline.model_copy(update={"production_namespace": "one/../three"}),
        )

        # When / Then
        for context in invalid_contexts:
            with (
                self.subTest(context=context),
                self.assertRaises(RecoveryContractError),
            ):
                _ = canonical_origin(
                    origin_input(OriginFixtureChanges(execution=context))
                )
