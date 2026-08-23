from __future__ import annotations

from datetime import UTC, datetime
import json
import unittest
from unittest.mock import patch

from market_briefing.dashboard_dry_run import DryRunAuditEvent, DryRunMode
from market_briefing.dashboard_gcs_audit import GcsDashboardAuditStore
from market_briefing.dashboard_publication_audit import (
    DashboardPublicationAuditEvent,
)


class FakeBlob:
    def __init__(self) -> None:
        self.uploads: list[tuple[str, str, int]] = []

    def upload_from_string(
        self,
        data: str,
        *,
        content_type: str,
        if_generation_match: int,
    ) -> None:
        self.uploads.append((data, content_type, if_generation_match))


class FakeBucket:
    def __init__(self, blob: FakeBlob) -> None:
        self._blob = blob
        self.keys: list[str] = []

    def blob(self, key: str) -> FakeBlob:
        self.keys.append(key)
        return self._blob


class FakeClient:
    def __init__(self, bucket: FakeBucket) -> None:
        self._bucket = bucket

    def bucket(self, bucket_name: str) -> FakeBucket:
        del bucket_name
        return self._bucket


class DashboardGcsAuditTests(unittest.TestCase):
    def test_default_credentials_uses_explicit_project_id(self) -> None:
        bucket = FakeBucket(FakeBlob())
        client = FakeClient(bucket)

        with patch("google.cloud.storage.Client", return_value=client) as client_factory:
            store = GcsDashboardAuditStore.from_default_credentials(
                "dashboard-audit-bucket",
                project_id="marketsignalnote-v2",
            )

        self.assertIsInstance(store, GcsDashboardAuditStore)
        client_factory.assert_called_once_with(project="marketsignalnote-v2")

    def test_append_uses_create_only_object_precondition(self) -> None:
        blob = FakeBlob()
        bucket = FakeBucket(blob)
        store = GcsDashboardAuditStore(FakeClient(bucket), "dashboard-audit-bucket")
        event = DryRunAuditEvent(
            request_id="abc123",
            created_at=datetime(2026, 7, 21, 12, 0, tzinfo=UTC),
            actor_id="accounts.google.com:operator@example.com",
            briefing_type="closing_briefing",
            mode=DryRunMode.SAMPLE,
            status="requested",
        )

        store.append(event)

        self.assertEqual(
            bucket.keys,
            ["dashboard_audit/2026-07-21/abc123/requested.json"],
        )
        payload, content_type, generation = blob.uploads[0]
        self.assertEqual(content_type, "application/json")
        self.assertEqual(generation, 0)
        self.assertEqual(json.loads(payload)["briefing_type"], "closing_briefing")
        self.assertNotIn("token", payload.lower())

    def test_publication_access_uses_fixed_create_only_key_without_actor(self) -> None:
        blob = FakeBlob()
        bucket = FakeBucket(blob)
        store = GcsDashboardAuditStore(FakeClient(bucket), "dashboard-audit-bucket")
        event = DashboardPublicationAuditEvent(
            request_id="publication-request-1",
            created_at=datetime(2026, 8, 3, 11, 0, tzinfo=UTC),
            actor_id="iap-subject-123",
            actor_email="operator@example.com",
            date_kst=datetime(2026, 8, 3, tzinfo=UTC).date(),
            briefing_type="weekly_strategy_report",
            namespace="market-briefing-weekly-strategy-report-abc12",
            content_hash="c" * 64,
            asset_id="html",
            asset_checksum="1" * 64,
            action="inline",
        )

        store.append(event)

        self.assertEqual(
            bucket.keys,
            [
                "dashboard_audit/2026-08-03/publication-request-1/"
                "publication-access.json"
            ],
        )
        payload, content_type, generation = blob.uploads[0]
        self.assertEqual(content_type, "application/json")
        self.assertEqual(generation, 0)
        self.assertEqual(json.loads(payload)["asset_checksum"], "1" * 64)
        self.assertNotIn("operator@example.com", bucket.keys[0])
        self.assertNotIn("iap-subject-123", bucket.keys[0])
        self.assertNotIn("token", payload.lower())


if __name__ == "__main__":
    unittest.main()
