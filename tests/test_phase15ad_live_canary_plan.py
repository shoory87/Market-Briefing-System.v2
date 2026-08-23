from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.automation import load_automation_schedule
from market_briefing.cli import main
from market_briefing.config import RuntimeConfig
from market_briefing.jsonio import load_json_file, write_json_file
from market_briefing.market_calendar import load_market_calendar
from market_briefing.phase15ad_live_canary_plan import (
    generate_phase15ad_live_canary_plan,
    generate_phase15ad_live_canary_verification_report,
)


class Phase15ADLiveCanaryPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.schedule = load_automation_schedule(
            self.root / "configs" / "automation_schedule.example.json"
        )
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def test_generates_operator_approval_plan_without_execution(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i = _write_pass_evidence(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ad"
            report = generate_phase15ad_live_canary_plan(
                schedule=self.schedule,
                date_kst="2026-06-22",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
                schedule_path="configs/automation_schedule.example.json",
            )
            saved = load_json_file(output_dir / "2026-06-22" / "phase15ad_live_canary_plan.json")
            precheck_script = (
                output_dir / "2026-06-22" / "gcloud_15ad_live_canary_precheck.dry_run.ps1"
            ).read_text(encoding="utf-8")
            execute_script = (
                output_dir / "2026-06-22" / "gcloud_15ad_execute_live_canary.operator_run.ps1"
            ).read_text(encoding="utf-8")
            report_md = (
                output_dir / "2026-06-22" / "phase15ad_live_canary_plan.md"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_OPERATOR_APPROVAL")
        self.assertTrue(report["summary"]["evidence_ready"])
        self.assertFalse(report["gcp_execution"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertTrue(report["summary"]["broad_live_telegram_closed"])
        self.assertEqual(report["target"]["briefing_type"], "morning_intraday_briefing")
        self.assertEqual(saved["schema_version"], "phase15ad_live_canary_plan.v1")
        self.assertNotIn("TELEGRAM_MODE=live", precheck_script)
        self.assertIn("TELEGRAM_MODE=live", execute_script)
        self.assertIn("--confirm-live-send", execute_script)
        self.assertIn("LLM_RUN_CALL_BUDGET=8", execute_script)
        self.assertIn("Phase 15AD cutoff guard passed", execute_script)
        self.assertIn("blocked before data cutoff 2026-06-22 10:30 KST", execute_script)
        self.assertIn("Telegram secret binding guard passed", precheck_script)
        self.assertIn("TELEGRAM_BOT_TOKEN must be bound from Secret Manager", precheck_script)
        self.assertNotIn("TELEGRAM_BOT_TOKEN=", execute_script)
        self.assertNotIn("TELEGRAM_BOT_TOKEN=", precheck_script)
        self.assertNotIn("api.telegram.org", execute_script)
        self.assertIn("phase15ad-live-canary-verification --strict-after-canary", report_md)
        self.assertNotIn("Run Phase 15H strict verification", report_md)
        self.assertIn("phase15ad-live-canary-verification", report["next_verification_commands"][-1])
        self.assertNotIn("phase15h-first-window-verification", "\n".join(report["next_verification_commands"]))

    def test_missing_security_evidence_is_needs_review(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, _phase15i = _write_pass_evidence(Path(temp_dir))
            report = generate_phase15ad_live_canary_plan(
                schedule=self.schedule,
                date_kst="2026-06-22",
                output_dir=Path(temp_dir) / "phase15ad",
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=Path(temp_dir) / "missing_phase15i.json",
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertFalse(report["summary"]["evidence_ready"])

    def test_cli_reports_artifact_paths(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i = _write_pass_evidence(Path(temp_dir))
            env_path = Path(temp_dir) / ".env"
            env_path.write_text(
                "GCP_PROJECT_ID=marketsignalnote-v2\n"
                "DURABLE_OUTPUT_GCS_BUCKET=marketsignalnote-v2-briefing-artifacts\n",
                encoding="utf-8",
            )
            output_dir = Path(temp_dir) / "phase15ad"
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "phase15ad-live-canary-plan",
                        "--date-kst",
                        "2026-06-22",
                        "--phase15h-report",
                        str(phase15h),
                        "--phase15i-report",
                        str(phase15i),
                        "--output-dir",
                        str(output_dir),
                        "--env-file",
                        str(env_path),
                    ]
                )

        self.assertEqual(code, 0)
        output = stdout.getvalue()
        self.assertIn("phase15ad_live_canary_plan.json", output)
        self.assertIn("overall_status: NEEDS_OPERATOR_APPROVAL", output)
        self.assertIn("target_briefing_type: morning_intraday_briefing", output)
        self.assertIn("telegram_api_execution: False", output)

    def test_verification_accepts_intentional_live_canary_send(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i = _write_pass_evidence(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ad"
            plan = generate_phase15ad_live_canary_plan(
                schedule=self.schedule,
                date_kst="2026-06-22",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
            )
            manifest_dir = Path(temp_dir) / "manifests"
            _write_live_canary_manifests(manifest_dir)
            report = generate_phase15ad_live_canary_verification_report(
                phase15ad_report_path=Path(plan["artifacts"]["report_json"]),
                manifest_dir=manifest_dir,
                output_dir=output_dir,
                strict_after_canary=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(report["summary"]["telegram_api_call_performed_count"], 1)
        self.assertTrue(report["summary"]["live_send_confirmed"])
        self.assertFalse(report["telegram_api_execution"])

    def test_verification_rejects_telegram_manifest_from_other_execution_namespace(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i = _write_pass_evidence(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ad"
            plan = generate_phase15ad_live_canary_plan(
                schedule=self.schedule,
                date_kst="2026-06-22",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
            )
            manifest_dir = Path(temp_dir) / "manifests"
            _write_live_canary_manifests(
                manifest_dir,
                telegram_namespace=(
                    "2026-06-22/morning_intraday_briefing/"
                    "market-briefing-morning-intraday-briefing-canary-old"
                ),
            )
            report = generate_phase15ad_live_canary_verification_report(
                phase15ad_report_path=Path(plan["artifacts"]["report_json"]),
                manifest_dir=manifest_dir,
                output_dir=output_dir,
                strict_after_canary=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertFalse(report["target_result"]["telegram_manifest_found"])
        self.assertEqual(report["target_result"]["telegram_candidate_count"], 1)
        categories = {issue["category"] for issue in report["target_result"]["issues"]}
        self.assertIn("telegram_manifest_namespace_mismatch", categories)

    def test_verification_strict_missing_manifests_fails(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i = _write_pass_evidence(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ad"
            plan = generate_phase15ad_live_canary_plan(
                schedule=self.schedule,
                date_kst="2026-06-22",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
            )
            report = generate_phase15ad_live_canary_verification_report(
                phase15ad_report_path=Path(plan["artifacts"]["report_json"]),
                manifest_dir=Path(temp_dir) / "missing",
                output_dir=output_dir,
                strict_after_canary=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertFalse(report["summary"]["scheduled_manifest_found"])


def _write_pass_evidence(root: Path) -> tuple[Path, Path]:
    phase15h = root / "phase15h_first_window_verification_report.json"
    phase15i = root / "phase15i_pre_live_security_gate_report.json"
    write_json_file(
        phase15h,
        {
            "schema_version": "phase15h_first_window_verification_report.v1",
            "date_kst": "2026-06-19",
            "summary": {
                "overall_status": "PASS",
                "telegram_api_call_performed_count": 0,
                "provider_limit_blocked_count": 0,
            },
        },
    )
    write_json_file(
        phase15i,
        {
            "schema_version": "phase15i_pre_live_security_gate_report.v1",
            "date_kst": "2026-06-19",
            "summary": {
                "overall_status": "PASS",
                "secret_finding_count": 0,
                "broad_live_ready": True,
            },
        },
    )
    return phase15h, phase15i


def _write_live_canary_manifests(root: Path, *, telegram_namespace: str | None = None) -> None:
    namespace = "2026-06-22/morning_intraday_briefing/market-briefing-morning-intraday-briefing-canary"
    namespace_dir = root / namespace
    namespace_dir.mkdir(parents=True, exist_ok=True)
    telegram_dir = root / (telegram_namespace or namespace)
    telegram_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(
        namespace_dir / "scheduled_job_run_manifest.json",
        {
            "schema_version": "scheduled_briefing_job_run.v1",
            "briefing_type": "morning_intraday_briefing",
            "date_kst": "2026-06-22",
            "as_of_kst": "2026-06-22 10:30",
            "completed_at_utc": "2026-06-22T01:40:30Z",
            "telegram_mode": "live",
            "schedule_due": True,
            "status": "completed",
            "durable_output_namespace": namespace,
            "steps": [
                {
                    "name": "send_telegram",
                    "status": "sent",
                    "dispatch_decision": "ready_to_send",
                    "api_call_performed": True,
                }
            ],
        },
    )
    write_json_file(
        namespace_dir / "durable_output_manifest.json",
        {
            "schema_version": "durable_output_manifest.v1",
            "briefing_type": "morning_intraday_briefing",
            "date_kst": "2026-06-22",
            "as_of_kst": "2026-06-22 10:30",
            "namespace": namespace,
            "status": "completed",
            "file_count": 20,
        },
    )
    write_json_file(
        telegram_dir / "telegram_send_manifest.json",
        {
            "schema_version": "telegram_send_manifest.v1",
            "briefing_type": "morning_intraday_briefing",
            "as_of_kst": "2026-06-22 10:30",
            "created_at_kst": "2026-06-22 10:40",
            "send_mode": "live",
            "dispatch_decision": "ready_to_send",
            "dispatch_status": "sent",
            "api_call_performed": True,
            "live_send_confirmed": True,
            "attempts": [
                {
                    "part_index": 1,
                    "attempt_index": 1,
                    "status": "sent",
                    "telegram_message_id": "1000",
                }
            ],
        },
    )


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
