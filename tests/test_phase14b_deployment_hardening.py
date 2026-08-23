from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import copy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.automation import AutomationSchedule, load_automation_schedule
from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.jsonio import load_json_file
from market_briefing.market_calendar import load_market_calendar
from market_briefing.phase14b_deployment_hardening import (
    Phase14BDeploymentHardeningError,
    generate_phase14b_deployment_hardening_report,
)


class Phase14BDeploymentHardeningTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.schedule = load_automation_schedule(
            self.root / "configs" / "automation_schedule.example.json"
        )
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def test_generates_hardened_container_and_gcloud_artifacts(self) -> None:
        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "phase14b"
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
                    "TELEGRAM_IDEMPOTENCY_STORE": "gcs",
                    "TELEGRAM_IDEMPOTENCY_GCS_BUCKET": "marketsignalnote-v2-briefing-artifacts",
                    "DURABLE_OUTPUT_STORE": "gcs",
                    "DURABLE_OUTPUT_GCS_BUCKET": "marketsignalnote-v2-briefing-artifacts",
                },
            )

            report = generate_phase14b_deployment_hardening_report(
                project_root=self.root,
                schedule=self.schedule,
                date_kst="2026-06-03",
                output_dir=output_dir,
                runtime=runtime,
                market_calendar=self.calendar,
                schedule_path="configs/automation_schedule.example.json",
            )
            saved = load_json_file(
                output_dir
                / "2026-06-03"
                / "phase14b_deployment_hardening_report.json"
            )
            cloud_run = load_json_file(
                output_dir / "2026-06-03" / "cloud_run_jobs.hardened.dry_run.json"
            )
            scheduler = load_json_file(
                output_dir / "2026-06-03" / "cloud_scheduler_jobs.hardened.dry_run.json"
            )
            script = (
                output_dir / "2026-06-03" / "gcloud_commands.dry_run.ps1"
            ).read_text(encoding="utf-8")
            staged_scripts = [
                output_dir / "2026-06-03" / "gcloud_01_setup.dry_run.ps1",
                output_dir / "2026-06-03" / "gcloud_02_secrets_and_access.dry_run.ps1",
                output_dir / "2026-06-03" / "gcloud_03_secret_version_checks.dry_run.ps1",
                output_dir / "2026-06-03" / "gcloud_04_build_image.dry_run.ps1",
                output_dir / "2026-06-03" / "gcloud_05_deploy_cloud_run_jobs.dry_run.ps1",
                output_dir / "2026-06-03" / "gcloud_06_create_scheduler_jobs.dry_run.ps1",
            ]
            staged_contents = [path.read_text(encoding="utf-8") for path in staged_scripts]

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertTrue(report["summary"]["command_plan_ready"])
        self.assertTrue(report["summary"]["cloud_run_durable_storage_ready"])
        self.assertEqual(len(cloud_run["jobs"]), 9)
        self.assertEqual(len(scheduler["jobs"]), 9)
        self.assertEqual(
            saved["schema_version"],
            "phase14b_deployment_hardening_report.v1",
        )
        first_job = cloud_run["jobs"][0]
        self.assertIn("scheduled-briefing-job", first_job["args"])
        self.assertIn("--briefing-type", first_job["args"])
        self.assertNotIn("--collector-mode", first_job["args"])
        self.assertNotIn("--llm-mode", first_job["args"])
        self.assertNotIn("--telegram-mode", first_job["args"])
        self.assertEqual(first_job["plain_env"]["COLLECTOR_MODE"], "live")
        self.assertEqual(first_job["plain_env"]["LLM_MODE"], "live")
        self.assertEqual(first_job["plain_env"]["TELEGRAM_MODE"], "dry_run")
        self.assertEqual(first_job["plain_env"]["LLM_RUN_CALL_BUDGET"], "2")
        self.assertEqual(first_job["plain_env"]["MODEL_GPT_STRATEGIST"], "openai/gpt-4.1")
        self.assertEqual(first_job["plain_env"]["MODEL_GPT_MINI"], "openai/gpt-4.1-mini")
        self.assertEqual(first_job["plain_env"]["MODEL_GEMINI_FLASH"], "gemini-3.5-flash")
        self.assertEqual(
            first_job["plain_env"]["MODEL_GEMINI_LITE"],
            "gemini-3.1-flash-lite",
        )
        self.assertEqual(first_job["plain_env"]["TELEGRAM_IDEMPOTENCY_STORE"], "gcs")
        self.assertEqual(
            first_job["plain_env"]["TELEGRAM_IDEMPOTENCY_GCS_BUCKET"],
            "marketsignalnote-v2-briefing-artifacts",
        )
        self.assertEqual(
            first_job["plain_env"]["TELEGRAM_IDEMPOTENCY_GCS_PREFIX"],
            "telegram_idempotency",
        )
        self.assertEqual(first_job["plain_env"]["DURABLE_OUTPUT_STORE"], "gcs")
        self.assertEqual(
            first_job["plain_env"]["DURABLE_OUTPUT_GCS_BUCKET"],
            "marketsignalnote-v2-briefing-artifacts",
        )
        self.assertEqual(
            first_job["plain_env"]["DURABLE_OUTPUT_GCS_PREFIX"],
            "scheduled_outputs",
        )
        self.assertIn("TELEGRAM_BOT_TOKEN", first_job["env_secret_names"])
        self.assertIn("TELEGRAM_CHAT_ID", first_job["env_secret_names"])
        self.assertIn("TELEGRAM_BOT_TOKEN=TELEGRAM_BOT_TOKEN:latest", first_job["deploy_command"])
        self.assertIn("TELEGRAM_CHAT_ID=TELEGRAM_CHAT_ID:latest", first_job["deploy_command"])
        self.assertIn("marketsignalnote-v2", first_job["deploy_command"])
        self.assertIn("gcloud builds submit", script)
        self.assertIn("gcloud scheduler jobs create http", script)
        self.assertIn("MODEL_GEMINI_FLASH=gemini-3.5-flash", script)
        self.assertIn("LLM_RUN_CALL_BUDGET=2", script)
        self.assertIn("Missing enabled Secret Manager version", script)
        self.assertIn("run.googleapis.com/v2/projects/marketsignalnote-v2", script)
        self.assertIn("gcloud services enable", staged_contents[0])
        self.assertIn("$cloudBuildRuntimeSa", script)
        self.assertIn("roles/artifactregistry.writer", staged_contents[0])
        self.assertIn("roles/logging.logWriter", staged_contents[0])
        self.assertIn("roles/storage.objectViewer", staged_contents[0])
        self.assertIn("gcloud secrets add-iam-policy-binding", staged_contents[1])
        self.assertIn("Missing enabled Secret Manager version", staged_contents[2])
        self.assertIn("gcloud builds submit", staged_contents[3])
        self.assertIn("gcloud run jobs deploy", staged_contents[4])
        self.assertIn("gcloud scheduler jobs create http", staged_contents[5])
        self.assertFalse(report["gcp_execution"])
        self.assertFalse(report["telegram_api_execution"])

    def test_command_plan_is_not_ready_when_effective_gemini_models_drift(self) -> None:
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
                    "MODEL_GEMINI_FLASH": "gemini-2.5-flash",
                    "MODEL_GEMINI_LITE": "gemini-2.5-flash-lite",
                    "TELEGRAM_IDEMPOTENCY_STORE": "gcs",
                    "TELEGRAM_IDEMPOTENCY_GCS_BUCKET": "marketsignalnote-v2-briefing-artifacts",
                    "DURABLE_OUTPUT_STORE": "gcs",
                    "DURABLE_OUTPUT_GCS_BUCKET": "marketsignalnote-v2-briefing-artifacts",
                },
            )

            report = generate_phase14b_deployment_hardening_report(
                project_root=self.root,
                schedule=self.schedule,
                date_kst="2026-06-03",
                output_dir=Path(temp_dir) / "phase14b",
                runtime=runtime,
                market_calendar=self.calendar,
            )

        self.assertFalse(report["summary"]["command_plan_ready"])
        self.assertFalse(report["readiness"]["gemini_models_ready"])
        self.assertIn(
            "MODEL_GEMINI_FLASH must resolve to gemini-3.5-flash",
            report["readiness"]["gemini_model_issues"],
        )

    def test_cloud_run_dry_run_requires_gcs_durable_storage_for_pass(self) -> None:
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

            report = generate_phase14b_deployment_hardening_report(
                project_root=self.root,
                schedule=self.schedule,
                date_kst="2026-06-03",
                output_dir=Path(temp_dir) / "phase14b",
                runtime=runtime,
                market_calendar=self.calendar,
                telegram_mode="dry_run",
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertFalse(report["summary"]["cloud_run_durable_storage_ready"])
        self.assertIn(
            "TELEGRAM_IDEMPOTENCY_STORE must be gcs",
            " ".join(report["summary"]["cloud_run_durable_storage_issues"]),
        )
        self.assertIn(
            "DURABLE_OUTPUT_STORE must be gcs",
            " ".join(report["summary"]["cloud_run_durable_storage_issues"]),
        )

    def test_cloud_run_llm_run_call_budget_must_be_non_negative(self) -> None:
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
                    "CLOUD_RUN_LLM_RUN_CALL_BUDGET": "-1",
                },
            )

            with self.assertRaises(Phase14BDeploymentHardeningError) as raised:
                generate_phase14b_deployment_hardening_report(
                    project_root=self.root,
                    schedule=self.schedule,
                    date_kst="2026-06-03",
                    output_dir=Path(temp_dir) / "phase14b",
                    runtime=runtime,
                    market_calendar=self.calendar,
                )

        self.assertIn(
            "CLOUD_RUN_LLM_RUN_CALL_BUDGET must be a non-negative integer",
            str(raised.exception),
        )

    def test_does_not_expose_secret_values(self) -> None:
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
                    "GITHUB_MODELS_TOKEN": "secret-github",
                    "GEMINI_API_KEY": "secret-gemini",
                    "TELEGRAM_BOT_TOKEN": "secret-telegram",
                    "TELEGRAM_CHAT_ID": "secret-chat",
                },
            )

            report = generate_phase14b_deployment_hardening_report(
                project_root=self.root,
                schedule=self.schedule,
                date_kst="2026-06-03",
                output_dir=Path(temp_dir) / "phase14b",
                runtime=runtime,
                market_calendar=self.calendar,
                telegram_mode="live",
            )
            text = json.dumps(report, ensure_ascii=False)

        self.assertIn("GITHUB_MODELS_TOKEN", text)
        self.assertIn("TELEGRAM_BOT_TOKEN", text)
        self.assertNotIn("secret-github", text)
        self.assertNotIn("secret-gemini", text)
        self.assertNotIn("secret-telegram", text)
        self.assertNotIn("secret-chat", text)

    def test_phase14b_cli_reports_artifact_paths(self) -> None:
        fake_report = {
            "report_dir": "outputs/phase14b_deployment_hardening/2026-06-13",
            "summary": {
                "overall_status": "PASS",
                "command_plan_ready": True,
                "job_count": 9,
                "cloud_run_job_count": 9,
                "scheduler_job_count": 9,
                "missing_required": [],
            },
        }

        with patch(
            "market_briefing.cli_handlers_phase13_14.generate_phase14b_deployment_hardening_report",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["phase14b-deployment-hardening", "--date-kst", "2026-06-13"])

        self.assertEqual(code, 0)
        self.assertIn("phase14b_deployment_hardening_report.json", stdout.getvalue())
        self.assertIn("overall_status: PASS", stdout.getvalue())

    def test_scheduler_cron_uses_schedule_config_not_hardcoded_table(self) -> None:
        data = copy.deepcopy(self.schedule.data)
        data["jobs"][0]["send_time_kst"] = "08:05"
        schedule = AutomationSchedule(data)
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

            report = generate_phase14b_deployment_hardening_report(
                project_root=self.root,
                schedule=schedule,
                date_kst="2026-06-03",
                output_dir=Path(temp_dir) / "phase14b",
                runtime=runtime,
                market_calendar=self.calendar,
                briefing_type="morning_briefing",
            )

        self.assertEqual(report["cloud_scheduler_jobs"][0]["schedule"], "5 8 * * 1-5")

    def test_live_mode_is_not_ready_until_durable_idempotency_is_implemented(self) -> None:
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

            report = generate_phase14b_deployment_hardening_report(
                project_root=self.root,
                schedule=self.schedule,
                date_kst="2026-06-03",
                output_dir=Path(temp_dir) / "phase14b",
                runtime=runtime,
                market_calendar=self.calendar,
                telegram_mode="live",
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertFalse(report["summary"]["live_idempotency_ready"])

    def test_secret_mapping_respects_runtime_modes_and_optional_values(self) -> None:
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
                    "SEC_USER_AGENT": "market-briefing-system-v2 ops@example.com",
                },
            )

            report = generate_phase14b_deployment_hardening_report(
                project_root=self.root,
                schedule=self.schedule,
                date_kst="2026-06-03",
                output_dir=Path(temp_dir) / "phase14b",
                runtime=runtime,
                market_calendar=self.calendar,
                llm_mode="sample",
                collector_mode="live",
                telegram_mode="live",
            )

        secret_names = report["cloud_run_jobs"][0]["env_secret_names"]
        plain_env = report["cloud_run_jobs"][0]["plain_env"]
        self.assertNotIn("GEMINI_API_KEY", secret_names)
        self.assertNotIn("GITHUB_MODELS_TOKEN", secret_names)
        self.assertNotIn("KIS_ACCESS_TOKEN", secret_names)
        self.assertNotIn("SEC_USER_AGENT", secret_names)
        self.assertNotIn("TELEGRAM_MESSAGE_THREAD_ID", secret_names)
        self.assertIn("TELEGRAM_BOT_TOKEN", secret_names)
        self.assertIn("TELEGRAM_CHAT_ID", secret_names)
        self.assertEqual(
            plain_env["SEC_USER_AGENT"],
            "market-briefing-system-v2 ops@example.com",
        )


if __name__ == "__main__":
    unittest.main()
