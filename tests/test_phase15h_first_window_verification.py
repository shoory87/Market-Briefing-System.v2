from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from market_briefing.jsonio import load_json_file, write_json_file
from market_briefing.phase15h_first_window_verification import (
    generate_phase15h_first_window_verification_report,
)


class Phase15HFirstWindowVerificationTests(unittest.TestCase):
    def test_passes_when_all_due_manifests_are_safe_dry_run(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15g_report = _write_phase15g_report(root)
            manifest_dir = root / "downloaded_manifests"
            _write_manifest_pair(manifest_dir, "weekend_news_briefing")
            _write_manifest_pair(manifest_dir, "weekly_strategy_report")

            report = generate_phase15h_first_window_verification_report(
                phase15g_report_path=phase15g_report,
                manifest_dir=manifest_dir,
                output_dir=root / "phase15h",
            )
            saved = load_json_file(
                root
                / "phase15h"
                / "2026-06-14"
                / "phase15h_first_window_verification_report.json"
            )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(report["summary"]["status_counts"]["PASS"], 2)
        self.assertEqual(report["summary"]["telegram_api_call_performed_count"], 0)
        self.assertEqual(saved["schema_version"], "phase15h_first_window_verification.v1")

    def test_missing_manifests_are_needs_review_before_window_completes(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15g_report = _write_phase15g_report(root)
            manifest_dir = root / "downloaded_manifests"
            _write_manifest_pair(manifest_dir, "weekend_news_briefing")

            report = generate_phase15h_first_window_verification_report(
                phase15g_report_path=phase15g_report,
                manifest_dir=manifest_dir,
                output_dir=root / "phase15h",
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["missing_scheduled_manifest_count"], 1)
        self.assertEqual(report["summary"]["missing_durable_manifest_count"], 1)
        weekly = _job_result(report, "weekly_strategy_report")
        self.assertEqual(weekly["status"], "NEEDS_REVIEW")
        self.assertIn("missing_scheduled_manifest", _issue_codes(weekly))

    def test_missing_manifests_are_fail_in_strict_after_window_mode(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15g_report = _write_phase15g_report(root)
            manifest_dir = root / "downloaded_manifests"
            _write_manifest_pair(manifest_dir, "weekend_news_briefing")

            report = generate_phase15h_first_window_verification_report(
                phase15g_report_path=phase15g_report,
                manifest_dir=manifest_dir,
                output_dir=root / "phase15h",
                strict_after_window=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        weekly = _job_result(report, "weekly_strategy_report")
        self.assertEqual(weekly["status"], "FAIL")
        self.assertTrue(weekly["strict_after_window"])
        self.assertIn("missing_scheduled_manifest", _issue_codes(weekly))


    def test_telegram_api_call_in_dry_run_window_is_fail(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15g_report = _write_phase15g_report(root)
            manifest_dir = root / "downloaded_manifests"
            _write_manifest_pair(manifest_dir, "weekend_news_briefing")
            _write_manifest_pair(
                manifest_dir,
                "weekly_strategy_report",
                telegram_mode="dry_run",
                api_call_performed=True,
            )

            report = generate_phase15h_first_window_verification_report(
                phase15g_report_path=phase15g_report,
                manifest_dir=manifest_dir,
                output_dir=root / "phase15h",
            )

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertEqual(report["summary"]["telegram_api_call_performed_count"], 1)
        weekly = _job_result(report, "weekly_strategy_report")
        self.assertEqual(weekly["status"], "FAIL")
        self.assertIn("telegram_api_call_performed", _issue_codes(weekly))

    def test_provider_limit_failed_manifest_is_needs_review_not_fail(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15g_report = _write_phase15g_report(root)
            manifest_dir = root / "downloaded_manifests"
            _write_manifest_pair(manifest_dir, "weekend_news_briefing")
            _write_manifest_pair(
                manifest_dir,
                "weekly_strategy_report",
                scheduled_status="failed",
                scheduled_errors=[
                    {
                        "category": "scheduled_job_error",
                        "message": (
                            "LLM analysis generation failed: "
                            "RESOURCE_EXHAUSTED quota exceeded; Too many requests."
                        ),
                    }
                ],
            )

            report = generate_phase15h_first_window_verification_report(
                phase15g_report_path=phase15g_report,
                manifest_dir=manifest_dir,
                output_dir=root / "phase15h",
                strict_after_window=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["provider_limit_blocked_count"], 1)
        weekly = _job_result(report, "weekly_strategy_report")
        self.assertEqual(weekly["status"], "NEEDS_REVIEW")
        self.assertIn("provider_limit_blocked", _issue_codes(weekly))
        self.assertEqual(
            weekly["provider_limit_categories"],
            ["quota_exhausted", "rate_limited"],
        )

    def test_llm_budget_failed_manifest_is_needs_review_not_fail(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15g_report = _write_phase15g_report(root)
            manifest_dir = root / "downloaded_manifests"
            _write_manifest_pair(manifest_dir, "weekend_news_briefing")
            _write_manifest_pair(
                manifest_dir,
                "weekly_strategy_report",
                scheduled_status="failed",
                scheduled_errors=[
                    {
                        "category": "scheduled_job_error",
                        "message": "LLM run call budget exceeded: attempted=2, limit=2; llm_budget_exceeded",
                    }
                ],
            )

            report = generate_phase15h_first_window_verification_report(
                phase15g_report_path=phase15g_report,
                manifest_dir=manifest_dir,
                output_dir=root / "phase15h",
                strict_after_window=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["provider_limit_blocked_count"], 1)
        weekly = _job_result(report, "weekly_strategy_report")
        self.assertEqual(weekly["status"], "NEEDS_REVIEW")
        self.assertIn("provider_limit_blocked", _issue_codes(weekly))
        self.assertEqual(weekly["provider_limit_categories"], ["llm_budget_exceeded"])

    def test_network_error_failed_manifest_is_needs_review_not_fail(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15g_report = _write_phase15g_report(root)
            manifest_dir = root / "downloaded_manifests"
            _write_manifest_pair(manifest_dir, "weekend_news_briefing")
            _write_manifest_pair(
                manifest_dir,
                "weekly_strategy_report",
                scheduled_status="failed",
                scheduled_errors=[
                    {
                        "category": "scheduled_job_error",
                        "message": (
                            "LLM request failed with network_error "
                            "(IncompleteRead): IncompleteRead(0 bytes read, 126 more expected)"
                        ),
                    }
                ],
            )

            report = generate_phase15h_first_window_verification_report(
                phase15g_report_path=phase15g_report,
                manifest_dir=manifest_dir,
                output_dir=root / "phase15h",
                strict_after_window=True,
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["provider_limit_blocked_count"], 1)
        weekly = _job_result(report, "weekly_strategy_report")
        self.assertEqual(weekly["status"], "NEEDS_REVIEW")
        self.assertIn("provider_limit_blocked", _issue_codes(weekly))
        self.assertEqual(weekly["provider_limit_categories"], ["network_error"])

    def test_after_hours_do_not_send_skipped_manifest_is_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15g_report = root / "phase15g.json"
            write_json_file(
                phase15g_report,
                {
                    "schema_version": "phase15g_first_window_monitoring_plan.v1",
                    "date_kst": "2026-06-14",
                    "due_jobs": [
                        {
                            "briefing_type": "after_hours_briefing",
                            "send_time_kst": "20:30",
                        }
                    ],
                },
            )
            manifest_dir = root / "downloaded_manifests"
            _write_manifest_pair(
                manifest_dir,
                "after_hours_briefing",
                scheduled_status="skipped",
                send_status="skipped",
                dispatch_decision="do_not_send",
            )

            report = generate_phase15h_first_window_verification_report(
                phase15g_report_path=phase15g_report,
                manifest_dir=manifest_dir,
                output_dir=root / "phase15h",
                strict_after_window=True,
            )

        result = _job_result(report, "after_hours_briefing")
        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(_issue_codes(result), set())

    def test_selects_latest_namespace_pair_by_completion_time(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15g_report = _write_phase15g_report(root)
            manifest_dir = root / "downloaded_manifests"
            _write_manifest_pair(
                manifest_dir,
                "weekend_news_briefing",
                scheduled_status="failed",
                namespace="2026-06-14/weekend_news_briefing/zz-old",
                completed_at_utc="2026-06-14T07:31:00Z",
                file_suffix="zz-old",
            )
            _write_manifest_pair(
                manifest_dir,
                "weekend_news_briefing",
                namespace="2026-06-14/weekend_news_briefing/aa-new",
                completed_at_utc="2026-06-14T07:35:00Z",
                file_suffix="aa-new",
            )
            _write_manifest_pair(manifest_dir, "weekly_strategy_report")

            report = generate_phase15h_first_window_verification_report(
                phase15g_report_path=phase15g_report,
                manifest_dir=manifest_dir,
                output_dir=root / "phase15h",
            )

        weekend = _job_result(report, "weekend_news_briefing")
        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(weekend["status"], "PASS")
        self.assertEqual(
            weekend["manifest_namespace"],
            "2026-06-14/weekend_news_briefing/aa-new",
        )
        self.assertIn("aa-new", weekend["scheduled_manifest_path"])
        self.assertIn("aa-new", weekend["durable_manifest_path"])

    def test_phase15h_cli_reports_verification_summary(self) -> None:
        fake_report = {
            "artifacts": {
                "report_json": "outputs/phase15h_first_window_verification/2026-06-14/phase15h_first_window_verification_report.json",
            },
            "summary": {
                "overall_status": "PASS",
                "job_count": 2,
                "status_counts": {"PASS": 2, "NEEDS_REVIEW": 0, "FAIL": 0},
                "telegram_api_call_performed_count": 0,
                "missing_scheduled_manifest_count": 0,
                "missing_durable_manifest_count": 0,
                "provider_limit_blocked_count": 0,
            },
            "strict_after_window": False,
        }

        with patch(
            "market_briefing.cli_handlers_phase15e_l.generate_phase15h_first_window_verification_report",
            return_value=fake_report,
        ):
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(["phase15h-first-window-verification"])

        self.assertEqual(code, 0)
        self.assertIn("phase15h_first_window_verification_report.json", stdout.getvalue())
        self.assertIn("overall_status: PASS", stdout.getvalue())
        self.assertIn("telegram_api_call_performed_count: 0", stdout.getvalue())
        self.assertIn("provider_limit_blocked_count: 0", stdout.getvalue())
        self.assertIn("strict_after_window: False", stdout.getvalue())


def _write_phase15g_report(root: Path) -> Path:
    path = root / "phase15g.json"
    write_json_file(
        path,
        {
            "schema_version": "phase15g_first_window_monitoring_plan.v1",
            "date_kst": "2026-06-14",
            "due_jobs": [
                {
                    "briefing_type": "weekend_news_briefing",
                    "send_time_kst": "07:40",
                },
                {
                    "briefing_type": "weekly_strategy_report",
                    "send_time_kst": "20:00",
                },
            ],
        },
    )
    return path


def _write_manifest_pair(
    manifest_dir: Path,
    briefing_type: str,
    *,
    scheduled_status: str = "completed",
    durable_status: str = "completed",
    telegram_mode: str = "dry_run",
    api_call_performed: bool = False,
    namespace: str | None = None,
    completed_at_utc: str = "2026-06-14T07:35:00Z",
    file_suffix: str = "execution",
    scheduled_errors: list[dict[str, str]] | None = None,
    send_status: str = "ready",
    dispatch_decision: str = "ready_to_send",
) -> None:
    manifest_dir.mkdir(parents=True, exist_ok=True)
    safe = briefing_type.replace("_", "-")
    resolved_namespace = namespace or f"2026-06-14/{briefing_type}/execution"
    write_json_file(
        manifest_dir / f"{safe}-{file_suffix}-scheduled_job_run_manifest.json",
        {
            "schema_version": "scheduled_briefing_job_run.v1",
            "briefing_type": briefing_type,
            "date_kst": "2026-06-14",
            "as_of_kst": "2026-06-14 07:30",
            "started_at_utc": "2026-06-14T07:30:00Z",
            "completed_at_utc": completed_at_utc,
            "telegram_mode": telegram_mode,
            "status": scheduled_status,
            "durable_output_namespace": resolved_namespace,
            "steps": [
                {
                    "name": "send_telegram",
                    "status": send_status,
                    "dispatch_decision": dispatch_decision,
                    "api_call_performed": api_call_performed,
                }
            ],
            "errors": scheduled_errors or [],
        },
    )
    write_json_file(
        manifest_dir / f"{safe}-{file_suffix}-durable_output_manifest.json",
        {
            "schema_version": "durable_output_manifest.v1",
            "briefing_type": briefing_type,
            "date_kst": "2026-06-14",
            "as_of_kst": "2026-06-14 07:30",
            "namespace": resolved_namespace,
            "store": "gcs",
            "status": durable_status,
            "file_count": 2,
            "files": [],
            "errors": [],
        },
    )


def _job_result(report: dict, briefing_type: str) -> dict:
    return next(
        result for result in report["job_results"] if result["briefing_type"] == briefing_type
    )


def _issue_codes(result: dict) -> set[str]:
    return {issue["category"] for issue in result["issues"]}
