from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from market_briefing.cli import main
from market_briefing.jsonio import load_json_file
from market_briefing.phase15aa_live_approval_checklist import (
    generate_phase15aa_live_approval_checklist,
)


class Phase15AALiveApprovalChecklistTests(unittest.TestCase):
    def test_generates_operator_approval_required_report(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            sample_run_dir = _write_sample_no_network_run(root / "sample")
            phase15h_reports = [
                _write_phase15h_report(root / "afternoon_h.json", "afternoon_briefing"),
                _write_phase15h_report(root / "closing_h.json", "closing_briefing"),
                _write_phase15h_report(
                    root / "afternoon_intraday_h.json",
                    "afternoon_intraday_briefing",
                ),
            ]
            phase15i_reports = [
                _write_phase15i_report(root / "afternoon_i.json"),
                _write_phase15i_report(root / "closing_i.json"),
                _write_phase15i_report(root / "afternoon_intraday_i.json"),
            ]

            report = generate_phase15aa_live_approval_checklist(
                phase15h_report_paths=phase15h_reports,
                phase15i_report_paths=phase15i_reports,
                sample_run_dir=sample_run_dir,
                output_dir=root / "phase15aa",
                date_kst="2026-06-18",
            )

            summary = report["summary"]
            self.assertEqual(summary["overall_status"], "NEEDS_OPERATOR_APPROVAL")
            self.assertTrue(summary["evidence_ready"])
            self.assertTrue(summary["operator_approval_required"])
            self.assertFalse(summary["live_transition_allowed_by_this_report"])
            self.assertFalse(report["telegram_api_execution"])
            self.assertTrue(
                (root / "phase15aa" / "2026-06-18" / "phase15aa_live_approval_checklist.json").exists()
            )
            script = (
                root
                / "phase15aa"
                / "2026-06-18"
                / "gcloud_14_broad_live_precheck.dry_run.ps1"
            ).read_text(encoding="utf-8")
            self.assertIn("does not change Cloud Run or Telegram state", script)

    def test_cli_writes_report_paths(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            sample_run_dir = _write_sample_no_network_run(root / "sample")
            phase15h_reports = [
                _write_phase15h_report(root / "afternoon_h.json", "afternoon_briefing"),
                _write_phase15h_report(root / "closing_h.json", "closing_briefing"),
                _write_phase15h_report(
                    root / "afternoon_intraday_h.json",
                    "afternoon_intraday_briefing",
                ),
            ]
            phase15i_reports = [
                _write_phase15i_report(root / "afternoon_i.json"),
                _write_phase15i_report(root / "closing_i.json"),
                _write_phase15i_report(root / "afternoon_intraday_i.json"),
            ]
            output_dir = root / "phase15aa"

            code = main(
                [
                    "phase15aa-live-approval-checklist",
                    "--phase15h-reports",
                    ",".join(str(path) for path in phase15h_reports),
                    "--phase15i-reports",
                    ",".join(str(path) for path in phase15i_reports),
                    "--sample-run-dir",
                    str(sample_run_dir),
                    "--output-dir",
                    str(output_dir),
                    "--date-kst",
                    "2026-06-18",
                ]
            )

            self.assertEqual(code, 0)
            saved = load_json_file(
                output_dir / "2026-06-18" / "phase15aa_live_approval_checklist.json"
            )
            self.assertEqual(saved["summary"]["overall_status"], "NEEDS_OPERATOR_APPROVAL")


def _write_phase15h_report(path: Path, briefing_type: str) -> Path:
    path.write_text(
        json.dumps(
            {
                "schema_version": "phase15h_first_window_verification.v1",
                "date_kst": "2026-06-18",
                "summary": {
                    "overall_status": "PASS",
                    "telegram_api_call_performed_count": 0,
                    "provider_limit_blocked_count": 0,
                },
                "job_results": [
                    {
                        "briefing_type": briefing_type,
                        "status": "PASS",
                        "api_call_performed": False,
                        "provider_limit_categories": [],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


def _write_phase15i_report(path: Path) -> Path:
    path.write_text(
        json.dumps(
            {
                "schema_version": "phase15i_pre_live_security_gate.v1",
                "date_kst": "2026-06-18",
                "summary": {
                    "overall_status": "PASS",
                    "secret_finding_count": 0,
                    "broad_live_ready": True,
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


def _write_sample_no_network_run(root: Path) -> Path:
    briefing_types = (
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
    for briefing_type in briefing_types:
        run_dir = root / briefing_type
        run_dir.mkdir(parents=True, exist_ok=True)
        scheduled_status = "skipped" if briefing_type == "after_hours_briefing" else "completed"
        dispatch_decision = "do_not_send" if briefing_type == "after_hours_briefing" else "ready_to_send"
        (run_dir / "scheduled_job_run_manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": "scheduled_briefing_job_run.v1",
                    "briefing_type": briefing_type,
                    "status": scheduled_status,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (run_dir / "telegram_send_manifest.json").write_text(
            json.dumps(
                {
                    "schema_version": "telegram_send_manifest.v1",
                    "briefing_type": briefing_type,
                    "dispatch_decision": dispatch_decision,
                    "api_call_performed": False,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    return root


if __name__ == "__main__":
    unittest.main()
