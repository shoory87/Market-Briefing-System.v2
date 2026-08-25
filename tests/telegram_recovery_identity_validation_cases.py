from __future__ import annotations

import hmac
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from market_briefing.telegram_recovery_identities import (
    PartIndex,
    RecoveryContractError,
    TargetFingerprint,
    TelegramMessageId,
)
from market_briefing.telegram_recovery_identity import (
    ApprovalPlanInput,
    KnownSentMessage,
    canonical_approval_plan,
    canonical_origin,
    canonical_part,
    target_fingerprints_match,
)
from market_briefing.telegram_recovery_identity_inputs import (
    RequestOption,
)
from tests.telegram_recovery_identity_test_support import (
    OriginFixtureChanges,
    origin_input,
    target_input,
)


class TelegramRecoveryIdentityValidationTests(unittest.TestCase):
    def test_rejects_empty_duplicate_and_boolean_boundary_values(self) -> None:
        # Given / When / Then
        with self.assertRaises((ValidationError, RecoveryContractError)):
            _ = canonical_origin(origin_input(OriginFixtureChanges(pinned_objects=())))
        with self.assertRaises((ValidationError, RecoveryContractError)):
            _ = canonical_origin(origin_input(OriginFixtureChanges(payloads=[])))
        duplicate_pin = origin_input().pinned_objects[0]
        with self.assertRaises((ValidationError, RecoveryContractError)):
            _ = canonical_origin(
                origin_input(
                    OriginFixtureChanges(pinned_objects=(duplicate_pin, duplicate_pin))
                )
            )
        duplicate_options = (
            RequestOption(name="x", value=True),
            RequestOption(name="x", value=False),
        )
        with self.assertRaises((ValidationError, RecoveryContractError)):
            _ = canonical_origin(
                origin_input(
                    OriginFixtureChanges(
                        target=target_input(request_options=duplicate_options)
                    )
                )
            )
        with self.assertRaises((ValidationError, RecoveryContractError)):
            _ = canonical_part(canonical_origin(origin_input()), PartIndex(True))
        with self.assertRaises((ValidationError, RecoveryContractError)):
            _ = KnownSentMessage(
                part_index=PartIndex(1), telegram_message_id=TelegramMessageId(True)
            )
        origin = canonical_origin(origin_input())
        part = canonical_part(origin, PartIndex(2))
        duplicate = KnownSentMessage(
            part_index=PartIndex(1), telegram_message_id=TelegramMessageId(101)
        )
        with self.assertRaises((ValidationError, RecoveryContractError)):
            _ = ApprovalPlanInput(
                origin=origin, part=part, known_sent=(duplicate, duplicate)
            )

    def test_part_request_known_sent_and_plan_bind_exact_order_and_values(self) -> None:
        # Given
        origin = canonical_origin(origin_input())
        part_one = canonical_part(origin, PartIndex(1))
        part_two = canonical_part(origin, PartIndex(2))
        baseline = canonical_approval_plan(
            ApprovalPlanInput(
                origin=origin,
                part=part_two,
                known_sent=(
                    KnownSentMessage(
                        part_index=PartIndex(1),
                        telegram_message_id=TelegramMessageId(101),
                    ),
                ),
            )
        )

        # When
        changed_part = canonical_approval_plan(
            ApprovalPlanInput(origin=origin, part=part_one, known_sent=())
        )
        changed_message = canonical_approval_plan(
            ApprovalPlanInput(
                origin=origin,
                part=part_two,
                known_sent=(
                    KnownSentMessage(
                        part_index=PartIndex(1),
                        telegram_message_id=TelegramMessageId(102),
                    ),
                ),
            )
        )
        changed_order = canonical_approval_plan(
            ApprovalPlanInput(
                origin=origin,
                part=part_two,
                known_sent=(
                    KnownSentMessage(
                        part_index=PartIndex(2),
                        telegram_message_id=TelegramMessageId(202),
                    ),
                    KnownSentMessage(
                        part_index=PartIndex(1),
                        telegram_message_id=TelegramMessageId(101),
                    ),
                ),
            )
        )

        # Then
        self.assertNotEqual(part_one.part_id, part_two.part_id)
        self.assertNotEqual(part_one.request_id, part_two.request_id)
        self.assertNotEqual(changed_part.plan_digest, baseline.plan_digest)
        self.assertNotEqual(
            changed_message.known_sent_digest, baseline.known_sent_digest
        )
        self.assertNotEqual(changed_order.plan_digest, baseline.plan_digest)

    def test_stale_origin_and_part_digests_are_rejected(self) -> None:
        # Given
        origin = canonical_origin(origin_input())
        part = canonical_part(origin, PartIndex(2))
        stale_origins = (
            origin.model_copy(
                update={"target_fingerprint": TargetFingerprint("f" * 64)}
            ),
            origin.model_copy(
                update={"payload_digests": (origin.payload_digests[0], "e" * 64)}
            ),
            origin.model_copy(
                update={
                    "pinned_objects": (
                        origin.pinned_objects[0].model_copy(
                            update={"generation": "stale"}
                        ),
                        *origin.pinned_objects[1:],
                    )
                }
            ),
        )

        # When / Then
        for stale in stale_origins:
            with self.subTest(stale=stale), self.assertRaises(RecoveryContractError):
                _ = canonical_part(stale, PartIndex(2))
        with self.assertRaises(RecoveryContractError):
            _ = canonical_approval_plan(
                ApprovalPlanInput(
                    origin=origin,
                    part=part.model_copy(update={"request_id": "d" * 64}),
                    known_sent=(),
                )
            )

    def test_raw_payload_is_hidden_from_input_serialization_and_repr(self) -> None:
        # Given
        marker = "RAW_PAYLOAD_MARKER"
        value = origin_input(OriginFixtureChanges(payloads=(marker.encode("utf-8"),)))

        # When
        rendered = repr(value)

        # Then
        self.assertNotIn(marker, rendered)

    def test_raw_payload_is_hidden_from_validation_errors(self) -> None:
        # Given
        marker = "RAW_PAYLOAD_ERROR_MARKER"
        invalid = OriginFixtureChanges(payloads=((marker,),))

        # When
        with self.assertRaises(RecoveryContractError) as raised:
            _ = origin_input(invalid)

        # Then
        self.assertNotIn(marker, f"{raised.exception!s}{raised.exception.args}")

    def test_valid_identity_digests_remain_compatible(self) -> None:
        # Given
        origin = canonical_origin(origin_input())
        part = canonical_part(origin, PartIndex(2))

        # When
        plan = canonical_approval_plan(
            ApprovalPlanInput(
                origin=origin,
                part=part,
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
            origin.origin_id,
            "59671d7efb73f88fd1031baf084c6bfa7915516a7667ffd493b3791e57616efa",
        )
        self.assertEqual(
            origin.target_fingerprint,
            "e5a800a7de20fc3af053eab36111e480ecc96b1d30b409e7b830051b4e7c7218",
        )
        self.assertEqual(
            part.part_id,
            "87621f4a60eef4e9179a683126c87b4eb6971de42d1788e7efe1f726e60d2c16",
        )
        self.assertEqual(
            part.request_id,
            "6b5aff0d0ee394e73e82b5be969b94998f9007933d7a5c7d666d77a6649cc266",
        )
        self.assertEqual(
            plan.plan_digest,
            "25b2c475228fa6cabd272ea4865ef2b6135d683f6659b3daab461e58642a2c13",
        )

    def test_output_contains_only_digests_and_pinned_metadata(self) -> None:
        # Given
        raw = origin_input()

        # When
        origin = canonical_origin(raw)
        rendered = origin.model_dump_json() + repr(origin)

        # Then
        for forbidden in (
            "123456:wire-token_A-B",
            "-1001234567890",
            "part one",
            "exact-key",
        ):
            self.assertNotIn(forbidden, rendered)

    def test_target_comparison_uses_constant_time_primitive(self) -> None:
        # Given
        left = TargetFingerprint("a" * 64)
        right = TargetFingerprint("b" * 64)

        # When
        with patch.object(
            hmac, "compare_digest", wraps=hmac.compare_digest
        ) as compared:
            result = target_fingerprints_match(left, right)

        # Then
        self.assertFalse(result)
        compared.assert_called_once_with(left, right)
