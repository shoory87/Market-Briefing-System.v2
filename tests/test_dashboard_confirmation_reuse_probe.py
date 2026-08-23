from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.dashboard_confirmation_reuse_probe import (
    create_confirmation_reuse_contract_report,
)
from market_briefing.jsonio import load_json_file


class DashboardConfirmationReuseProbeTests(unittest.TestCase):
    def test_probe_reports_one_execution_and_replay_409(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "confirmation-reuse.json"

            report = create_confirmation_reuse_contract_report(output_path)

            self.assertEqual(
                report["schema_version"],
                "dashboard_confirmation_reuse_contract.v1",
            )
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["first_confirmation_status"], 303)
            self.assertEqual(report["reused_confirmation_status"], 409)
            self.assertEqual(report["executor_call_count"], 1)
            self.assertEqual(report["cloud_api_call_count"], 0)
            self.assertEqual(report["telegram_api_call_count"], 0)
            self.assertFalse(report["secret_output"])
            self.assertFalse(report["raw_payload_persisted"])
            self.assertEqual(load_json_file(output_path), report)


if __name__ == "__main__":
    unittest.main()
