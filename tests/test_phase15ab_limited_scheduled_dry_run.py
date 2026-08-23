from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.automation import load_automation_schedule
from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.jsonio import load_json_file
from market_briefing.market_calendar import load_market_calendar
from market_briefing.phase15ab_limited_scheduled_dry_run import (
    generate_phase15ab_limited_scheduled_dry_run_plan,
)


class Phase15ABLimitedScheduledDryRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.schedule = load_automation_schedule(
            self.root / "configs" / "automation_schedule.example.json"
        )
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def test_generates_limited_batch_plan_without_execution(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "phase15ab"
            report = generate_phase15ab_limited_scheduled_dry_run_plan(
                schedule=self.schedule,
                date_kst="2026-06-18",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                schedule_path="configs/automation_schedule.example.json",
            )
            saved = load_json_file(
                output_dir
                / "2026-06-18"
                / "phase15ab_limited_scheduled_dry_run_batch.json"
            )
            isolate_script = (
                output_dir
                / "2026-06-18"
                / "gcloud_15ab_isolate_targets.operator_run.ps1"
            ).read_text(encoding="utf-8")
            restore_script = (
                output_dir
                / "2026-06-18"
                / "gcloud_15ab_restore.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertFalse(report["gcp_execution"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertTrue(report["summary"]["broad_live_telegram_closed"])
        self.assertEqual(report["summary"]["target_job_count"], 3)
        self.assertEqual(report["summary"]["estimated_max_provider_calls"], 24)
        self.assertEqual(saved["schema_version"], "phase15ab_limited_scheduled_dry_run_batch.v1")
        self.assertIn("TELEGRAM_MODE=dry_run", isolate_script)
        self.assertIn("LLM_RUN_CALL_BUDGET=8", isolate_script)
        self.assertIn("LLM_RUN_CALL_BUDGET=2", restore_script)
        self.assertNotIn("TELEGRAM_BOT_TOKEN", isolate_script)
        self.assertNotIn("api.telegram.org", isolate_script)

    def test_not_due_targets_are_needs_review(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = generate_phase15ab_limited_scheduled_dry_run_plan(
                schedule=self.schedule,
                date_kst="2026-06-20",
                output_dir=Path(temp_dir) / "phase15ab",
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                target_briefing_types=("morning_intraday_briefing",),
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["not_due_target_count"], 1)

    def test_cli_reports_artifact_paths(self) -> None:
        with TemporaryDirectory() as temp_dir:
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "GCP_PROJECT_ID=marketsignalnote-v2\n"
                "DURABLE_OUTPUT_GCS_BUCKET=marketsignalnote-v2-briefing-artifacts\n",
                encoding="utf-8",
            )
            output_dir = Path(temp_dir) / "phase15ab"
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "phase15ab-limited-scheduled-dry-run",
                        "--date-kst",
                        "2026-06-18",
                        "--output-dir",
                        str(output_dir),
                        "--env-file",
                        str(env_path),
                        "--durable-output-bucket",
                        "marketsignalnote-v2-briefing-artifacts",
                    ]
                )

        self.assertEqual(code, 0)
        output = stdout.getvalue()
        self.assertIn("phase15ab_limited_scheduled_dry_run_batch.json", output)
        self.assertIn("overall_status: PASS", output)
        self.assertIn("target_job_count: 3", output)
        self.assertIn("broad_live_telegram_closed: True", output)


def _runtime(temp_dir: str) -> RuntimeConfig:
    return RuntimeConfig(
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


if __name__ == "__main__":
    unittest.main()
