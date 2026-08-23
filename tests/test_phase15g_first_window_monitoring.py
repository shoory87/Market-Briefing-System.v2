from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.automation import load_automation_schedule
from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.jsonio import load_json_file
from market_briefing.market_calendar import load_market_calendar
from market_briefing.phase15g_first_window_monitoring import (
    generate_phase15g_first_window_monitoring_plan,
)


class Phase15GFirstWindowMonitoringTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.schedule = load_automation_schedule(
            self.root / "configs" / "automation_schedule.example.json"
        )
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def test_generates_read_only_first_window_monitoring_plan(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "phase15g"
            runtime = RuntimeConfig(
                app_env="test",
                timezone="Asia/Seoul",
                output_dir=Path(temp_dir) / "outputs",
                log_level="INFO",
                llm_max_retries=0,
                llm_timeout_seconds=5,
                llm_daily_budget_limit=0,
                env={
                    "GCP_PROJECT_ID": "marketsignalnote-v2",
                    "DURABLE_OUTPUT_GCS_BUCKET": "marketsignalnote-v2-briefing-artifacts",
                },
            )

            report = generate_phase15g_first_window_monitoring_plan(
                schedule=self.schedule,
                date_kst="2026-06-14",
                output_dir=output_dir,
                runtime=runtime,
                market_calendar=self.calendar,
                schedule_path="configs/automation_schedule.example.json",
            )
            saved = load_json_file(
                output_dir / "2026-06-14" / "phase15g_first_window_monitoring_plan.json"
            )
            monitoring_script = (
                output_dir / "2026-06-14" / "gcloud_11_first_window_targeted_monitoring.dry_run.ps1"
            ).read_text(encoding="utf-8")
            fetch_script = (
                output_dir / "2026-06-14" / "gcloud_12_first_window_gcs_manifest_fetch.dry_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertFalse(report["gcp_execution"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertTrue(report["summary"]["broad_live_telegram_closed"])
        self.assertEqual(report["summary"]["due_job_count"], 2)
        self.assertEqual(
            report["summary"]["due_briefing_types"],
            ["weekend_news_briefing", "weekly_strategy_report"],
        )
        self.assertEqual(saved["schema_version"], "phase15g_first_window_monitoring_plan.v1")
        self.assertIn("gcloud scheduler jobs describe", monitoring_script)
        self.assertIn("gcloud run jobs executions list", monitoring_script)
        self.assertIn("gcloud storage ls", monitoring_script)
        self.assertIn("scheduled_outputs/2026-06-14/weekend_news_briefing", monitoring_script)
        self.assertIn("scheduled_job_run_manifest", fetch_script)
        self.assertNotIn("TELEGRAM_BOT_TOKEN", monitoring_script)
        self.assertNotIn("send-telegram", monitoring_script)
        self.assertNotIn("gcloud run jobs deploy", monitoring_script)

    def test_no_due_jobs_is_needs_review_not_fail(self) -> None:
        with TemporaryDirectory() as temp_dir:
            runtime = RuntimeConfig(
                app_env="test",
                timezone="Asia/Seoul",
                output_dir=Path(temp_dir) / "outputs",
                log_level="INFO",
                llm_max_retries=0,
                llm_timeout_seconds=5,
                llm_daily_budget_limit=0,
                env={
                    "GCP_PROJECT_ID": "marketsignalnote-v2",
                    "DURABLE_OUTPUT_GCS_BUCKET": "marketsignalnote-v2-briefing-artifacts",
                },
            )

            report = generate_phase15g_first_window_monitoring_plan(
                schedule=self.schedule,
                date_kst="2026-06-13",
                output_dir=Path(temp_dir) / "phase15g",
                runtime=runtime,
                market_calendar=self.calendar,
                schedule_path="configs/automation_schedule.example.json",
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["due_job_count"], 0)

    def test_durable_output_bucket_override_is_non_secret_runtime_metadata(self) -> None:
        with TemporaryDirectory() as temp_dir:
            runtime = RuntimeConfig(
                app_env="test",
                timezone="Asia/Seoul",
                output_dir=Path(temp_dir) / "outputs",
                log_level="INFO",
                llm_max_retries=0,
                llm_timeout_seconds=5,
                llm_daily_budget_limit=0,
                env={"GCP_PROJECT_ID": "marketsignalnote-v2"},
            )

            report = generate_phase15g_first_window_monitoring_plan(
                schedule=self.schedule,
                date_kst="2026-06-14",
                output_dir=Path(temp_dir) / "phase15g",
                runtime=runtime,
                market_calendar=self.calendar,
                schedule_path="configs/automation_schedule.example.json",
                durable_output_bucket="marketsignalnote-v2-briefing-artifacts",
            )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(
            report["resolved_config"]["durable_output_bucket"],
            "marketsignalnote-v2-briefing-artifacts",
        )
        self.assertEqual(report["summary"]["missing_required"], [])

    def test_phase15g_cli_reports_artifact_paths(self) -> None:
        fake_report = {
            "artifacts": {
                "report_json": "outputs/phase15g_first_window_monitoring/2026-06-14/phase15g_first_window_monitoring_plan.json",
            },
            "summary": {
                "overall_status": "PASS",
                "due_job_count": 2,
                "due_briefing_types": ["weekend_news_briefing", "weekly_strategy_report"],
                "broad_live_telegram_closed": True,
            },
            "gcp_execution": False,
            "telegram_api_execution": False,
        }

        with patch(
            "market_briefing.cli_handlers_phase15e_l.generate_phase15g_first_window_monitoring_plan",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    ["phase15g-first-window-monitoring-plan", "--date-kst", "2026-06-14"]
                )

        self.assertEqual(code, 0)
        self.assertIn("phase15g_first_window_monitoring_plan.json", stdout.getvalue())
        self.assertIn("overall_status: PASS", stdout.getvalue())
        self.assertIn("due_job_count: 2", stdout.getvalue())
        self.assertIn("broad_live_telegram_closed: True", stdout.getvalue())
