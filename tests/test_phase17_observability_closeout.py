from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
import unittest

from market_briefing.jsonio import write_json_file
from market_briefing.phase17_observability_closeout import (
    verify_phase17_observability_closeout,
)
from market_briefing.phase17_observability_specs import (
    alert_policy_specs,
    metric_specs,
    recommended_lifecycle,
)


class Phase17ObservabilityCloseoutTests(unittest.TestCase):
    def test_verifier_passes_only_complete_safe_runtime_snapshot(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = root / "snapshot.json"
            write_json_file(snapshot, _snapshot())

            report = verify_phase17_observability_closeout(
                snapshot_path=snapshot,
                project_id="marketsignalnote-v2",
                bucket_name="marketsignalnote-v2-briefing-artifacts",
                date_kst="2026-07-25",
                output_dir=root / "report",
            )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["metric_count"], 5)
        self.assertEqual(report["alert_policy_count"], 5)
        self.assertEqual(report["enabled_alert_policy_count"], 5)
        self.assertEqual(report["notification_channel_bound_count"], 5)
        self.assertTrue(report["lifecycle_matches_recommendation"])
        self.assertFalse(report["gcp_mutation_performed"])
        self.assertFalse(report["telegram_api_call_performed"])

    def test_verifier_needs_review_when_channel_or_lifecycle_is_missing(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            payload = _snapshot()
            payload["alert_policies"][0]["notification_channel_count"] = 0
            payload["lifecycle"] = {"rule": []}
            snapshot = root / "snapshot.json"
            write_json_file(snapshot, payload)

            report = verify_phase17_observability_closeout(
                snapshot_path=snapshot,
                project_id="marketsignalnote-v2",
                bucket_name="marketsignalnote-v2-briefing-artifacts",
                date_kst="2026-07-25",
                output_dir=root / "report",
            )

        self.assertEqual(report["status"], "NEEDS_REVIEW")
        self.assertIn("notification_channel_binding_incomplete", report["issues"])
        self.assertIn("lifecycle_policy_mismatch", report["issues"])

    def test_verifier_rejects_mismatched_project_without_mutation(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            payload = _snapshot()
            payload["project_id"] = "another-project"
            snapshot = root / "snapshot.json"
            write_json_file(snapshot, payload)

            report = verify_phase17_observability_closeout(
                snapshot_path=snapshot,
                project_id="marketsignalnote-v2",
                bucket_name="marketsignalnote-v2-briefing-artifacts",
                date_kst="2026-07-25",
                output_dir=root / "report",
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("project_mismatch", report["issues"])
        self.assertFalse(report["gcp_mutation_performed"])


def _snapshot() -> dict[str, Any]:
    return {
        "schema_version": "phase17_runtime_snapshot.v1",
        "project_id": "marketsignalnote-v2",
        "bucket_name": "marketsignalnote-v2-briefing-artifacts",
        "observed_at_utc": "2026-07-25T01:00:00Z",
        "log_metric_names": [metric["name"] for metric in metric_specs()],
        "alert_policies": [
            {
                "display_name": policy["displayName"],
                "enabled": True,
                "notification_channel_count": 1,
            }
            for policy in alert_policy_specs()
        ],
        "lifecycle": recommended_lifecycle(),
        "gcp_mutation_performed": False,
        "telegram_api_call_performed": False,
    }


if __name__ == "__main__":
    unittest.main()
