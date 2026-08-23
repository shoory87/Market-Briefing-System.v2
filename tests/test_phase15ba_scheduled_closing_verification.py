from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module, util
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.jsonio import write_json_file
from market_briefing.cli import main


MODULE_NAME = "market_briefing.phase15ba_verification"


class Phase15BAScheduledClosingVerificationTests(unittest.TestCase):
    def _module(self):
        spec = util.find_spec(MODULE_NAME)
        self.assertIsNotNone(spec, "Phase 15BA verifier module is required")
        return import_module(MODULE_NAME)

    def test_passes_one_scheduled_live_llm_dry_run(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            plan_path = _write_plan(root)
            manifest_dir = root / "manifests"
            _write_window_artifacts(manifest_dir)

            # When
            report = module.generate_phase15ba_verification_report(
                module.Phase15BAVerificationRequest(
                    plan_path=plan_path,
                    manifest_dir=manifest_dir,
                    output_dir=root / "reports",
                    strict_after_window=True,
                )
            )

            # Then
            self.assertEqual(report["summary"]["overall_status"], "PASS")
            self.assertEqual(report["summary"]["quality_score"], 98)
            self.assertEqual(report["summary"]["professional_quality_score"], 98)
            self.assertEqual(report["summary"]["analyst_review_score"], 98)
            self.assertEqual(report["summary"]["llm_call_count"], 5)
            self.assertEqual(report["summary"]["llm_error_count"], 1)
            self.assertFalse(report["summary"]["telegram_api_call_performed"])
            self.assertTrue(report["strict_after_window"])
            self.assertTrue(
                (
                    root
                    / "reports"
                    / "2026-07-20"
                    / "phase15ba_scheduled_closing_verification_report.json"
                ).is_file()
            )

    def test_fails_if_telegram_api_was_called(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            plan_path = _write_plan(root)
            manifest_dir = root / "manifests"
            namespace = _write_window_artifacts(manifest_dir)
            telegram_path = namespace / "telegram_send_manifest.json"
            telegram = module.load_json_file(telegram_path)
            telegram["api_call_performed"] = True
            telegram["live_send_confirmed"] = True
            write_json_file(telegram_path, telegram)

            # When
            report = module.generate_phase15ba_verification_report(
                module.Phase15BAVerificationRequest(
                    plan_path=plan_path,
                    manifest_dir=manifest_dir,
                    output_dir=root / "reports",
                    strict_after_window=True,
                )
            )

            # Then
            self.assertEqual(report["summary"]["overall_status"], "FAIL")
            self.assertIn("telegram_api_call_performed", report["issue_codes"])

    def test_rejects_stale_manual_execution_namespace(self) -> None:
        # Given
        module = self._module()
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            plan_path = _write_plan(root)
            manifest_dir = root / "manifests"
            _write_window_artifacts(
                manifest_dir,
                started_at_utc="2026-07-20T13:30:00Z",
            )

            # When
            report = module.generate_phase15ba_verification_report(
                module.Phase15BAVerificationRequest(
                    plan_path=plan_path,
                    manifest_dir=manifest_dir,
                    output_dir=root / "reports",
                    strict_after_window=True,
                )
            )

            # Then
            self.assertEqual(report["summary"]["overall_status"], "FAIL")
            self.assertIn("scheduled_namespace_missing", report["issue_codes"])

    def test_verification_cli_reports_pass(self) -> None:
        # Given
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            plan_path = _write_plan(root)
            manifest_dir = root / "manifests"
            _write_window_artifacts(manifest_dir)

            # When
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                try:
                    code = main(
                        [
                            "phase15ba-scheduled-closing-verification",
                            "--phase15ba-report",
                            str(plan_path),
                            "--manifest-dir",
                            str(manifest_dir),
                            "--output-dir",
                            str(root / "reports"),
                            "--strict-after-window",
                        ]
                    )
                except SystemExit as exc:
                    code = int(exc.code)

            # Then
            self.assertEqual(code, 0)
            self.assertIn("overall_status: PASS", stdout.getvalue())
            self.assertIn("telegram_api_call_performed: False", stdout.getvalue())


def _write_plan(root: Path) -> Path:
    path = root / "phase15ba_scheduled_closing_plan.json"
    write_json_file(
        path,
        {
            "schema_version": "phase15ba_scheduled_closing_plan.v1",
            "date_kst": "2026-07-20",
            "target": {
                "briefing_type": "closing_briefing",
                "llm_run_call_budget": 6,
                "telegram_mode": "dry_run",
            },
        },
    )
    return path


def _write_window_artifacts(
    root: Path,
    *,
    started_at_utc: str = "2026-07-20T07:20:05Z",
) -> Path:
    namespace = root / "closing_briefing" / "market-briefing-closing-briefing-window"
    namespace.mkdir(parents=True, exist_ok=True)
    write_json_file(
        namespace / "scheduled_job_run_manifest.json",
        {
            "briefing_type": "closing_briefing",
            "date_kst": "2026-07-20",
            "started_at_utc": started_at_utc,
            "llm_mode": "live",
            "llm_run_call_budget": 6,
            "telegram_mode": "dry_run",
            "schedule_due": True,
            "status": "completed",
            "errors": [],
        },
    )
    write_json_file(
        namespace / "quality_review.json",
        {
            "quality_score": 98,
            "professional_quality": {"score": 98, "issue_codes": []},
            "delivery_decision": "send",
            "block_issues": [],
            "warn_issues": [],
        },
    )
    write_json_file(
        namespace / "analyst_review.json",
        {"professional_quality_score": 98, "passed": True, "issue_codes": []},
    )
    write_json_file(
        namespace / "final_briefing.json",
        {"max_parts": 4, "parts": ["part 1", "part 2"]},
    )
    write_json_file(
        namespace / "llm_trace.json",
        {
            "calls": [
                {"status": "success"},
                {"status": "success"},
                {"status": "success"},
                {"status": "error", "error_category": "network_error"},
                {"status": "success"},
            ]
        },
    )
    write_json_file(
        namespace / "telegram_send_manifest.json",
        {
            "send_mode": "dry_run",
            "dispatch_status": "ready",
            "api_call_performed": False,
            "live_send_confirmed": False,
            "attempts": [],
        },
    )
    write_json_file(
        namespace / "durable_output_manifest.json",
        {"status": "completed", "file_count": 36, "errors": []},
    )
    return namespace


if __name__ == "__main__":
    unittest.main()
