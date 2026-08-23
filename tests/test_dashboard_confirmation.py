from __future__ import annotations

from datetime import UTC, datetime, timedelta
import unittest

from market_briefing.dashboard_confirmation import (
    ConfirmationError,
    ConfirmationIntent,
    ConfirmationStore,
)
from market_briefing.dashboard_operation_models import (
    DashboardOperationKind,
)


NOW = datetime(2026, 7, 25, 8, 0, tzinfo=UTC)
ACTOR = "accounts.google.com:operator@example.com"


def _intent() -> ConfirmationIntent:
    return ConfirmationIntent(
        request_id="request-1",
        actor_id=ACTOR,
        operation_kind=DashboardOperationKind.PAUSE_SCHEDULER,
        target_briefings=("closing_briefing",),
        plan_digest="a" * 64,
        runtime_fingerprint="b" * 64,
        expires_at=NOW + timedelta(seconds=120),
    )


class DashboardConfirmationTests(unittest.TestCase):
    def test_confirmation_is_single_use(self) -> None:
        store = ConfirmationStore(token_factory=lambda: "one-time-token")
        token = store.issue(_intent(), now=NOW)

        consumed = store.consume(token, actor_id=ACTOR, now=NOW)

        self.assertEqual(consumed.request_id, "request-1")
        with self.assertRaises(ConfirmationError) as raised:
            store.consume(token, actor_id=ACTOR, now=NOW)
        self.assertEqual(str(raised.exception), "confirmation_not_found")

    def test_confirmation_rejects_other_actor_without_consuming_token(
        self,
    ) -> None:
        store = ConfirmationStore(token_factory=lambda: "actor-bound-token")
        token = store.issue(_intent(), now=NOW)

        with self.assertRaises(ConfirmationError) as raised:
            store.consume(token, actor_id="other-actor", now=NOW)

        self.assertEqual(str(raised.exception), "confirmation_actor_mismatch")
        self.assertEqual(
            store.consume(token, actor_id=ACTOR, now=NOW).request_id,
            "request-1",
        )

    def test_expired_confirmation_is_removed(self) -> None:
        store = ConfirmationStore(token_factory=lambda: "expired-token")
        token = store.issue(_intent(), now=NOW)

        with self.assertRaises(ConfirmationError) as raised:
            store.consume(
                token,
                actor_id=ACTOR,
                now=NOW + timedelta(seconds=121),
            )

        self.assertEqual(str(raised.exception), "confirmation_expired")
        with self.assertRaises(ConfirmationError):
            store.consume(token, actor_id=ACTOR, now=NOW)

    def test_store_keeps_only_token_digest(self) -> None:
        store = ConfirmationStore(token_factory=lambda: "raw-secret-token")

        token = store.issue(_intent(), now=NOW)

        self.assertEqual(token, "raw-secret-token")
        self.assertNotIn("raw-secret-token", repr(store))


if __name__ == "__main__":
    unittest.main()
