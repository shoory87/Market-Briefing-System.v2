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
from market_briefing.phase15ae_limited_live_rollout import (
    Phase15AELimitedLiveRolloutError,
    generate_phase15ae_limited_live_rollout_plan,
    generate_phase15ae_limited_live_rollout_verification_report,
)


class Phase15AELimitedLiveRolloutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]
        self.schedule = load_automation_schedule(
            self.root / "configs" / "automation_schedule.example.json"
        )
        self.calendar = load_market_calendar(
            self.root / "configs" / "market_calendar.example.json"
        )

    def test_generates_three_target_live_rollout_plan_without_execution(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i, phase15ad = _write_pass_evidence(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ae"
            report = generate_phase15ae_limited_live_rollout_plan(
                schedule=self.schedule,
                date_kst="2026-06-23",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
                phase15ad_verification_report_path=phase15ad,
                schedule_path="configs/automation_schedule.example.json",
            )
            saved = load_json_file(
                output_dir / "2026-06-23" / "phase15ae_limited_live_rollout_plan.json"
            )
            precheck_script = (
                output_dir / "2026-06-23" / "gcloud_15ae_precheck.dry_run.ps1"
            ).read_text(encoding="utf-8")
            live_script = (
                output_dir / "2026-06-23" / "gcloud_15ae_isolate_targets_live.operator_run.ps1"
            ).read_text(encoding="utf-8")
            monitoring_script = (
                output_dir / "2026-06-23" / "gcloud_15ae_monitoring.dry_run.ps1"
            ).read_text(encoding="utf-8")
            fetch_script = (
                output_dir / "2026-06-23" / "gcloud_15ae_manifest_fetch.dry_run.ps1"
            ).read_text(encoding="utf-8")
            restore_script = (
                output_dir / "2026-06-23" / "gcloud_15ae_restore_dry_run.operator_run.ps1"
            ).read_text(encoding="utf-8")
            task_register_script = (
                output_dir
                / "2026-06-23"
                / "gcloud_15ae_windows_task_register.operator_run.ps1"
            ).read_text(encoding="utf-8")
            task_status_script = (
                output_dir / "2026-06-23" / "gcloud_15ae_windows_task_status.dry_run.ps1"
            ).read_text(encoding="utf-8")
            isolate_wrapper = (
                output_dir / "2026-06-23" / "windows_task_15ae_1030_isolate.operator_run.ps1"
            ).read_text(encoding="utf-8")
            fetch_verify_restore_wrapper = (
                output_dir
                / "2026-06-23"
                / "windows_task_15ae_1635_fetch_verify_restore.operator_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_OPERATOR_APPROVAL")
        self.assertTrue(report["summary"]["evidence_ready"])
        self.assertFalse(report["gcp_execution"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertTrue(report["summary"]["broad_live_telegram_closed"])
        self.assertEqual(report["summary"]["target_job_count"], 3)
        self.assertEqual(report["summary"]["estimated_max_provider_calls"], 24)
        self.assertEqual(
            report["summary"]["target_briefing_types"],
            [
                "morning_intraday_briefing",
                "afternoon_briefing",
                "closing_briefing",
            ],
        )
        self.assertEqual(
            {job["rollout_scheduler_action"] for job in report["non_target_jobs"]},
            {"pause"},
        )
        self.assertEqual(
            {job["expected_api_call_performed"] for job in report["non_target_jobs"]},
            {False},
        )
        self.assertEqual(saved["schema_version"], "phase15ae_limited_live_rollout_plan.v1")
        self.assertNotIn("TELEGRAM_MODE=live", precheck_script)
        self.assertIn("Telegram secret binding guard passed", precheck_script)
        self.assertIn("TELEGRAM_MODE=live", live_script)
        self.assertEqual(live_script.count("TELEGRAM_MODE=live"), 3)
        self.assertEqual(live_script.count("LLM_TIMEOUT_SECONDS=120"), 3)
        self.assertEqual(live_script.count("--due-only,--confirm-live-send"), 3)
        self.assertIn("LLM_RUN_CALL_BUDGET=8", live_script)
        self.assertIn("gcloud scheduler jobs pause", live_script)
        self.assertIn("scheduler state guard passed", live_script)
        self.assertEqual(precheck_script.count("TELEGRAM_MODE must be dry_run"), 9)
        self.assertEqual(precheck_script.count("LLM_RUN_CALL_BUDGET must be 2"), 9)
        self.assertEqual(precheck_script.count("must not include --confirm-live-send"), 9)
        self.assertIn("TELEGRAM_MODE must be live", monitoring_script)
        self.assertIn("Cloud Run args guard passed", monitoring_script)
        self.assertIn("scheduler state must be PAUSED", monitoring_script)
        self.assertEqual(monitoring_script.count("TELEGRAM_MODE must be dry_run"), 6)
        self.assertEqual(monitoring_script.count("must not include --confirm-live-send"), 6)
        self.assertIn("morning_briefing", fetch_script)
        self.assertIn("after_hours_briefing", fetch_script)
        self.assertEqual(fetch_script.count("=== Fetch Phase 15AE manifests:"), 9)
        self.assertIn("TELEGRAM_MODE=dry_run", restore_script)
        self.assertIn("LLM_RUN_CALL_BUDGET=2", restore_script)
        self.assertIn("LLM_TIMEOUT_SECONDS=60", restore_script)
        self.assertEqual(restore_script.count("TELEGRAM_MODE must be dry_run"), 9)
        self.assertEqual(restore_script.count("must not include --confirm-live-send"), 9)
        self.assertNotIn("--due-only,--confirm-live-send", restore_script)
        self.assertNotIn("TELEGRAM_BOT_TOKEN=", live_script)
        self.assertNotIn("api.telegram.org", live_script)
        self.assertIn("Phase15AE-20260623-1030-IsolateTargetsLive", task_register_script)
        self.assertIn("-StartWhenAvailable $false", task_register_script)
        self.assertIn("PHASE15AE_ALLOW_NON_KST_LOCAL_TIME", task_register_script)
        self.assertIn("Phase15AE-20260623-*", task_status_script)
        self.assertIn("[datetime]'2026-06-23 10:25:00'", isolate_wrapper)
        self.assertIn("[datetime]'2026-06-23 10:34:59'", isolate_wrapper)
        self.assertIn("$LASTEXITCODE", isolate_wrapper)
        self.assertIn("gcloud_15ae_isolate_targets_live.operator_run.ps1", isolate_wrapper)
        self.assertIn("gcloud_15ae_manifest_fetch.dry_run.ps1", fetch_verify_restore_wrapper)
        self.assertIn("phase15ae-limited-live-rollout-verification", fetch_verify_restore_wrapper)
        self.assertIn("gcloud_15ae_restore_dry_run.operator_run.ps1", fetch_verify_restore_wrapper)
        self.assertIn("exit 1", fetch_verify_restore_wrapper)

    def test_more_than_three_targets_is_rejected(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i, phase15ad = _write_pass_evidence(Path(temp_dir))
            with self.assertRaises(Phase15AELimitedLiveRolloutError):
                generate_phase15ae_limited_live_rollout_plan(
                    schedule=self.schedule,
                    date_kst="2026-06-23",
                    output_dir=Path(temp_dir) / "phase15ae",
                    runtime=_runtime(temp_dir),
                    market_calendar=self.calendar,
                    phase15h_report_path=phase15h,
                    phase15i_report_path=phase15i,
                    phase15ad_verification_report_path=phase15ad,
                    target_briefing_types=(
                        "morning_intraday_briefing",
                        "afternoon_briefing",
                        "closing_briefing",
                        "morning_briefing",
                    ),
                )

    def test_phase15ad_not_pass_keeps_plan_in_review(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i, phase15ad = _write_pass_evidence(Path(temp_dir))
            data = load_json_file(phase15ad)
            data["summary"]["overall_status"] = "NEEDS_REVIEW"
            data["summary"]["live_send_confirmed"] = False
            write_json_file(phase15ad, data)

            report = generate_phase15ae_limited_live_rollout_plan(
                schedule=self.schedule,
                date_kst="2026-06-23",
                output_dir=Path(temp_dir) / "phase15ae",
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
                phase15ad_verification_report_path=phase15ad,
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertFalse(report["summary"]["evidence_ready"])

    def test_cli_requires_date_kst(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i, phase15ad = _write_pass_evidence(Path(temp_dir))
            env_path = _write_env(Path(temp_dir))
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as stderr:
                with self.assertRaises(SystemExit) as raised:
                    main(
                        [
                            "phase15ae-limited-live-rollout-plan",
                            "--phase15h-report",
                            str(phase15h),
                            "--phase15i-report",
                            str(phase15i),
                            "--phase15ad-verification-report",
                            str(phase15ad),
                            "--env-file",
                            str(env_path),
                        ]
                    )

        self.assertNotEqual(raised.exception.code, 0)
        self.assertIn("--date-kst", stderr.getvalue())

    def test_cli_reports_artifact_paths(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i, phase15ad = _write_pass_evidence(Path(temp_dir))
            env_path = _write_env(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ae"
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "phase15ae-limited-live-rollout-plan",
                        "--date-kst",
                        "2026-06-23",
                        "--phase15h-report",
                        str(phase15h),
                        "--phase15i-report",
                        str(phase15i),
                        "--phase15ad-verification-report",
                        str(phase15ad),
                        "--output-dir",
                        str(output_dir),
                        "--env-file",
                        str(env_path),
                    ]
                )

        self.assertEqual(code, 0)
        output = stdout.getvalue()
        self.assertIn("phase15ae_limited_live_rollout_plan.json", output)
        self.assertIn("overall_status: NEEDS_OPERATOR_APPROVAL", output)
        self.assertIn("target_job_count: 3", output)
        self.assertIn("telegram_api_execution: False", output)

    def test_verification_passes_when_all_three_targets_sent_live(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i, phase15ad = _write_pass_evidence(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ae"
            plan = generate_phase15ae_limited_live_rollout_plan(
                schedule=self.schedule,
                date_kst="2026-06-23",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
                phase15ad_verification_report_path=phase15ad,
            )
            manifest_dir = Path(temp_dir) / "manifests"
            for briefing_type in plan["target_briefing_types"]:
                _write_live_target_manifests(manifest_dir, briefing_type)

            report = generate_phase15ae_limited_live_rollout_verification_report(
                phase15ae_report_path=Path(plan["artifacts"]["report_json"]),
                manifest_dir=manifest_dir,
                output_dir=output_dir,
                strict_after_rollout=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(report["summary"]["target_pass_count"], 3)
        self.assertEqual(report["summary"]["telegram_api_call_performed_count"], 3)
        self.assertFalse(report["telegram_api_execution"])

    def test_verification_rejects_non_target_live_send(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i, phase15ad = _write_pass_evidence(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ae"
            plan = generate_phase15ae_limited_live_rollout_plan(
                schedule=self.schedule,
                date_kst="2026-06-23",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
                phase15ad_verification_report_path=phase15ad,
            )
            manifest_dir = Path(temp_dir) / "manifests"
            for briefing_type in plan["target_briefing_types"]:
                _write_live_target_manifests(manifest_dir, briefing_type)
            _write_live_target_manifests(manifest_dir, "morning_briefing")

            report = generate_phase15ae_limited_live_rollout_verification_report(
                phase15ae_report_path=Path(plan["artifacts"]["report_json"]),
                manifest_dir=manifest_dir,
                output_dir=output_dir,
                strict_after_rollout=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertEqual(report["summary"]["non_target_live_send_count"], 1)
        self.assertIn("non_target_live_send", {issue["category"] for issue in report["issues"]})

    def test_verification_rejects_stale_telegram_namespace(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i, phase15ad = _write_pass_evidence(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ae"
            plan = generate_phase15ae_limited_live_rollout_plan(
                schedule=self.schedule,
                date_kst="2026-06-23",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
                phase15ad_verification_report_path=phase15ad,
            )
            manifest_dir = Path(temp_dir) / "manifests"
            for briefing_type in plan["target_briefing_types"]:
                stale = (
                    "2026-06-23/"
                    f"{briefing_type}/market-briefing-{briefing_type.replace('_', '-')}-old"
                )
                _write_live_target_manifests(
                    manifest_dir,
                    briefing_type,
                    telegram_namespace=stale if briefing_type == "closing_briefing" else None,
                )

            report = generate_phase15ae_limited_live_rollout_verification_report(
                phase15ae_report_path=Path(plan["artifacts"]["report_json"]),
                manifest_dir=manifest_dir,
                output_dir=output_dir,
                strict_after_rollout=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        closing = _target_result(report, "closing_briefing")
        self.assertFalse(closing["telegram_manifest_found"])
        self.assertIn("telegram_manifest_namespace_mismatch", _issue_codes(closing))

    def test_verification_rejects_scheduled_budget_mismatch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            phase15h, phase15i, phase15ad = _write_pass_evidence(Path(temp_dir))
            output_dir = Path(temp_dir) / "phase15ae"
            plan = generate_phase15ae_limited_live_rollout_plan(
                schedule=self.schedule,
                date_kst="2026-06-23",
                output_dir=output_dir,
                runtime=_runtime(temp_dir),
                market_calendar=self.calendar,
                phase15h_report_path=phase15h,
                phase15i_report_path=phase15i,
                phase15ad_verification_report_path=phase15ad,
            )
            manifest_dir = Path(temp_dir) / "manifests"
            for briefing_type in plan["target_briefing_types"]:
                _write_live_target_manifests(
                    manifest_dir,
                    briefing_type,
                    scheduled_budget=2 if briefing_type == "afternoon_briefing" else 8,
                )

            report = generate_phase15ae_limited_live_rollout_verification_report(
                phase15ae_report_path=Path(plan["artifacts"]["report_json"]),
                manifest_dir=manifest_dir,
                output_dir=output_dir,
                strict_after_rollout=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertEqual(report["summary"]["scheduled_llm_budget_mismatch_count"], 1)
        self.assertEqual(report["summary"]["target_runtime_config_mismatch_count"], 1)
        afternoon = _target_result(report, "afternoon_briefing")
        self.assertEqual(afternoon["scheduled_llm_run_call_budget"], 2)
        self.assertIn("scheduled_llm_budget_mismatch", _issue_codes(afternoon))


def _write_pass_evidence(root: Path) -> tuple[Path, Path, Path]:
    phase15h = root / "phase15h_first_window_verification_report.json"
    phase15i = root / "phase15i_pre_live_security_gate_report.json"
    phase15ad = root / "phase15ad_live_canary_verification_report.json"
    write_json_file(
        phase15h,
        {
            "schema_version": "phase15h_first_window_verification.v1",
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
            "schema_version": "phase15i_pre_live_security_gate.v1",
            "date_kst": "2026-06-19",
            "summary": {
                "overall_status": "PASS",
                "secret_finding_count": 0,
                "broad_live_ready": True,
            },
        },
    )
    write_json_file(
        phase15ad,
        {
            "schema_version": "phase15ad_live_canary_verification.v1",
            "date_kst": "2026-06-22",
            "summary": {
                "overall_status": "PASS",
                "target_briefing_type": "morning_intraday_briefing",
                "telegram_api_call_performed_count": 1,
                "live_send_confirmed": True,
                "sent_attempt_count": 2,
                "broad_live_telegram_closed": True,
            },
        },
    )
    return phase15h, phase15i, phase15ad


def _write_live_target_manifests(
    root: Path,
    briefing_type: str,
    *,
    telegram_namespace: str | None = None,
    scheduled_budget: int = 8,
) -> None:
    job_name = f"market-briefing-{briefing_type.replace('_', '-')}"
    namespace = f"2026-06-23/{briefing_type}/{job_name}-live"
    namespace_dir = root / namespace
    namespace_dir.mkdir(parents=True, exist_ok=True)
    telegram_dir = root / (telegram_namespace or namespace)
    telegram_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(
        namespace_dir / "scheduled_job_run_manifest.json",
        {
            "schema_version": "scheduled_briefing_job_run.v1",
            "briefing_type": briefing_type,
            "date_kst": "2026-06-23",
            "as_of_kst": "2026-06-23 10:30",
            "completed_at_utc": "2026-06-23T01:40:30Z",
            "telegram_mode": "live",
            "llm_run_call_budget": scheduled_budget,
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
            "briefing_type": briefing_type,
            "date_kst": "2026-06-23",
            "as_of_kst": "2026-06-23 10:30",
            "namespace": namespace,
            "status": "completed",
            "file_count": 20,
        },
    )
    write_json_file(
        telegram_dir / "telegram_send_manifest.json",
        {
            "schema_version": "telegram_send_manifest.v1",
            "briefing_type": briefing_type,
            "as_of_kst": "2026-06-23 10:30",
            "created_at_kst": "2026-06-23 10:40",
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


def _target_result(report: dict, briefing_type: str) -> dict:
    return next(result for result in report["target_results"] if result["briefing_type"] == briefing_type)


def _issue_codes(result: dict) -> set[str]:
    return {issue["category"] for issue in result["issues"]}


def _write_env(root: Path) -> Path:
    env_path = root / ".env"
    env_path.write_text(
        "GCP_PROJECT_ID=marketsignalnote-v2\n"
        "DURABLE_OUTPUT_GCS_BUCKET=marketsignalnote-v2-briefing-artifacts\n",
        encoding="utf-8",
    )
    return env_path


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
