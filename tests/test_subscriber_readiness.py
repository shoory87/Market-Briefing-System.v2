from __future__ import annotations

import unittest

from market_briefing.subscriber_readiness import (
    ReadinessResponse,
    healthy_readiness,
    not_ready_readiness,
)


class SubscriberReadinessTests(unittest.TestCase):
    def test_healthy_snapshot_serializes_as_ok(self):
        response = ReadinessResponse.from_snapshot(healthy_readiness())

        self.assertEqual(response.status, "ok")
        self.assertEqual(response.failed_checks, ())

    def test_failed_snapshot_deduplicates_safe_check_names(self):
        response = ReadinessResponse.from_snapshot(
            not_ready_readiness("firestore", "firestore", "secret_manager")
        )

        self.assertEqual(response.status, "not_ready")
        self.assertEqual(response.failed_checks, ("firestore", "secret_manager"))

    def test_explicit_not_ready_stays_not_ready_without_details(self):
        self.assertFalse(not_ready_readiness().ready)


if __name__ == "__main__":
    unittest.main()
