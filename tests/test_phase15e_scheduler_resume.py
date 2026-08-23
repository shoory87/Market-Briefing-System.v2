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
from market_briefing.phase15e_scheduler_resume import (
    generate_phase15e_scheduler_resume_plan,
)


class Phase15ESchedulerResumeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.schedule = load_automation_schedule(
            self.root / "configs" / "automation_schedule.example.json"
        )
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def test_generates_scheduler_resume_plan_without_execution(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "phase15e"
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
                    "TELEGRAM_IDEMPOTENCY_GCS_BUCKET": "marketsignalnote-v2-briefing-artifacts",
                },
            )

            report = generate_phase15e_scheduler_resume_plan(
                schedule=self.schedule,
                date_kst="2026-06-13",
                output_dir=output_dir,
                runtime=runtime,
                market_calendar=self.calendar,
                schedule_path="configs/automation_schedule.example.json",
            )
            saved = load_json_file(output_dir / "2026-06-13" / "phase15e_scheduler_resume_plan.json")
            status_script = (
                output_dir / "2026-06-13" / "gcloud_07_scheduler_status.dry_run.ps1"
            ).read_text(encoding="utf-8")
            resume_script = (
                output_dir / "2026-06-13" / "gcloud_08_resume_schedulers.dry_run.ps1"
            ).read_text(encoding="utf-8")
            pause_script = (
                output_dir / "2026-06-13" / "gcloud_09_pause_schedulers.dry_run.ps1"
            ).read_text(encoding="utf-8")
            monitoring_script = (
                output_dir / "2026-06-13" / "gcloud_10_first_window_monitoring.dry_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertFalse(report["gcp_execution"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertTrue(report["summary"]["broad_live_telegram_closed"])
        self.assertEqual(report["summary"]["scheduler_job_count"], 9)
        self.assertEqual(saved["schema_version"], "phase15e_scheduler_resume_plan.v1")
        self.assertIn("TELEGRAM_MODE must stay dry_run", status_script)
        self.assertIn("DURABLE_OUTPUT_STORE must be gcs", status_script)
        self.assertIn("gcloud scheduler jobs resume", resume_script)
        self.assertIn("gcloud scheduler jobs pause", pause_script)
        self.assertIn("gcloud logging read", monitoring_script)
        self.assertNotIn("TELEGRAM_BOT_TOKEN", resume_script)
        self.assertNotIn("gcloud run jobs deploy", resume_script)

    def test_dry_run_single_requires_briefing_type(self) -> None:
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

            with self.assertRaisesRegex(Exception, "dry_run_single requires"):
                generate_phase15e_scheduler_resume_plan(
                    schedule=self.schedule,
                    date_kst="2026-06-13",
                    output_dir=Path(temp_dir) / "phase15e",
                    runtime=runtime,
                    market_calendar=self.calendar,
                    resume_policy="dry_run_single",
                )

    def test_phase15e_cli_reports_artifact_paths(self) -> None:
        fake_report = {
            "artifacts": {
                "report_json": "outputs/phase15e_scheduler_resume_plan/2026-06-13/phase15e_scheduler_resume_plan.json",
            },
            "summary": {
                "overall_status": "PASS",
                "resume_policy": "dry_run_all",
                "scheduler_job_count": 9,
                "broad_live_telegram_closed": True,
            },
            "gcp_execution": False,
            "telegram_api_execution": False,
        }

        with patch(
            "market_briefing.cli_handlers_phase15e_l.generate_phase15e_scheduler_resume_plan",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["phase15e-scheduler-resume-plan", "--date-kst", "2026-06-13"])

        self.assertEqual(code, 0)
        self.assertIn("phase15e_scheduler_resume_plan.json", stdout.getvalue())
        self.assertIn("overall_status: PASS", stdout.getvalue())
        self.assertIn("broad_live_telegram_closed: True", stdout.getvalue())
