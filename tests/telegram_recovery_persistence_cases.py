from __future__ import annotations

from datetime import timedelta
from typing import Final
import unittest

from pydantic import TypeAdapter, ValidationError

from market_briefing.json_types import JsonObject, json_list, json_object
from market_briefing.telegram_recovery_envelope import TelegramRecoveryEnvelope
from market_briefing.telegram_recovery_identities import EventId, EventSequence
from market_briefing.telegram_recovery_reducer import (
    RecoverySnapshot,
    RecoveryTransitionError,
    append_recovery_event,
    replay_recovery,
)
from tests.telegram_recovery_test_support import (
    DEADLINE,
    LEASE_EXPIRES,
    PART_THREE_AUTHORITY,
    PART_TWO_AUTHORITY,
    approval_requested,
    attempt_prepared,
    case_closed,
    legal_recovery_events,
    part_sent,
    recovery_envelope,
    recovery_origin,
    retryable_opened_event,
    terminal_opened_event,
    unknown_opened_event,
)


_JSON_OBJECT_ADAPTER: Final[TypeAdapter[JsonObject]] = TypeAdapter(JsonObject)


class TelegramRecoveryPersistenceTests(unittest.TestCase):
    def test_serialized_envelope_contains_events_not_mutable_projections(self) -> None:
        envelope = recovery_envelope(legal_recovery_events()[:6])
        payload = _JSON_OBJECT_ADAPTER.validate_json(envelope.model_dump_json())

        self.assertEqual(
            set(payload),
            {
                "schema_version",
                "case_id",
                "origin",
                "parts",
                "events",
                "logical_revision",
            },
        )
        forbidden = {
            "state",
            "approval",
            "lease",
            "attempt",
            "reconciliation",
            "part_status",
            "retry_gate",
            "derived_state",
        }
        self.assertTrue(forbidden.isdisjoint(payload))
        self.assertTrue(
            all(
                set(json_object(part)) == {"part_id", "part_index", "payload_digest"}
                for part in json_list(payload["parts"])
            )
        )

    def test_event_only_envelope_roundtrips_through_pydantic_load(self) -> None:
        envelope = recovery_envelope(legal_recovery_events())

        loaded = TelegramRecoveryEnvelope.model_validate_json(
            envelope.model_dump_json()
        )

        self.assertEqual(loaded, envelope)
        self.assertEqual(replay_recovery(loaded), replay_recovery(envelope))

    def test_every_valid_resume_prefix_loads_and_derives_identically(self) -> None:
        events = legal_recovery_events()
        first = recovery_envelope(events[:1])
        snapshot = RecoverySnapshot(first, replay_recovery(first))

        for length in range(1, len(events) + 1):
            if length > 1:
                snapshot = append_recovery_event(snapshot, events[length - 1])
            loaded = TelegramRecoveryEnvelope.model_validate_json(
                snapshot.envelope.model_dump_json()
            )
            self.assertEqual(replay_recovery(loaded), snapshot.view)

    def test_every_impossible_suffix_is_rejected_at_load_boundary(self) -> None:
        opened = retryable_opened_event()
        legal = legal_recovery_events()
        impossible = (
            ("wrong_part", (opened,), approval_requested(2, PART_THREE_AUTHORITY)),
            (
                "deadline_equality",
                (opened,),
                approval_requested(2, PART_TWO_AUTHORITY).model_copy(
                    update={"occurred_at": DEADLINE}
                ),
            ),
            ("sequence_gap", (opened,), approval_requested(3, PART_TWO_AUTHORITY)),
            (
                "event_after_close",
                (opened, case_closed(2)),
                approval_requested(3, PART_TWO_AUTHORITY),
            ),
            (
                "lease_expiry_equality",
                legal[:4],
                attempt_prepared(5, PART_TWO_AUTHORITY, LEASE_EXPIRES),
            ),
            ("second_preparation", legal[:5], attempt_prepared(6, PART_TWO_AUTHORITY)),
            ("second_outcome", legal[:6], part_sent(7, PART_TWO_AUTHORITY, 204)),
            (
                "duplicate_message_id",
                legal[:5],
                part_sent(6, PART_TWO_AUTHORITY, 101),
            ),
            (
                "terminal_retry",
                (terminal_opened_event(),),
                approval_requested(2, PART_TWO_AUTHORITY),
            ),
            (
                "unknown_authority",
                (unknown_opened_event(),),
                approval_requested(2, PART_TWO_AUTHORITY),
            ),
        )

        for label, prefix, suffix in impossible:
            base = recovery_envelope(prefix)
            candidate = base.model_copy(
                update={
                    "events": (*prefix, suffix),
                    "logical_revision": EventSequence(len(prefix) + 1),
                }
            )
            with self.subTest(case=label), self.assertRaises(ValidationError):
                _ = TelegramRecoveryEnvelope.model_validate_json(
                    candidate.model_dump_json()
                )

    def test_malformed_sequence_and_logical_revision_are_rejected(self) -> None:
        opened = retryable_opened_event()
        skipped = approval_requested(3, PART_TWO_AUTHORITY)
        base = recovery_envelope((opened,))
        candidates = (
            base.model_copy(update={"logical_revision": EventSequence(2)}),
            base.model_copy(
                update={
                    "events": (opened, skipped),
                    "logical_revision": EventSequence(2),
                }
            ),
        )

        for candidate in candidates:
            with (
                self.subTest(revision=candidate.logical_revision),
                self.assertRaises((ValidationError, RecoveryTransitionError)),
            ):
                _ = TelegramRecoveryEnvelope.model_validate_json(
                    candidate.model_dump_json()
                )

    def test_origin_deadline_is_immutable_and_cannot_be_extended(self) -> None:
        origin = recovery_origin()

        with self.assertRaises(ValidationError):
            origin.case_deadline = DEADLINE + timedelta(minutes=1)

    def test_envelope_rejects_mutable_projection_fields(self) -> None:
        payload = recovery_envelope((retryable_opened_event(),)).model_dump(
            mode="python"
        )

        for field in ("state", "approval", "lease", "reconciliation", "retry_gate"):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                _ = TelegramRecoveryEnvelope.model_validate(
                    {**payload, field: "forbidden"}
                )

    def test_stale_snapshot_cannot_append(self) -> None:
        envelope = recovery_envelope((retryable_opened_event(),))
        view = replay_recovery(envelope)
        stale_envelope = envelope.model_copy(
            update={"logical_revision": EventSequence(2)}
        )
        stale = RecoverySnapshot(stale_envelope, view)

        with self.assertRaises(RecoveryTransitionError):
            _ = append_recovery_event(stale, approval_requested(2, PART_TWO_AUTHORITY))

    def test_duplicate_prepared_suffix_rejects_on_repeated_resume(self) -> None:
        events = legal_recovery_events()[:5]
        duplicate = attempt_prepared(6, PART_TWO_AUTHORITY).model_copy(
            update={
                "event_id": EventId("duplicate-prepared"),
                "attempt_id": "attempt-other",
            }
        )
        valid = recovery_envelope(events)
        malformed = valid.model_copy(
            update={
                "events": (*events, duplicate),
                "logical_revision": EventSequence(6),
            }
        )

        for _interruption in range(3):
            with self.assertRaises(ValidationError):
                _ = TelegramRecoveryEnvelope.model_validate_json(
                    malformed.model_dump_json()
                )
