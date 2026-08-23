from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict
import unittest

from market_briefing.jsonio import load_json_file, write_json_file


BRIEFING_TYPES = (
    "morning_briefing",
    "morning_intraday_briefing",
    "afternoon_briefing",
    "afternoon_intraday_briefing",
    "closing_briefing",
    "weekend_news_briefing",
    "weekly_strategy_report",
    "monthly_strategy_report",
    "after_hours_briefing",
)


class RuntimeJobSnapshot(TypedDict):
    briefing_type: str
    llm_mode: str
    llm_run_call_budget: int
    llm_max_retries: int
    telegram_mode: str
    collector_mode: str
    due_only: bool


class RuntimeSnapshot(TypedDict):
    schema_version: str
    date_kst: str
    project_id: str
    region: str
    closing_scheduler_state: str
    temporary_run_developer_binding_present: bool
    gcp_mutation_performed: bool
    telegram_api_execution: bool
    jobs: list[RuntimeJobSnapshot]


class Phase15BBCloseoutTests(unittest.TestCase):
    def test_plan_generates_read_only_runtime_snapshot_script(self) -> None:
        # Given
        from market_briefing.phase15bb_closeout import generate_phase15bb_closeout_plan

        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir)

            # When
            report = generate_phase15bb_closeout_plan(
                date_kst="2026-07-21",
                output_dir=output_dir,
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
            )
            report_dir = output_dir / "2026-07-21"
            script = (
                report_dir / "gcloud_15bb_closeout_snapshot.dry_run.ps1"
            ).read_text(encoding="utf-8")
            wrapper = (
                report_dir / "phase15bb_closeout_verify.dry_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            self.assertEqual(report["status"], "READY_FOR_READ_ONLY_SNAPSHOT")
            self.assertFalse(report["gcp_mutation_performed"])
            self.assertFalse(report["telegram_api_execution"])
            self.assertEqual(report["job_count"], 9)
            self.assertIn("scheduler jobs describe", script)
            self.assertIn("run jobs get-iam-policy", script)
            self.assertEqual(script.count("run jobs describe"), 1)
            for briefing_type in BRIEFING_TYPES:
                self.assertIn(briefing_type, script)
            for forbidden in (
                "run jobs update",
                "run jobs execute",
                "scheduler jobs pause",
                "scheduler jobs resume",
                "scheduler jobs update",
                "TELEGRAM_MODE=live",
            ):
                self.assertNotIn(forbidden, script)
            self.assertIn("System.Text.UTF8Encoding($false)", script)
            self.assertIn("llm_max_retries", script)
            self.assertNotIn(
                "Set-Content -LiteralPath $SnapshotPath -Encoding utf8",
                script,
            )
            self.assertIn("gcloud_15bb_closeout_snapshot.dry_run.ps1", wrapper)
            self.assertIn("phase15bb_closeout verify", wrapper)
            self.assertIn("phase15ba_scheduled_closing_verification_report.json", wrapper)
            self.assertLess(
                wrapper.index("gcloud_15bb_closeout_snapshot.dry_run.ps1"),
                wrapper.index("phase15bb_closeout verify"),
            )

    def test_verification_wrapper_sets_project_working_directory(self) -> None:
        # Given
        from market_briefing.phase15bb_closeout import generate_phase15bb_closeout_plan

        with TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "outputs" / "phase15bb"

            # When
            generate_phase15bb_closeout_plan(
                date_kst="2026-07-21",
                output_dir=output_dir,
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
            )
            wrapper = (
                output_dir / "2026-07-21" / "phase15bb_closeout_verify.dry_run.ps1"
            ).read_text(encoding="utf-8")

            # Then
            expected_root = Path(__file__).resolve().parent.parent
            self.assertIn(f"$ProjectRoot = '{expected_root}'", wrapper)
            self.assertIn("Set-Location -LiteralPath $ProjectRoot", wrapper)

    def test_verification_passes_only_with_strict_and_restored_runtime_evidence(self) -> None:
        # Given
        from market_briefing.phase15bb_closeout import (
            generate_phase15bb_closeout_report,
        )

        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            strict_path = root / "strict.json"
            snapshot_path = root / "snapshot.json"
            _write_strict_report(strict_path)
            _write_runtime_snapshot(snapshot_path)

            # When
            report = generate_phase15bb_closeout_report(
                strict_report_path=strict_path,
                runtime_snapshot_path=snapshot_path,
                output_dir=root / "reports",
            )

            # Then
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["issue_codes"], [])
            self.assertEqual(report["safe_job_count"], 9)
            self.assertFalse(report["gcp_mutation_performed"])
            self.assertFalse(report["telegram_api_execution"])
            saved = load_json_file(
                root
                / "reports"
                / "2026-07-21"
                / "phase15bb_closeout_report.json"
            )
            self.assertEqual(saved["status"], "PASS")

    def test_module_cli_generates_plan_without_gcp_execution(self) -> None:
        # Given
        from market_briefing.phase15bb_closeout import main

        with TemporaryDirectory() as temp_dir:
            argv = [
                "plan",
                "--date-kst",
                "2026-07-21",
                "--output-dir",
                temp_dir,
                "--project-id",
                "marketsignalnote-v2",
            ]

            # When
            with redirect_stdout(StringIO()) as stdout:
                code = main(argv)

            # Then
            self.assertEqual(code, 0)
            self.assertIn("READY_FOR_READ_ONLY_SNAPSHOT", stdout.getvalue())
            self.assertIn("gcp_mutation_performed: False", stdout.getvalue())


def _write_strict_report(path: Path, *, strict_after_window: bool = True) -> None:
    write_json_file(
        path,
        {
            "schema_version": "phase15ba_scheduled_closing_verification.v1",
            "phase": "phase15ba_scheduled_closing_verification",
            "date_kst": "2026-07-21",
            "strict_after_window": strict_after_window,
            "summary": {
                "overall_status": "PASS",
                "telegram_api_call_performed": False,
            },
            "issue_codes": [],
            "gcp_execution": False,
            "telegram_api_execution": False,
        },
    )


def _write_runtime_snapshot(path: Path) -> None:
    write_json_file(path, _runtime_snapshot())


def _runtime_snapshot() -> RuntimeSnapshot:
    return {
        "schema_version": "phase15bb_runtime_state_snapshot.v1",
        "date_kst": "2026-07-21",
        "project_id": "marketsignalnote-v2",
        "region": "asia-northeast3",
        "closing_scheduler_state": "ENABLED",
        "temporary_run_developer_binding_present": False,
        "gcp_mutation_performed": False,
        "telegram_api_execution": False,
        "jobs": [
            {
                "briefing_type": briefing_type,
                "llm_mode": "sample",
                "llm_run_call_budget": 2,
                "llm_max_retries": 0,
                "telegram_mode": "dry_run",
                "collector_mode": "live",
                "due_only": True,
            }
            for briefing_type in BRIEFING_TYPES
        ],
    }


if __name__ == "__main__":
    unittest.main()
