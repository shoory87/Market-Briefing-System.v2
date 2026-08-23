from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.cli import main
from market_briefing.jsonio import load_json_file, write_json_file
from market_briefing.phase10_sample_dry_run import PHASE10_BRIEFING_TYPES


class Phase15BDControlledRolloutTests(unittest.TestCase):
    def test_ready_evidence_produces_operator_approval_plan_without_live_calls(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            closeout, campaign, security = _write_evidence(root)
            output_dir = root / "phase15bd"

            code, stdout = _run_cli(
                date_kst="2026-07-23",
                closeout=closeout,
                campaign=campaign,
                security=security,
                output_dir=output_dir,
            )
            report = load_json_file(
                output_dir
                / "2026-07-23"
                / "phase15bd_controlled_production_rollout_plan.json"
            )

        self.assertEqual(code, 0)
        self.assertIn("overall_status: READY_FOR_OPERATOR_APPROVAL", stdout)
        self.assertEqual(report["summary"]["overall_status"], "READY_FOR_OPERATOR_APPROVAL")
        self.assertTrue(report["operator_approval_policy"]["operator_approval_required"])
        self.assertFalse(report["operator_approval_policy"]["approved_by_this_report"])
        self.assertFalse(report["gcp_execution"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertEqual(report["monitoring_policy"]["business_days"], 3)
        self.assertEqual(
            report["target_briefing_types"],
            [
                "morning_intraday_briefing",
                "afternoon_briefing",
                "closing_briefing",
            ],
        )

    def test_incomplete_campaign_keeps_operator_rollout_closed(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            closeout, campaign, security = _write_evidence(
                root,
                campaign_status="IN_PROGRESS",
            )
            output_dir = root / "phase15bd"

            code, _ = _run_cli(
                date_kst="2026-07-23",
                closeout=closeout,
                campaign=campaign,
                security=security,
                output_dir=output_dir,
            )
            report = load_json_file(
                output_dir
                / "2026-07-23"
                / "phase15bd_controlled_production_rollout_plan.json"
            )

        self.assertEqual(code, 0)
        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertFalse(report["summary"]["evidence_ready"])
        self.assertIn("phase15bc_campaign_not_pass", _issue_codes(report))

    def test_stale_security_evidence_keeps_operator_rollout_closed(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            closeout, campaign, security = _write_evidence(
                root,
                security_date="2026-07-19",
            )
            output_dir = root / "phase15bd"

            code, _ = _run_cli(
                date_kst="2026-07-23",
                closeout=closeout,
                campaign=campaign,
                security=security,
                output_dir=output_dir,
            )
            report = load_json_file(
                output_dir
                / "2026-07-23"
                / "phase15bd_controlled_production_rollout_plan.json"
            )

        self.assertEqual(code, 0)
        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertIn("stale_pre_live_security_evidence", _issue_codes(report))

    def test_invalid_rollout_date_fails_without_writing_artifacts(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            closeout, campaign, security = _write_evidence(root)
            output_dir = root / "phase15bd"

            code, _ = _run_cli(
                date_kst="20260723",
                closeout=closeout,
                campaign=campaign,
                security=security,
                output_dir=output_dir,
            )

        self.assertEqual(code, 2)
        self.assertFalse(output_dir.exists())


def _run_cli(
    *,
    date_kst: str,
    closeout: Path,
    campaign: Path,
    security: Path,
    output_dir: Path,
) -> tuple[int, str]:
    with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
        code = main(
            [
                "phase15bd-controlled-production-rollout-plan",
                "--date-kst",
                date_kst,
                "--phase15bb-closeout-report",
                str(closeout),
                "--phase15bc-report",
                str(campaign),
                "--phase15i-report",
                str(security),
                "--output-dir",
                str(output_dir),
            ]
        )
    return code, stdout.getvalue()


def _write_evidence(
    root: Path,
    *,
    campaign_status: str = "PASS",
    security_date: str = "2026-07-22",
) -> tuple[Path, Path, Path]:
    closeout = root / "phase15bb_closeout_report.json"
    closeout_payload = {
        "schema_version": "phase15bb_closeout_report.v1",
        "phase": "phase15bb_closeout",
        "date_kst": "2026-07-22",
        "status": "PASS",
        "issue_codes": [],
        "safe_job_count": 9,
        "gcp_mutation_performed": False,
        "telegram_api_execution": False,
    }
    write_json_file(
        closeout,
        closeout_payload,
    )
    campaign = root / "phase15bc_nine_briefing_campaign_report.json"
    campaign_pass = campaign_status == "PASS"
    results = [
        {
            "briefing_type": briefing_type,
            "status": "PASS",
            "required_artifacts_complete": True,
            "final_safety_issue_codes": [],
            "telegram_manifest_schema_valid": True,
            "telegram_api_call_performed": False,
        }
        for briefing_type in PHASE10_BRIEFING_TYPES
    ]
    write_json_file(
        campaign,
        {
            "schema_version": "phase15bc_nine_briefing_campaign.v1",
            "phase": "phase15bc_nine_briefing_campaign",
            "date_kst": "2026-07-20",
            "briefing_count": 9 if campaign_pass else 0,
            "completed_batch_ids": ["batch-1", "batch-2", "batch-3"] if campaign_pass else [],
            "briefing_types": list(PHASE10_BRIEFING_TYPES) if campaign_pass else [],
            "summary": {
                "overall_status": campaign_status,
                "status_counts": {
                    "PASS": 9 if campaign_pass else 0,
                    "NEEDS_REVIEW": 0,
                    "FAIL": 0,
                },
                "coverage_complete": campaign_pass,
                "required_artifacts_complete_count": 9 if campaign_pass else 0,
                "final_safety_failure_count": 0,
                "telegram_schema_failure_count": 0,
                "telegram_api_call_performed_count": 0,
            },
            "results": results if campaign_pass else [],
            "phase15bb_closeout": closeout_payload,
        },
    )
    security = root / "phase15i_pre_live_security_gate_report.json"
    write_json_file(
        security,
        {
            "schema_version": "phase15i_pre_live_security_gate.v1",
            "phase": "phase15i_pre_live_security_gate",
            "date_kst": security_date,
            "summary": {
                "overall_status": "PASS",
                "secret_finding_count": 0,
                "broad_live_ready": True,
            },
            "gcp_execution": False,
            "telegram_api_execution": False,
        },
    )
    return closeout, campaign, security


def _issue_codes(report: dict) -> set[str]:
    return {
        str(issue["code"])
        for check in report["checks"]
        for issue in check["issues"]
    }


if __name__ == "__main__":
    unittest.main()
