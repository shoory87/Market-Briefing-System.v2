from __future__ import annotations

import base64
import json
import unittest

from market_briefing.admin_alert_contract import (
    AdminAlertPayloadError,
    AlertState,
    parse_pubsub_monitoring_alert,
    render_admin_alert_message,
)


def _push_body(
    *,
    incident_id: str = "incident-123",
    state: str = "open",
    summary: str = "closing_briefing scheduled run failed",
    url: str = "https://console.cloud.google.com/monitoring/alerting/incidents/123",
) -> bytes:
    notification = {
        "version": "1.2",
        "incident": {
            "incident_id": incident_id,
            "state": state,
            "summary": summary,
            "policy_name": "Market Briefing - Scheduled Failure",
            "started_at": 1784920000,
            "ended_at": 0,
            "url": url,
            "resource": {
                "type": "cloud_run_job",
                "labels": {
                    "job_name": "market-briefing-closing-briefing",
                    "location": "asia-northeast3",
                    "project_id": "marketsignalnote-v2",
                    "untrusted": "must-not-survive",
                },
            },
        },
    }
    encoded = base64.b64encode(
        json.dumps(notification).encode("utf-8")
    ).decode("ascii")
    return json.dumps(
        {
            "message": {
                "data": encoded,
                "messageId": "pubsub-message-1",
            },
            "subscription": "projects/example/subscriptions/phase17",
        }
    ).encode("utf-8")


class AdminAlertContractTests(unittest.TestCase):
    def test_parse_keeps_only_safe_monitoring_incident_fields(self) -> None:
        incident = parse_pubsub_monitoring_alert(_push_body())

        self.assertEqual(incident.incident_id, "incident-123")
        self.assertEqual(incident.state, AlertState.OPEN)
        self.assertEqual(
            incident.job_name,
            "market-briefing-closing-briefing",
        )
        self.assertEqual(incident.location, "asia-northeast3")
        self.assertNotIn("untrusted", repr(incident))
        self.assertNotIn("subscription", repr(incident))

    def test_parse_rejects_invalid_base64_without_exposing_payload(self) -> None:
        body = json.dumps(
            {"message": {"data": "not-base64***", "messageId": "1"}}
        ).encode("utf-8")

        with self.assertRaises(AdminAlertPayloadError) as raised:
            parse_pubsub_monitoring_alert(body)

        self.assertEqual(str(raised.exception), "invalid_pubsub_payload")
        self.assertNotIn("not-base64", str(raised.exception))

    def test_parse_drops_non_https_incident_url(self) -> None:
        incident = parse_pubsub_monitoring_alert(
            _push_body(url="http://unsafe.example/incident")
        )

        self.assertIsNone(incident.url)

    def test_parse_strips_query_and_fragment_from_https_incident_url(self) -> None:
        incident = parse_pubsub_monitoring_alert(
            _push_body(
                url=(
                    "https://console.cloud.google.com/monitoring/incidents/123"
                    "?token=must-not-survive#secret"
                )
            )
        )

        self.assertEqual(
            incident.url,
            "https://console.cloud.google.com/monitoring/incidents/123",
        )

    def test_parse_rejects_https_url_with_userinfo(self) -> None:
        incident = parse_pubsub_monitoring_alert(
            _push_body(
                url=(
                    "https://admin:password-secret@console.cloud.google.com/"
                    "monitoring/incidents/123"
                )
            )
        )

        self.assertIsNone(incident.url)

    def test_parse_rejects_empty_incident_id(self) -> None:
        with self.assertRaises(AdminAlertPayloadError):
            parse_pubsub_monitoring_alert(_push_body(incident_id=""))

    def test_renderer_redacts_secret_like_values_and_control_characters(self) -> None:
        incident = parse_pubsub_monitoring_alert(
            _push_body(
                summary=(
                    "provider failed\nAuthorization: Bearer top-secret-token "
                    "API_KEY=very-secret-value"
                )
            )
        )

        text = render_admin_alert_message(incident)

        self.assertIn("운영 경보 발생", text)
        self.assertIn("상태: 발생", text)
        self.assertIn("[redacted]", text)
        self.assertNotIn("top-secret-token", text)
        self.assertNotIn("very-secret-value", text)
        self.assertNotIn("\nAuthorization", text)

    def test_renderer_redacts_extended_credential_names(self) -> None:
        incident = parse_pubsub_monitoring_alert(
            _push_body(
                summary=(
                    "access_token=access-secret "
                    "client_secret=client-secret "
                    "password=password-secret "
                    "TELEGRAM_ADMIN_CHAT_ID=chat-secret "
                    "refresh-token=refresh-secret"
                )
            )
        )

        text = render_admin_alert_message(incident)

        for secret in (
            "access-secret",
            "client-secret",
            "password-secret",
            "chat-secret",
            "refresh-secret",
        ):
            self.assertNotIn(secret, text)
        self.assertGreaterEqual(text.count("[redacted]"), 5)

    def test_closed_incident_uses_recovery_label(self) -> None:
        incident = parse_pubsub_monitoring_alert(_push_body(state="closed"))

        text = render_admin_alert_message(incident)

        self.assertIn("운영 경보 해제", text)
        self.assertIn("상태: 복구", text)


if __name__ == "__main__":
    unittest.main()
