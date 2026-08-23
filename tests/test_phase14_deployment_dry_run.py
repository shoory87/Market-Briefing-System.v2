from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.automation import load_automation_schedule
from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.jsonio import load_json_file
from market_briefing.market_calendar import load_market_calendar
from market_briefing.phase14_deployment_dry_run import (
    generate_phase14_deployment_dry_run_report,
)


class Phase14DeploymentDryRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.schedule = load_automation_schedule(
            self.root / "configs" / "automation_schedule.example.json"
        )
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def test_generates_cloud_run_and_scheduler_dry_run_artifacts(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "phase14"
            runtime = RuntimeConfig.load(self.root, env_file=self.root / ".env.example")

            report = generate_phase14_deployment_dry_run_report(
                schedule=self.schedule,
                date_kst="2026-06-04",
                output_dir=output_dir,
                runtime=runtime,
                market_calendar=self.calendar,
                schedule_path="configs/automation_schedule.example.json",
            )
            saved = load_json_file(
                output_dir
                / "2026-06-04"
                / "phase14_deployment_dry_run_report.json"
            )
            cloud_run = load_json_file(
                output_dir / "2026-06-04" / "cloud_run_jobs.dry_run.json"
            )
            scheduler = load_json_file(
                output_dir / "2026-06-04" / "cloud_scheduler_jobs.dry_run.json"
            )
            markdown = (
                output_dir / "2026-06-04" / "phase14_deployment_dry_run_report.md"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["job_count"], 9)
        self.assertEqual(report["summary"]["due_job_count"], 6)
        self.assertEqual(report["summary"]["cloud_run_job_count"], 9)
        self.assertEqual(report["summary"]["scheduler_job_count"], 9)
        self.assertFalse(report["network_execution"])
        self.assertFalse(report["gcp_execution"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertEqual(saved["schema_version"], "phase14_deployment_dry_run_report.v1")
        self.assertEqual(len(cloud_run["jobs"]), 9)
        self.assertEqual(len(scheduler["jobs"]), 9)
        self.assertIn("send-telegram", report["automation_plan"]["jobs"][0]["commands"][-1])
        self.assertIn("--mode dry_run", report["automation_plan"]["jobs"][0]["commands"][-1])
        self.assertIn("| Briefing | Cron | Timezone |", markdown)

    def test_scheduler_uses_business_day_cron_and_calendar_gate(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = generate_phase14_deployment_dry_run_report(
                schedule=self.schedule,
                date_kst="2026-06-04",
                output_dir=Path(temp_dir),
                runtime=RuntimeConfig.load(self.root, env_file=self.root / ".env.example"),
                market_calendar=self.calendar,
            )

        scheduler_by_type = {
            item["briefing_type"]: item for item in report["cloud_scheduler_jobs"]
        }
        self.assertEqual(scheduler_by_type["morning_briefing"]["schedule"], "0 8 * * 1-5")
        self.assertEqual(scheduler_by_type["closing_briefing"]["schedule"], "20 16 * * 1-5")
        self.assertEqual(scheduler_by_type["weekly_strategy_report"]["schedule"], "0 20 * * *")
        self.assertTrue(
            all(item["calendar_gate_required"] for item in report["cloud_scheduler_jobs"])
        )
        self.assertEqual(
            scheduler_by_type["morning_briefing"]["time_zone"],
            "Asia/Seoul",
        )

    def test_live_telegram_plan_does_not_expose_secret_values(self) -> None:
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
                    "GCP_PROJECT_ID": "test-project",
                    "CLOUD_RUN_IMAGE": "asia-northeast3-docker.pkg.dev/test/repo/app:latest",
                    "CLOUD_RUN_SERVICE_ACCOUNT": "run@test.iam.gserviceaccount.com",
                    "CLOUD_SCHEDULER_SERVICE_ACCOUNT": "scheduler@test.iam.gserviceaccount.com",
                    "TELEGRAM_BOT_TOKEN": "secret-token",
                    "TELEGRAM_CHAT_ID": "secret-chat",
                },
            )

            report = generate_phase14_deployment_dry_run_report(
                schedule=self.schedule,
                date_kst="2026-06-04",
                output_dir=Path(temp_dir) / "phase14",
                runtime=runtime,
                market_calendar=self.calendar,
                telegram_mode="live",
            )
            text = json.dumps(report, ensure_ascii=False)

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertTrue(report["summary"]["live_delivery_ready"])
        self.assertIn("TELEGRAM_BOT_TOKEN", text)
        self.assertNotIn("secret-token", text)
        self.assertNotIn("secret-chat", text)

    def test_phase14_cli_reports_artifact_paths(self) -> None:
        fake_report = {
            "report_dir": "outputs/phase14_deployment_dry_run/2026-06-13",
            "summary": {
                "overall_status": "NEEDS_REVIEW",
                "job_count": 9,
                "due_job_count": 0,
                "cloud_run_job_count": 9,
                "scheduler_job_count": 9,
                "deployment_ready": False,
                "missing_deployment_keys": ["GCP_PROJECT_ID"],
            },
        }

        with patch(
            "market_briefing.cli_handlers_phase13_14.generate_phase14_deployment_dry_run_report",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["phase14-deployment-dry-run", "--date-kst", "2026-06-13"])

        self.assertEqual(code, 0)
        self.assertIn("phase14_deployment_dry_run_report.json", stdout.getvalue())
        self.assertIn("overall_status: NEEDS_REVIEW", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
