from __future__ import annotations

from datetime import UTC, date, datetime
import unittest

from pydantic import ValidationError

from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditEvent,
)


class DashboardPublicationAuditEventTests(unittest.TestCase):
    def test_event_captures_verified_publication_access_metadata(self) -> None:
        event = DashboardPublicationAuditEvent(
            request_id="request-1",
            created_at=datetime(2026, 8, 3, 11, 0, tzinfo=UTC),
            actor_id="iap-subject-123",
            actor_email="operator@example.com",
            date_kst=date(2026, 8, 3),
            briefing_type="weekly_strategy_report",
            namespace="market-briefing-weekly-strategy-report-abc12",
            content_hash="c" * 64,
            asset_id="pdf",
            asset_checksum="2" * 64,
            action="attachment",
        )

        self.assertEqual(event.actor_id, "iap-subject-123")
        self.assertEqual(event.actor_email, "operator@example.com")
        self.assertEqual(event.date_kst, date(2026, 8, 3))
        self.assertEqual(event.asset_id, "pdf")
        self.assertEqual(event.asset_checksum, "2" * 64)
        self.assertEqual(event.action, "attachment")

    def test_event_is_frozen_and_rejects_non_allowlisted_asset(self) -> None:
        payload = {
            "request_id": "request-1",
            "created_at": datetime(2026, 8, 3, 11, 0, tzinfo=UTC),
            "actor_id": "iap-subject-123",
            "actor_email": "operator@example.com",
            "date_kst": date(2026, 8, 3),
            "briefing_type": "weekly_strategy_report",
            "namespace": "market-briefing-weekly-strategy-report-abc12",
            "content_hash": "c" * 64,
            "asset_id": "raw-object-key",
            "asset_checksum": "2" * 64,
            "action": "attachment",
        }

        with self.assertRaises(ValidationError):
            DashboardPublicationAuditEvent.model_validate(payload)

        payload["asset_id"] = "html"
        event = DashboardPublicationAuditEvent.model_validate(payload)
        with self.assertRaises(ValidationError):
            event.asset_id = "pdf"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
