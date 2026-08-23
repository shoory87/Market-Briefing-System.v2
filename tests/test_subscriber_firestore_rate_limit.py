from __future__ import annotations

from datetime import datetime, timezone
from dataclasses import replace
import hashlib
from concurrent.futures import ThreadPoolExecutor
import unittest

from market_briefing.subscriber_firestore_rate_limit import (
    FirestoreRateLimitStateError,
    FirestoreSubscriberRateLimiter,
)
from market_briefing.subscriber_firestore import FirestoreSubscriberStateStore
from market_briefing.subscriber_rate_limit import APPROVED_RATE_LIMITS
from tests.test_subscriber_store import _FakeFirestoreClient, _FakeTransaction


class _GeneratorTransaction(_FakeTransaction):
    def get(self, reference):
        return iter((super().get(reference),))


class _GeneratorFirestoreClient(_FakeFirestoreClient):
    def transaction(self):
        return _GeneratorTransaction(self)


class FirestoreSubscriberRateLimiterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 8, 3, 9, 0, tzinfo=timezone.utc)
        self.client = _FakeFirestoreClient()
        self.limiter = FirestoreSubscriberRateLimiter(
            client=self.client,
            database="subscriber-state",
        )

    def test_enforces_window_and_hashes_subject_without_raw_key(self) -> None:
        rule = APPROVED_RATE_LIMITS["pdf"]
        for _ in range(rule.max_requests):
            self.assertTrue(
                self.limiter.check(
                    rule=rule,
                    subject_key="raw-session-subject",
                    now=self.now,
                ).allowed
            )
        denied = self.limiter.check(
            rule=rule,
            subject_key="raw-session-subject",
            now=self.now,
        )
        self.assertFalse(denied.allowed)
        self.assertEqual(denied.retry_after, rule.window_seconds)
        self.assertTrue(
            self.limiter.check(
                rule=rule,
                subject_key="raw-session-subject",
                now=self.now.replace(hour=10),
            ).allowed
        )
        self.assertNotIn("raw-session-subject", repr(self.client.data))
        self.assertEqual(len(self.client.data), 1)

    def test_transaction_retry_preserves_single_window_decision(self) -> None:
        self.client.fail_next_commits = 1
        decision = self.limiter.check(
            rule=APPROVED_RATE_LIMITS["public"],
            subject_key="subject",
            now=self.now,
        )
        self.assertTrue(decision.allowed)
        self.assertGreaterEqual(self.client.commit_attempts, 2)

    def test_unwraps_firestore_generator_snapshot(self) -> None:
        client = _GeneratorFirestoreClient()
        limiter = FirestoreSubscriberRateLimiter(client=client, database="subscriber-state")

        decision = limiter.check(
            rule=APPROVED_RATE_LIMITS["public"],
            subject_key="generator-subject",
            now=self.now,
        )

        self.assertTrue(decision.allowed)

    def test_concurrent_instances_share_one_window_without_exceeding_limit(self) -> None:
        rule = APPROVED_RATE_LIMITS["pdf"]
        peers = tuple(
            FirestoreSubscriberRateLimiter(
                client=self.client,
                database="subscriber-state",
            )
            for _ in range(2)
        )

        def consume(index: int) -> bool:
            return peers[index % len(peers)].check(
                rule=rule,
                subject_key="same-subject",
                now=self.now,
            ).allowed

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = tuple(executor.map(consume, range(12)))
        self.assertEqual(sum(results), rule.max_requests)

    def test_corrupt_state_fails_closed_without_returning_allow(self) -> None:
        rule = APPROVED_RATE_LIMITS["invite_exchange"]
        digest = hashlib.sha256(b"invite_exchange:subject").hexdigest()
        self.client.data[f"subscriber_rate_limits/{rule.name}-{digest}"] = {
            "events": ["not-a-timestamp"]
        }
        with self.assertRaises(FirestoreRateLimitStateError):
            self.limiter.check(rule=rule, subject_key="subject", now=self.now)

    def test_database_mismatch_is_rejected_before_document_access(self) -> None:
        with self.assertRaises(ValueError):
            FirestoreSubscriberRateLimiter(client=self.client, database="other")
        self.assertEqual(self.client.document_paths, [])

    def test_cloud_core_configuration_accepts_distributed_adapter(self) -> None:
        from tests.test_subscriber_core import services

        configured = replace(
            services(),
            app_env="cloud",
            rate_limiter=self.limiter,
        )
        self.assertEqual(configured.app_env, "cloud")

    def test_rate_limit_collection_is_part_of_database_allowlist(self) -> None:
        self.assertIn(
            FirestoreSubscriberRateLimiter.COLLECTION,
            FirestoreSubscriberStateStore.collection_names(),
        )


if __name__ == "__main__":
    unittest.main()
