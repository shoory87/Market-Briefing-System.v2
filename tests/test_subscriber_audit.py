from __future__ import annotations

from datetime import date, datetime, timezone
import json
import traceback
import unittest
from uuid import uuid4

from pydantic import ValidationError

from market_briefing.dashboard_publications import DashboardPublicationIdentity
from market_briefing.subscriber_audit import (
    SubscriberAuditEvent,
    authorize_protected_delivery,
    sha256_secret_reference,
)
from market_briefing.subscriber_audit_storage import (
    GcsSubscriberAuditStore,
    InMemorySubscriberAuditStore,
    SubscriberActivityReadModel,
    subscriber_audit_object_key,
)


UTC = timezone.utc
RAW_INVITE = "invite-super-secret"
RAW_SESSION = "session-super-secret"


class SubscriberAuditTests(unittest.TestCase):
    def test_event_is_frozen_validated_and_serializes_only_safe_references(self) -> None:
        event = _event()

        with self.assertRaises(ValidationError):
            event.action = "other"  # type: ignore[misc]
        payload = event.model_dump_json()
        self.assertNotIn(RAW_INVITE, payload)
        self.assertNotIn(RAW_SESSION, payload)
        self.assertNotIn("email@example.com", payload)
        self.assertNotIn("203.0.113.3", payload)
        self.assertNotIn("Mozilla/5.0", payload)

    def test_sensitive_or_unbounded_event_input_has_a_safe_error(self) -> None:
        with self.assertRaises(ValueError) as captured:
            _event(actor_ref_hash=RAW_SESSION)

        self.assertNotIn(RAW_SESSION, str(captured.exception))

        with self.assertRaises(ValueError) as captured:
            SubscriberAuditEvent(
                **_event_payload(),
                cookie="cookie-secret",
            )
        self.assertNotIn("cookie-secret", str(captured.exception))

    def test_all_event_validation_entry_points_hide_raw_personal_and_secret_values(self) -> None:
        sensitive = (
            "invite-super-secret", "session-super-secret", "cookie-super-secret",
            "203.0.113.3", "Mozilla/5.0", "email@example.com", "token-super-secret",
        )
        invalid = {**_event_payload(), "headers": {"values": sensitive}}
        entry_points = (
            lambda: SubscriberAuditEvent(**invalid),
            lambda: SubscriberAuditEvent.model_validate(invalid),
            lambda: SubscriberAuditEvent.model_validate_json(json.dumps(invalid, default=str)),
            lambda: SubscriberAuditEvent.model_validate_strings(invalid),
        )

        for construct in entry_points:
            with self.subTest(construct=construct), self.assertRaises(ValueError) as captured:
                construct()
            error = captured.exception
            rendered = "".join(traceback.format_exception(error))
            self.assertEqual(str(error), "invalid_subscriber_audit_event")
            self.assertIsNone(error.__cause__)
            self.assertIsNone(error.__context__)
            for value in sensitive:
                self.assertNotIn(value, rendered)

    def test_pending_is_limited_to_explicit_emergency_withdrawal(self) -> None:
        pending = _event(
            action="withdrawal",
            result="pending",
            reason_code="AUDIT_PENDING",
        )
        self.assertEqual(pending.reason_code, "AUDIT_PENDING")
        with self.assertRaises(ValueError):
            _event(result="pending", reason_code="AUDIT_PENDING")

    def test_local_store_has_create_only_immutable_snapshot_and_separate_activity_view(self) -> None:
        activity = SubscriberActivityReadModel(now=lambda: datetime(2026, 8, 1, 12, tzinfo=UTC))
        store = InMemorySubscriberAuditStore(activity_view=activity)
        event = _event()

        store.append_create_only(event)
        with self.assertRaises(OSError) as captured:
            store.append_create_only(event)
        self.assertEqual(str(captured.exception), "audit_duplicate")
        self.assertEqual(store.events, (event,))
        self.assertIsNot(store.events[0], event)
        summaries = activity.list_recent(now=datetime(2026, 8, 1, 12, tzinfo=UTC))
        self.assertEqual(summaries[0].event_count, 1)
        self.assertEqual(summaries[0].subscriber_id, "subscriber-1")
        self.assertFalse(hasattr(summaries[0], "actor_ref_hash"))

    def test_activity_view_excludes_events_older_than_ninety_days(self) -> None:
        activity = SubscriberActivityReadModel(now=lambda: datetime(2026, 8, 1, tzinfo=UTC))
        activity.project(_event(occurred_at=datetime(2026, 5, 2, tzinfo=UTC)))
        activity.project(_event(occurred_at=datetime(2026, 5, 3, tzinfo=UTC)))

        summaries = activity.list_recent(now=datetime(2026, 8, 1, tzinfo=UTC))
        self.assertEqual(len(summaries), 1)
        self.assertEqual(summaries[0].last_seen.date(), date(2026, 5, 3))

    def test_activity_counts_only_events_inside_window_with_mixed_age_and_time_advance(self) -> None:
        activity = SubscriberActivityReadModel(now=lambda: datetime(2026, 8, 1, tzinfo=UTC))
        activity.project(_event(occurred_at=datetime(2026, 5, 2, tzinfo=UTC)))  # 91 days old
        activity.project(_event(occurred_at=datetime(2026, 5, 3, tzinfo=UTC)))  # boundary
        activity.project(_event(occurred_at=datetime(2026, 8, 1, tzinfo=UTC)))

        summaries = activity.list_recent(now=datetime(2026, 8, 1, tzinfo=UTC))
        self.assertEqual(summaries[0].event_count, 2)
        self.assertEqual(activity.list_recent(now=datetime(2026, 8, 2, tzinfo=UTC))[0].event_count, 1)

    def test_local_and_gcs_shaped_activity_readers_are_scoped_and_bounded(self) -> None:
        for store in (
            InMemorySubscriberAuditStore(
                activity_view=SubscriberActivityReadModel(
                    now=lambda: datetime(2026, 8, 1, 12, tzinfo=UTC)
                )
            ),
            GcsSubscriberAuditStore(
                _FakeClient(),
                "subscriber-audit-test",
                activity_view=SubscriberActivityReadModel(
                    now=lambda: datetime(2026, 8, 1, 12, tzinfo=UTC)
                ),
            ),
        ):
            store.append_create_only(_event())
            store.append_create_only(
                _event(
                    event_id="e8f4bfb6-04bb-466f-9cb4-5381ac4d0c92",
                    subscriber_id="subscriber-2",
                )
            )
            scoped = store.activity_for_subscriber(
                subscriber_id="subscriber-1",
                now=datetime(2026, 8, 1, 12, tzinfo=UTC),
                limit=1,
            )
            self.assertEqual(len(scoped), 1)
            self.assertEqual(scoped[0].subscriber_id, "subscriber-1")
            with self.assertRaises(ValueError):
                store.activity_for_subscriber(
                    subscriber_id="subscriber-1",
                    now=datetime(2026, 8, 1, 12, tzinfo=UTC),
                    limit=101,
                )

    def test_gcs_sink_uses_create_only_upload_without_default_credentials_or_network(self) -> None:
        client = _FakeClient()
        store = GcsSubscriberAuditStore(client, "subscriber-audit-test", prefix="subscriber_audit")
        event = _event()

        store.append_create_only(event)

        self.assertEqual(client.bucket_name, "subscriber-audit-test")
        self.assertEqual(client.upload_blob.key, "subscriber_audit/2026/08/01/" + event.event_id + ".json")
        self.assertEqual(client.upload_blob.content_type, "application/json")
        self.assertEqual(client.upload_blob.if_generation_match, 0)
        self.assertEqual(json.loads(client.upload_blob.payload)["event_id"], event.event_id)
        self.assertFalse(client.default_credentials_called)

    def test_gcs_duplicate_is_safe_and_does_not_overwrite(self) -> None:
        client = _FakeClient(fail_with=_PreconditionFailure())
        store = GcsSubscriberAuditStore(client, "subscriber-audit-test")
        with self.assertRaises(OSError) as captured:
            store.append_create_only(_event())
        self.assertEqual(str(captured.exception), "audit_duplicate")

    def test_protected_delivery_returns_bytes_only_after_audit_success(self) -> None:
        success = authorize_protected_delivery(InMemorySubscriberAuditStore(), _event(), b"protected")
        failed = authorize_protected_delivery(_FailingSink(), _event(), b"protected")

        self.assertEqual(success.status, "authorized")
        self.assertEqual(success.payload, b"protected")
        self.assertEqual(failed.status, "audit_failed")
        self.assertEqual(failed.delivery_status, "delivery_not_attempted")
        self.assertIsNone(failed.payload)

    def test_pending_event_never_authorizes_protected_delivery(self) -> None:
        result = authorize_protected_delivery(
            InMemorySubscriberAuditStore(),
            _event(action="withdrawal", result="pending", reason_code="AUDIT_PENDING"),
            b"protected",
        )
        self.assertEqual(result.status, "delivery_not_attempted")
        self.assertIsNone(result.payload)

    def test_protected_delivery_result_rejects_invalid_status_payload_combinations(self) -> None:
        from market_briefing.subscriber_audit import ProtectedDeliveryResult

        for invalid in (
            {"status": "authorized", "delivery_status": "delivery_allowed", "payload": None},
            {"status": "audit_failed", "delivery_status": "delivery_allowed", "payload": None},
            {"status": "delivery_not_attempted", "delivery_status": "delivery_not_attempted", "payload": b"protected"},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                ProtectedDeliveryResult(**invalid)


class _FailingSink:
    def append_create_only(self, event: SubscriberAuditEvent) -> None:
        raise OSError("backend unavailable")


class _PreconditionFailure(Exception):
    code = 412


class _FakeBlob:
    def __init__(self, key: str, fail_with: Exception | None) -> None:
        self.key = key
        self.fail_with = fail_with
        self.payload = ""
        self.content_type = ""
        self.if_generation_match: int | None = None

    def upload_from_string(self, data: str, *, content_type: str, if_generation_match: int) -> None:
        if self.fail_with:
            raise self.fail_with
        self.payload = data
        self.content_type = content_type
        self.if_generation_match = if_generation_match


class _FakeClient:
    def __init__(self, fail_with: Exception | None = None) -> None:
        self.bucket_name = ""
        self.upload_blob = _FakeBlob("", fail_with)
        self.default_credentials_called = False

    def bucket(self, bucket_name: str) -> "_FakeClient":
        self.bucket_name = bucket_name
        return self

    def blob(self, key: str) -> _FakeBlob:
        self.upload_blob.key = key
        return self.upload_blob


def _event(**changes: object) -> SubscriberAuditEvent:
    payload = _event_payload()
    payload.update(changes)
    return SubscriberAuditEvent(**payload)


def _event_payload() -> dict[str, object]:
    return {
        "event_id": str(uuid4()),
        "occurred_at": datetime(2026, 8, 1, 12, tzinfo=UTC),
        "request_id": "request-1",
        "actor_type": "subscriber",
        "actor_ref_hash": sha256_secret_reference("actor", RAW_INVITE),
        "action": "access_authorized",
        "result": "success",
        "reason_code": None,
        "subscriber_id": "subscriber-1",
        "session_ref_hash": sha256_secret_reference("session", RAW_SESSION),
        "publication_identity": DashboardPublicationIdentity(
            date_kst=date(2026, 8, 1),
            briefing_type="weekly_strategy_report",
            namespace="subscriber-run",
            content_hash="a" * 64,
        ),
        "asset_id": "html",
        "asset_checksum": "b" * 64,
    }
