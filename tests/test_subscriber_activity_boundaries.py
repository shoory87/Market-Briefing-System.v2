from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest
from uuid import uuid4

from market_briefing.subscriber_audit_storage import (
    GcsSubscriberAuditStore,
    InMemorySubscriberAuditStore,
    SubscriberActivityReadModel,
)
from tests.test_subscriber_audit import _FakeClient, _event


UTC = timezone.utc


class SubscriberActivityBoundaryTests(unittest.TestCase):
    def test_readers_exclude_same_day_future_events(self) -> None:
        now = datetime(2026, 8, 1, 12, tzinfo=UTC)
        stores = (
            InMemorySubscriberAuditStore(
                activity_view=SubscriberActivityReadModel(now=lambda: now)
            ),
            GcsSubscriberAuditStore(
                _FakeClient(),
                "subscriber-audit-test",
                activity_view=SubscriberActivityReadModel(now=lambda: now),
            ),
        )

        for store in stores:
            store.append_create_only(_event(occurred_at=now))
            store.append_create_only(
                _event(
                    event_id=str(uuid4()),
                    occurred_at=now + timedelta(hours=1),
                )
            )

            summaries = store.activity_for_subscriber(
                subscriber_id="subscriber-1",
                now=now,
                limit=100,
            )

            self.assertEqual(len(summaries), 1)
            self.assertEqual(summaries[0].event_count, 1)
            self.assertEqual(summaries[0].last_seen, now)
