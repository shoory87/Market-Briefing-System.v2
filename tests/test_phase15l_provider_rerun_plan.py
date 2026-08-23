from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from market_briefing.cli import main
from market_briefing.jsonio import load_json_file
from market_briefing.phase15l_provider_rerun_plan import (
    generate_phase15l_provider_rerun_plan,
)


class Phase15LProviderRerunPlanTests(unittest.TestCase):
    def test_generates_ordered_provider_limit_rerun_plan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15h_report = _write_phase15_reports(root)

            report = generate_phase15l_provider_rerun_plan(
                phase15h_report_path=phase15h_report,
                output_dir=root / "phase15l",
                project_id="marketsignalnote-v2",
                region="asia-northeast3",
            )

            self.assertEqual(report["summary"]["provider_blocked_count"], 3)
            self.assertEqual(report["summary"]["rerun_job_count"], 3)
            self.assertEqual(report["summary"]["recommended_first_job"], "after_hours_briefing")
            self.assertFalse(report["telegram_api_execution"])
            self.assertFalse(report["gcp_execution"])

            jobs = report["rerun_jobs"]
            self.assertEqual([job["briefing_type"] for job in jobs][0], "after_hours_briefing")
            self.assertEqual(jobs[0]["rerun_group"], "github_primary_after_hours_smoke")
            self.assertIn("gcloud run jobs execute market-briefing-after-hours-briefing", jobs[0]["command"])
            self.assertEqual(jobs[1]["rerun_group"], "gemini_primary_after_quota_reset")
            self.assertFalse(jobs[1]["ready_to_run_now"])

            saved = load_json_file(
                root
                / "phase15l"
                / "2026-06-17"
                / "phase15l_provider_rerun_plan.json"
            )
            self.assertEqual(saved["schema_version"], "phase15l_provider_rerun_plan.v1")
            script = (
                root
                / "phase15l"
                / "2026-06-17"
                / "gcloud_13_provider_limit_aware_rerun.dry_run.ps1"
            ).read_text(encoding="utf-8")
            self.assertIn("Review each command before execution", script)
            self.assertIn("# gcloud run jobs execute", script)

    def test_phase15l_cli_reports_artifact_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            phase15h_report = _write_phase15_reports(root)
            output_dir = root / "phase15l"
            code = main(
                [
                    "phase15l-provider-rerun-plan",
                    "--phase15h-report",
                    str(phase15h_report),
                    "--output-dir",
                    str(output_dir),
                    "--project-id",
                    "marketsignalnote-v2",
                    "--region",
                    "asia-northeast3",
                    "--env-file",
                    ".env.missing",
                ]
            )

            self.assertEqual(code, 0)
            self.assertTrue(
                (
                    output_dir
                    / "2026-06-17"
                    / "phase15l_provider_rerun_plan.json"
                ).exists()
            )


def _write_phase15_reports(root: Path) -> Path:
    phase15g = root / "phase15g.json"
    phase15g.write_text(
        json.dumps(
            {
                "schema_version": "phase15g_first_window_monitoring_plan.v1",
                "date_kst": "2026-06-17",
                "due_jobs": [
                    {
                        "briefing_type": "afternoon_briefing",
                        "cloud_run_job_name": "market-briefing-afternoon-briefing",
                    },
                    {
                        "briefing_type": "afternoon_intraday_briefing",
                        "cloud_run_job_name": "market-briefing-afternoon-intraday-briefing",
                    },
                    {
                        "briefing_type": "after_hours_briefing",
                        "cloud_run_job_name": "market-briefing-after-hours-briefing",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    phase15h = root / "phase15h.json"
    phase15h.write_text(
        json.dumps(
            {
                "schema_version": "phase15h_first_window_verification.v1",
                "date_kst": "2026-06-17",
                "phase15g_report": str(phase15g),
                "summary": {"overall_status": "NEEDS_REVIEW"},
                "job_results": [
                    {
                        "briefing_type": "afternoon_briefing",
                        "status": "NEEDS_REVIEW",
                        "provider_limit_categories": ["quota_exhausted", "rate_limited"],
                    },
                    {
                        "briefing_type": "afternoon_intraday_briefing",
                        "status": "NEEDS_REVIEW",
                        "provider_limit_categories": ["quota_exhausted"],
                    },
                    {
                        "briefing_type": "after_hours_briefing",
                        "status": "NEEDS_REVIEW",
                        "provider_limit_categories": ["quota_exhausted"],
                    },
                    {
                        "briefing_type": "closing_briefing",
                        "status": "PASS",
                        "provider_limit_categories": [],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    return phase15h
