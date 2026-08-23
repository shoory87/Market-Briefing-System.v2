from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import json
import unittest

from market_briefing.admin_alert_events import (
    build_admin_alert_operational_event,
    emit_admin_alert_operational_event,
)
from market_briefing.admin_alert_relay import AdminAlertRelayResult


class AdminAlertOperationalEventTests(unittest.TestCase):
    def test_event_keeps_only_safe_delivery_metadata(self) -> None:
        result = AdminAlertRelayResult(
            status="failed",
            api_call_performed=True,
            error_category="token=must-not-survive",
            notification_key_digest="not-a-digest",
        )

        event = build_admin_alert_operational_event(result)

        self.assertEqual(event["event_type"], "admin_alert_delivery")
        self.assertEqual(event["severity"], "ERROR")
        self.assertEqual(event["error_category"], "relay_error")
        self.assertEqual(event["notification_key_digest"], "")
        self.assertNotIn("must-not-survive", repr(event))

    def test_emitter_writes_structured_json_for_smoke_correlation(self) -> None:
        digest = "a" * 64
        output = StringIO()
        result = AdminAlertRelayResult(
            status="sent",
            api_call_performed=True,
            notification_key_digest=digest,
        )

        with redirect_stdout(output):
            emit_admin_alert_operational_event(result)
        payload = json.loads(output.getvalue())

        self.assertEqual(payload["status"], "sent")
        self.assertTrue(payload["api_call_performed"])
        self.assertEqual(payload["notification_key_digest"], digest)


if __name__ == "__main__":
    unittest.main()
