from __future__ import annotations

from datetime import UTC, datetime
import json
import unittest

from market_briefing.dashboard_gcs_audit import GcsDashboardAuditStore
from market_briefing.dashboard_operation_audit import (
    DashboardOperationAuditEvent,
)
from market_briefing.dashboard_operation_models import (
    DashboardOperationKind,
    OperationRisk,
)
from tests.test_dashboard_gcs_audit import FakeBlob, FakeBucket, FakeClient


class DashboardOperationAuditTests(unittest.TestCase):
    def test_operation_event_uses_sequenced_create_only_key(self) -> None:
        blob = FakeBlob()
        bucket = FakeBucket(blob)
        store = GcsDashboardAuditStore(
            FakeClient(bucket),
            "dashboard-audit-bucket",
        )
        event = DashboardOperationAuditEvent(
            request_id="request-1",
            sequence=2,
            created_at=datetime(2026, 7, 25, 8, 0, tzinfo=UTC),
            actor_id="accounts.google.com:operator@example.com",
            operation_kind=DashboardOperationKind.PAUSE_SCHEDULER,
            risk=OperationRisk.L2,
            target_briefings=("closing_briefing",),
            status="confirmed",
            plan_digest="a" * 64,
            runtime_fingerprint="b" * 64,
        )

        store.append(event)

        self.assertEqual(
            bucket.keys,
            [
                "dashboard_audit/2026-07-25/request-1/"
                "02-confirmed.json"
            ],
        )
        payload, content_type, generation = blob.uploads[0]
        self.assertEqual(content_type, "application/json")
        self.assertEqual(generation, 0)
        parsed = json.loads(payload)
        self.assertEqual(parsed["operation_kind"], "pause_scheduler")
        self.assertNotIn("token", payload.lower())
        self.assertNotIn("credential", payload.lower())

    def test_event_rejects_raw_error_or_payload_fields(self) -> None:
        field_names = set(DashboardOperationAuditEvent.model_fields)

        self.assertNotIn("raw_error", field_names)
        self.assertNotIn("request_payload", field_names)
        self.assertNotIn("response_body", field_names)
        self.assertNotIn("credential_path", field_names)


if __name__ == "__main__":
    unittest.main()
