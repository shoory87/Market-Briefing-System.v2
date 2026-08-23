from __future__ import annotations

from datetime import datetime, timezone
import unittest

from pydantic import ValidationError

from market_briefing.subscriber_models import (
    SubscriberInvite,
    SubscriberRecord,
    SubscriberRelease,
    SubscriberSession,
    SubscriberWebApproval,
)


UTC_NOW = datetime(2026, 8, 1, 9, 0, tzinfo=timezone.utc)


class SubscriberModelTests(unittest.TestCase):
    def test_pending_subscriber_without_consent_is_valid_and_frozen(self) -> None:
        record = SubscriberRecord(
            subscriber_id="subscriber-001",
            display_label="Research reader",
            status="PENDING",
            access_expires_at=UTC_NOW,
            consent_version=None,
        )

        self.assertEqual(record.status, "PENDING")
        self.assertIsNone(record.consent_version)
        with self.assertRaises(ValidationError):
            record.status = "ACTIVE"

    def test_subscriber_rejects_invalid_status_extra_and_naive_datetime(self) -> None:
        payload = _subscriber_payload()
        payload["status"] = "DELETED"
        with self.assertRaises(ValidationError):
            SubscriberRecord.model_validate(payload)

        payload = _subscriber_payload()
        payload["unexpected"] = "not part of the contract"
        with self.assertRaises(ValidationError):
            SubscriberRecord.model_validate(payload)

        payload = _subscriber_payload()
        payload["access_expires_at"] = "2026-08-01T09:00:00"
        with self.assertRaisesRegex(ValidationError, "timezone_aware_required"):
            SubscriberRecord.model_validate(payload)

    def test_subscriber_rejects_unsafe_identifier(self) -> None:
        payload = _subscriber_payload()
        payload["subscriber_id"] = "../subscriber"

        with self.assertRaisesRegex(ValidationError, "invalid_subscriber_id"):
            SubscriberRecord.model_validate(payload)

    def test_approval_accepts_sha256_checksums_and_rejects_invalid_checksum(self) -> None:
        approval = SubscriberWebApproval.model_validate(_approval_payload())
        self.assertEqual(approval.content_hash, "a" * 64)

        payload = _approval_payload()
        payload["html_checksum"] = "A" * 64
        with self.assertRaisesRegex(ValidationError, "invalid_html_checksum"):
            SubscriberWebApproval.model_validate(payload)

        payload = _approval_payload()
        payload["approved_at"] = "2026-08-01T09:00:00"
        with self.assertRaisesRegex(ValidationError, "timezone_aware_required"):
            SubscriberWebApproval.model_validate(payload)

    def test_invite_and_session_require_safe_durable_key_ids(self) -> None:
        invite = SubscriberInvite(
            invite_id="invite-001",
            subscriber_id="subscriber-001",
            key_id="token-key-2026-08",
            purpose="initial_login",
            expires_at=UTC_NOW,
        )
        session = SubscriberSession(
            session_id="session-001",
            subscriber_id="subscriber-001",
            key_id="token-key-2026-08",
            created_at=UTC_NOW,
            expires_at=UTC_NOW,
            session_epoch=0,
        )

        self.assertEqual(invite.key_id, "token-key-2026-08")
        self.assertEqual(session.key_id, "token-key-2026-08")
        with self.assertRaisesRegex(ValidationError, "invalid_key_id"):
            SubscriberInvite(
                invite_id="invite-001",
                subscriber_id="subscriber-001",
                key_id="../unsafe",
                purpose="initial_login",
                expires_at=UTC_NOW,
            )

    def test_release_accepts_all_states_and_optional_timestamps(self) -> None:
        states = (
            "PENDING",
            "PUBLISHED",
            "WITHDRAWING",
            "WITHDRAWN",
            "SUPERSEDED",
            "FAILED",
        )
        for state in states:
            with self.subTest(state=state):
                release = SubscriberRelease.model_validate(
                    _release_payload(state=state)
                )
                self.assertEqual(release.state, state)
                self.assertIsNone(release.published_at)
                self.assertIsNone(release.withdrawn_at)

    def test_release_rejects_unsafe_ids_hash_and_extra_fields(self) -> None:
        payload = _release_payload()
        payload["state"] = "ARCHIVED"
        with self.assertRaises(ValidationError):
            SubscriberRelease.model_validate(payload)

        payload = _release_payload()
        payload["issue_id"] = "../unsafe"
        with self.assertRaisesRegex(ValidationError, "invalid_issue_id"):
            SubscriberRelease.model_validate(payload)

        payload = _release_payload()
        payload["content_hash"] = "A" * 64
        with self.assertRaisesRegex(ValidationError, "invalid_content_hash"):
            SubscriberRelease.model_validate(payload)

        payload = _release_payload()
        payload["unexpected"] = "not part of the contract"
        with self.assertRaises(ValidationError):
            SubscriberRelease.model_validate(payload)


def _subscriber_payload() -> dict[str, object]:
    return {
        "subscriber_id": "subscriber-001",
        "display_label": "Research reader",
        "status": "ACTIVE",
        "access_expires_at": "2026-09-01T00:00:00+00:00",
        "consent_version": "subscriber-web.v1",
    }


def _approval_payload() -> dict[str, object]:
    return {
        "approval_id": "approval-001",
        "content_hash": "a" * 64,
        "manifest_checksum": "b" * 64,
        "package_checksum": "c" * 64,
        "html_checksum": "d" * 64,
        "pdf_checksum": "e" * 64,
        "approved_by": "operator-001",
        "approved_at": "2026-08-01T09:00:00+00:00",
    }


def _release_payload(*, state: str = "PENDING") -> dict[str, object]:
    return {
        "issue_id": "issue-001",
        "public_version_id": "version-001",
        "content_hash": "a" * 64,
        "approval_id": "approval-001",
        "state": state,
        "published_at": None,
        "withdrawn_at": None,
        "replacement_version_id": None,
    }


if __name__ == "__main__":
    unittest.main()
