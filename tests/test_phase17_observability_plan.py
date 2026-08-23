from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.jsonio import load_json_file
from market_briefing.phase17_observability_plan import (
    Phase17ObservabilityPlanError,
    generate_phase17_observability_plan,
)


class Phase17ObservabilityPlanTests(unittest.TestCase):
    def test_plan_generates_safe_metric_and_retention_artifacts(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = generate_phase17_observability_plan(
                project_id="marketsignalnote-v2",
                bucket_name="marketsignalnote-v2-briefing-artifacts",
                date_kst="2026-07-21",
                output_dir=Path(temp_dir),
            )
            report_dir = Path(str(report["report_dir"]))
            saved = load_json_file(report_dir / "phase17_observability_plan.json")
            lifecycle = load_json_file(report_dir / "gcs_lifecycle.recommended.json")
            precheck = (
                report_dir / "gcloud_17_observability_precheck.dry_run.ps1"
            ).read_text(encoding="utf-8")
            operator = (
                report_dir / "gcloud_17_create_log_metrics.operator_run.ps1"
            ).read_text(encoding="utf-8")
            alert_operator = (
                report_dir / "gcloud_17_create_alert_policies.operator_run.ps1"
            ).read_text(encoding="utf-8")
            lifecycle_operator = (
                report_dir / "gcloud_17_apply_lifecycle.operator_run.ps1"
            ).read_text(encoding="utf-8")
            snapshot_script = (
                report_dir / "gcloud_17_runtime_snapshot.dry_run.ps1"
            ).read_text(encoding="utf-8")
            closeout_script = (
                report_dir / "gcloud_17_closeout_read_only.dry_run.ps1"
            ).read_text(encoding="utf-8")
            alert_configs = sorted(
                (report_dir / "alert_policies.recommended").glob("*.json")
            )
            alert_payloads = [load_json_file(path) for path in alert_configs]
            alert_texts = [
                path.read_text(encoding="utf-8") for path in alert_configs
            ]
            closeout = load_json_file(
                report_dir / "phase17_closeout_report.json"
            )

        self.assertEqual(saved["status"], "READY_FOR_APPROVAL")
        self.assertFalse(saved["gcp_mutation_performed"])
        self.assertTrue(saved["operator_approval_required"])
        self.assertEqual(len(saved["log_metrics"]), 5)
        for metric in saved["log_metrics"]:
            self.assertIn('resource.type="cloud_run_job"', metric["filter"])
            self.assertIn(
                'jsonPayload.event_type="scheduled_briefing_run"',
                metric["filter"],
            )
        self.assertIn(
            'severity="ERROR"',
            saved["log_metrics"][0]["filter"],
        )
        self.assertNotIn(
            "jsonPayload.severity",
            saved["log_metrics"][0]["filter"],
        )
        self.assertIn("gcloud logging metrics list", precheck)
        self.assertIn("gcloud monitoring policies list", precheck)
        self.assertIn("gcloud storage buckets describe", precheck)
        self.assertIn("[switch]$ConfirmCostResources", operator)
        self.assertIn("gcloud logging metrics create", operator)
        self.assertNotIn("gcloud monitoring policies create", operator)
        self.assertNotIn("gcloud storage buckets update", operator)
        self.assertEqual(len(alert_configs), 5)
        self.assertIn("[string]$NotificationChannelResource", alert_operator)
        self.assertIn("[switch]$ConfirmAlertPolicies", alert_operator)
        self.assertIn("gcloud monitoring policies create", alert_operator)
        self.assertNotIn("example.com", alert_operator)
        self.assertNotIn("gmail.com", alert_operator)
        self.assertIn("[switch]$ConfirmLifecyclePolicy", lifecycle_operator)
        self.assertIn("gcloud storage buckets update", lifecycle_operator)
        self.assertIn("gcloud logging metrics list", snapshot_script)
        self.assertIn("gcloud monitoring policies list", snapshot_script)
        self.assertIn("gcloud storage buckets describe", snapshot_script)
        self.assertIn("[System.IO.File]::WriteAllText", snapshot_script)
        self.assertIn("[System.Text.UTF8Encoding]::new($false)", snapshot_script)
        self.assertNotIn("gcloud logging metrics create", snapshot_script)
        self.assertNotIn("gcloud monitoring policies create", snapshot_script)
        self.assertNotIn("gcloud storage buckets update", snapshot_script)
        self.assertIn("phase17-observability-closeout", closeout_script)
        self.assertIn("gcloud_17_runtime_snapshot.dry_run.ps1", closeout_script)
        self.assertNotIn("gcloud logging metrics create", closeout_script)
        self.assertNotIn("gcloud monitoring policies create", closeout_script)
        self.assertNotIn("gcloud storage buckets update", closeout_script)
        self.assertEqual(closeout["status"], "NOT_RUN")
        self.assertFalse(closeout["gcp_mutation_performed"])
        self.assertFalse(closeout["telegram_api_call_performed"])
        self.assertEqual(len(lifecycle["rule"]), 2)
        self.assertEqual(lifecycle["rule"][0]["condition"]["age"], 400)
        self.assertIn(
            "scheduled_outputs/",
            lifecycle["rule"][0]["condition"]["matchesPrefix"],
        )
        for config, config_text in zip(
            alert_payloads,
            alert_texts,
            strict=True,
        ):
            self.assertEqual(config["notificationChannels"], [])
            self.assertEqual(config["enabled"], True)
            self.assertEqual(len(config["conditions"]), 1)
            threshold_filter = config["conditions"][0]["conditionThreshold"][
                "filter"
            ]
            self.assertIn('resource.type="cloud_run_job"', threshold_filter)
            self.assertNotIn("@", config_text)

    def test_plan_rejects_command_injection_values(self) -> None:
        with TemporaryDirectory() as temp_dir:
            with self.assertRaises(Phase17ObservabilityPlanError):
                generate_phase17_observability_plan(
                    project_id="marketsignalnote-v2;Remove-Item",
                    bucket_name="marketsignalnote-v2-briefing-artifacts",
                    date_kst="2026-07-21",
                    output_dir=Path(temp_dir),
                )


if __name__ == "__main__":
    unittest.main()
