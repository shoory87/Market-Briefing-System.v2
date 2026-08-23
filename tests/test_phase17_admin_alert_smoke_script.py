from __future__ import annotations

import unittest

from market_briefing.phase17_admin_alert_scripts import (
    AdminAlertScriptContext,
)
from market_briefing.phase17_admin_alert_smoke_script import (
    build_private_admin_alert_smoke,
)


class Phase17AdminAlertSmokeScriptTests(unittest.TestCase):
    def test_native_gcloud_message_preserves_json_quotes(self) -> None:
        script = build_private_admin_alert_smoke(_context(), "2026-07-25")

        self.assertIn(
            "$EscapedMessage = $Message.Replace('\"', '\\\"')",
            script,
        )
        self.assertIn(
            "summary = 'Phase17A-private-admin-alert-path-verification'",
            script,
        )
        self.assertIn(
            "policy_name = 'MarketSignalNote-Private-Admin-Alert-Smoke'",
            script,
        )
        self.assertIn(
            "if ($Message.Contains(' ')) {",
            script,
        )
        self.assertEqual(script.count('"--message=$EscapedMessage"'), 2)
        self.assertNotIn('"--message=$Message"', script)

    def test_empty_log_array_is_not_wrapped_as_one_event(self) -> None:
        script = build_private_admin_alert_smoke(_context(), "2026-07-25")

        self.assertIn(
            '$ParsedEvents = ($LogJson -join "`n") | ConvertFrom-Json',
            script,
        )
        self.assertIn("$Events = @($ParsedEvents", script)
        self.assertNotIn(
            "$Events = @($LogJson | ConvertFrom-Json)",
            script,
        )


def _context() -> AdminAlertScriptContext:
    return AdminAlertScriptContext(
        project_id="marketsignalnote-v2",
        region="asia-northeast3",
        image_uri="example.invalid/market-briefing:test",
        bucket_name="marketsignalnote-v2-briefing-artifacts",
        service_name="market-briefing-admin-alert-relay",
        topic_name="market-briefing-admin-alerts",
        subscription_name="market-briefing-admin-alerts-push",
    )


if __name__ == "__main__":
    unittest.main()
