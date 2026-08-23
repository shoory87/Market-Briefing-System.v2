from __future__ import annotations

import unittest

from market_briefing.phase17_admin_alert_scripts import (
    AdminAlertScriptContext,
)
from market_briefing.phase17_admin_alert_verify_script import (
    build_admin_alert_verify,
)


class Phase17AdminAlertVerifyScriptTests(unittest.TestCase):
    def test_json_array_results_are_flattened_after_probe_parsing(self) -> None:
        context = AdminAlertScriptContext(
            project_id="marketsignalnote-v2",
            region="asia-northeast3",
            image_uri="example.invalid/market-briefing:test",
            bucket_name="marketsignalnote-v2-briefing-artifacts",
            service_name="market-briefing-admin-alert-relay",
            topic_name="market-briefing-admin-alerts",
            subscription_name="market-briefing-admin-alerts-push",
        )

        script = build_admin_alert_verify(context)

        self.assertIn("$Channels = @($ParsedChannels)", script)
        self.assertIn("$Policies = @($ParsedPolicies)", script)
        self.assertNotIn("$Channels = @(Convert-ProbeJson", script)
        self.assertNotIn("$Policies = @(Convert-ProbeJson", script)


if __name__ == "__main__":
    unittest.main()
