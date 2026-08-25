from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import unittest

from pydantic import ValidationError

from market_briefing.telegram_recovery_confirmation import (
    LookupActorMismatch,
    LookupExpired,
    LookupStale,
    LookupValid,
    RecoveryConfirmationBinding,
    RecoveryConfirmationError,
    RecoveryConfirmationIssue,
    RecoveryConfirmationStore,
    RecoveryConfirmationToken,
)
from tests.telegram_recovery_confirmation_test_support import (
    ACTOR,
    RAW_TOKEN,
    confirmation_binding,
    confirmation_request,
    confirmation_store,
    issue_confirmation,
    lookup_confirmation,
)
from tests.telegram_recovery_confirmation_sqlite_support import (
    LocalSqliteRecoveryConfirmationIntentRepository,
    read_raw_confirmation_row,
)
from market_briefing.telegram_recovery_identities import (
    EventSequence,
    OriginId,
)
from market_briefing.telegram_recovery_reducer import replay_recovery
from market_briefing.telegram_recovery_store import (
    InMemoryTelegramRecoveryStore,
    RecoveryStoreConflictError,
    StorageGeneration,
)
from tests.telegram_recovery_test_support import (
    DEADLINE,
    PART_TWO_AUTHORITY,
    START,
    approval_requested,
    legal_recovery_events,
    part_ref,
    recovery_envelope,
)


class TelegramRecoveryConfirmationTests(unittest.TestCase):
    def test_actor_mismatch_changes_neither_intent_nor_aggregate(self) -> None:
        # Given
        with TemporaryDirectory() as directory:
            confirmations = confirmation_store(Path(directory) / "intents.db")
            token = issue_confirmation(confirmations)
            aggregate = InMemoryTelegramRecoveryStore(
                case_generations=(StorageGeneration("7"),),
                catalog_generations=(
                    StorageGeneration("catalog-7"),
                    StorageGeneration("catalog-8"),
                ),
            )
            created = aggregate.create_case(
                recovery_envelope(legal_recovery_events()[:1]),
                expected_catalog_generation=aggregate.read_catalog().generation,
            )

            # When
            mismatch = lookup_confirmation(
                confirmations, token, confirmation_request(actor="other-iap-subject")
            )

            # Then
            self.assertIsInstance(mismatch, LookupActorMismatch)
            self.assertEqual(aggregate.read_case(created.envelope.case_id), created)
            self.assertIsInstance(
                lookup_confirmation(confirmations, token), LookupValid
            )

    def test_expiry_is_case_capped_and_rejected_at_equality(self) -> None:
        # Given
        with TemporaryDirectory() as directory:
            store = confirmation_store(Path(directory) / "intents.db")
            issued_at = DEADLINE - timedelta(seconds=60)
            token = issue_confirmation(store, issued_at=issued_at)

            # When
            before = lookup_confirmation(
                store,
                token,
                confirmation_request(now=DEADLINE - timedelta(microseconds=1)),
            )
            equality = lookup_confirmation(
                store, token, confirmation_request(now=DEADLINE)
            )

            # Then
            if not isinstance(before, LookupValid):
                self.fail(f"expected valid lookup, got {type(before).__name__}")
            self.assertEqual(before.intent.approval_expires_at, DEADLINE)
            self.assertIsInstance(equality, LookupExpired)

    def test_same_actor_current_state_drift_returns_typed_stale(self) -> None:
        # Given
        with TemporaryDirectory() as directory:
            store = confirmation_store(Path(directory) / "intents.db")
            token = issue_confirmation(store)
            stale_bindings = (
                confirmation_binding().model_copy(
                    update={"logical_revision": EventSequence(2)}
                ),
                confirmation_binding().model_copy(update={"plan_digest": "e" * 64}),
                confirmation_binding().model_copy(
                    update={"origin_id": OriginId("origin-2")}
                ),
                confirmation_binding().model_copy(update={"part": part_ref(3)}),
            )

            # When / Then
            for current in stale_bindings:
                with self.subTest(current=current):
                    self.assertIsInstance(
                        lookup_confirmation(
                            store, token, confirmation_request(binding=current)
                        ),
                        LookupStale,
                    )

    def test_raw_token_is_redacted_and_cross_instance_lookup_is_durable(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as directory:
            database = Path(directory) / "intents.db"
            issuer = confirmation_store(database)
            token = issue_confirmation(issuer)

            # When
            restarted = confirmation_store(database)
            result = lookup_confirmation(restarted, token)
            row = read_raw_confirmation_row(database)
            if row is None or len(row) != 2:
                self.fail("confirmation row missing")
            digest, payload = row

            # Then
            self.assertIsInstance(result, LookupValid)
            self.assertEqual(digest, hashlib.sha256(RAW_TOKEN.encode()).hexdigest())
            self.assertNotIn(RAW_TOKEN, payload)
            self.assertNotIn(RAW_TOKEN, repr(token))
            self.assertNotIn(RAW_TOKEN, repr(restarted))

    def test_duplicate_lookups_are_lookup_only_and_aggregate_cas_has_one_winner(
        self,
    ) -> None:
        # Given
        with TemporaryDirectory() as directory:
            raw_tokens = iter(("competing-intent-one", "competing-intent-two"))
            confirmations = RecoveryConfirmationStore(
                LocalSqliteRecoveryConfirmationIntentRepository(
                    Path(directory) / "intents.db"
                ),
                token_factory=lambda: next(raw_tokens),
            )
            tokens = (
                issue_confirmation(confirmations),
                issue_confirmation(confirmations),
            )
            aggregate = InMemoryTelegramRecoveryStore(
                case_generations=(StorageGeneration("7"), StorageGeneration("42")),
                catalog_generations=(
                    StorageGeneration("catalog-7"),
                    StorageGeneration("catalog-42"),
                ),
            )
            created = aggregate.create_case(
                recovery_envelope(legal_recovery_events()[:1]),
                expected_catalog_generation=aggregate.read_catalog().generation,
            )
            barrier = Barrier(3)
            outcomes: list[str] = []
            outcome_lock = Lock()

            def contend(token: RecoveryConfirmationToken) -> None:
                observed = aggregate.read_case(created.envelope.case_id)
                lookup = lookup_confirmation(confirmations, token)
                _ = barrier.wait()
                try:
                    _ = aggregate.compare_and_swap_case(
                        recovery_envelope(
                            (
                                legal_recovery_events()[0],
                                approval_requested(2, PART_TWO_AUTHORITY),
                            )
                        ),
                        expected_generation=observed.generation,
                    )
                    outcome = "winner"
                except RecoveryStoreConflictError:
                    outcome = "conflict"
                with outcome_lock:
                    outcomes.append(f"{lookup.status}:{outcome}")

            # When
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = (
                    pool.submit(contend, tokens[0]),
                    pool.submit(contend, tokens[1]),
                )
                _ = barrier.wait()
                for future in futures:
                    future.result(timeout=2)

            # Then
            self.assertEqual(outcomes.count("LOOKUP_VALID:winner"), 1)
            self.assertEqual(outcomes.count("LOOKUP_VALID:conflict"), 1)
            current = confirmation_binding().model_copy(
                update={
                    "logical_revision": EventSequence(2),
                    "case_generation": StorageGeneration("42"),
                }
            )
            for token in tokens:
                self.assertIsInstance(
                    lookup_confirmation(
                        confirmations, token, confirmation_request(binding=current)
                    ),
                    LookupStale,
                )
                self.assertFalse(hasattr(token, "consume"))

    def test_malformed_binding_actor_and_nonlowest_part_are_rejected(self) -> None:
        # Given
        payload = confirmation_binding().model_dump(mode="python")
        malformed = (
            {**payload, "case_id": "bad/case"},
            {**payload, "origin_id": ""},
            {**payload, "logical_revision": True},
            {**payload, "part": {"part_id": "part-0", "part_index": 0}},
            {**payload, "plan_digest": "not-a-digest"},
        )

        # When / Then
        for candidate in malformed:
            with self.subTest(candidate=candidate), self.assertRaises(ValidationError):
                _ = RecoveryConfirmationBinding.model_validate(candidate)
        with TemporaryDirectory() as directory:
            store = confirmation_store(Path(directory) / "intents.db")
            with self.assertRaises((ValidationError, RecoveryConfirmationError)):
                _ = store.issue(
                    RecoveryConfirmationIssue(
                        binding=confirmation_binding(),
                        actor_subject="",
                        view=replay_recovery(
                            recovery_envelope(legal_recovery_events()[:1])
                        ),
                        issued_at=START,
                    )
                )
            wrong_part = confirmation_binding().model_copy(update={"part": part_ref(3)})
            with self.assertRaisesRegex(
                RecoveryConfirmationError, "part_not_lowest_eligible"
            ):
                _ = store.issue(
                    RecoveryConfirmationIssue(
                        binding=wrong_part,
                        actor_subject=ACTOR,
                        view=replay_recovery(
                            recovery_envelope(legal_recovery_events()[:1])
                        ),
                        issued_at=START,
                    )
                )


if __name__ == "__main__":
    _ = unittest.main()
