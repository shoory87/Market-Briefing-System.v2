from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.cli import main
from market_briefing.jsonio import load_json_file, write_json_file
from market_briefing.phase15ag_provider_capacity_decision import (
    generate_phase15ag_provider_capacity_decision,
)


class Phase15AGProviderCapacityDecisionTests(unittest.TestCase):
    def test_generates_next_limited_rollout_decision_without_execution(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            morning_h, morning_i = _write_pass_pair(root, "morning_intraday_briefing", 94, 94)
            afternoon_h, afternoon_i = _write_pass_pair(root, "afternoon_briefing", 94, 98)
            output_dir = root / "phase15ag"

            report = generate_phase15ag_provider_capacity_decision(
                date_kst="2026-06-29",
                morning_phase15h_report_path=morning_h,
                morning_phase15i_report_path=morning_i,
                afternoon_phase15h_report_path=afternoon_h,
                afternoon_phase15i_report_path=afternoon_i,
                output_dir=output_dir,
            )
            saved = load_json_file(
                output_dir / "2026-06-29" / "phase15ag_provider_capacity_decision.json"
            )
            markdown = (
                output_dir / "2026-06-29" / "phase15ag_provider_capacity_decision.md"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["summary"]["overall_status"], "READY_FOR_LIMITED_LIVE_PLAN")
        self.assertTrue(report["summary"]["evidence_ready"])
        self.assertFalse(report["gcp_execution"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertFalse(report["decision"]["broad_live_allowed_by_this_report"])
        self.assertEqual(
            report["decision"]["next_allowed_step"],
            "generate_guarded_limited_live_rollout_plan",
        )
        self.assertEqual(report["timeout_policy"]["target_llm_timeout_seconds"], 120)
        self.assertEqual(report["timeout_policy"]["restore_llm_timeout_seconds"], 60)
        self.assertEqual(report["summary"]["pass_evidence_count"], 2)
        self.assertEqual(saved["schema_version"], "phase15ag_provider_capacity_decision.v1")
        self.assertIn("Broad scheduled Telegram live remains closed", markdown)
        self.assertIn("LLM_TIMEOUT_SECONDS=120", markdown)

    def test_failed_phase15h_keeps_decision_in_review(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            morning_h, morning_i = _write_pass_pair(root, "morning_intraday_briefing", 94, 94)
            afternoon_h, afternoon_i = _write_pass_pair(root, "afternoon_briefing", 94, 98)
            data = load_json_file(afternoon_h)
            data["summary"]["overall_status"] = "FAIL"
            write_json_file(afternoon_h, data)

            report = generate_phase15ag_provider_capacity_decision(
                date_kst="2026-06-29",
                morning_phase15h_report_path=morning_h,
                morning_phase15i_report_path=morning_i,
                afternoon_phase15h_report_path=afternoon_h,
                afternoon_phase15i_report_path=afternoon_i,
                output_dir=root / "phase15ag",
            )

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertFalse(report["summary"]["evidence_ready"])
        self.assertEqual(report["decision"]["next_allowed_step"], "repair_evidence_before_rollout")

    def test_cli_writes_decision_report_without_execution(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            morning_h, morning_i = _write_pass_pair(root, "morning_intraday_briefing", 94, 94)
            afternoon_h, afternoon_i = _write_pass_pair(root, "afternoon_briefing", 94, 98)
            output_dir = root / "phase15ag"
            stdout = StringIO()

            with redirect_stdout(stdout):
                code = main(
                    [
                        "phase15ag-provider-capacity-decision",
                        "--date-kst",
                        "2026-06-29",
                        "--morning-phase15h-report",
                        str(morning_h),
                        "--morning-phase15i-report",
                        str(morning_i),
                        "--afternoon-phase15h-report",
                        str(afternoon_h),
                        "--afternoon-phase15i-report",
                        str(afternoon_i),
                        "--output-dir",
                        str(output_dir),
                    ]
                )
            output = stdout.getvalue()
            saved = load_json_file(
                output_dir / "2026-06-29" / "phase15ag_provider_capacity_decision.json"
            )

        self.assertEqual(code, 0)
        self.assertIn("phase15ag_report_json:", output)
        self.assertIn("telegram_api_execution: False", output)
        self.assertFalse(saved["gcp_execution"])
        self.assertFalse(saved["telegram_api_execution"])


def _write_pass_pair(
    root: Path,
    briefing_type: str,
    quality_score: int,
    professional_quality_score: int,
) -> tuple[Path, Path]:
    phase15h = root / f"{briefing_type}_phase15h.json"
    phase15i = root / f"{briefing_type}_phase15i.json"
    write_json_file(
        phase15h,
        {
            "schema_version": "phase15h_first_window_verification.v1",
            "date_kst": "2026-06-29",
            "summary": {
                "overall_status": "PASS",
                "telegram_api_call_performed_count": 0,
                "provider_limit_blocked_count": 0,
            },
            "job_results": [
                {
                    "briefing_type": briefing_type,
                    "status": "PASS",
                    "scheduled_status": "completed",
                    "telegram_mode": "dry_run",
                    "api_call_performed": False,
                    "issues": [],
                }
            ],
            "scores": {
                "quality_score": quality_score,
                "professional_quality_score": professional_quality_score,
            },
        },
    )
    write_json_file(
        phase15i,
        {
            "schema_version": "phase15i_pre_live_security_gate.v1",
            "date_kst": "2026-06-29",
            "summary": {
                "overall_status": "PASS",
                "secret_finding_count": 0,
                "broad_live_ready": True,
            },
        },
    )
    return phase15h, phase15i
