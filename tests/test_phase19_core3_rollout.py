from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from market_briefing.jsonio import write_json_file
from market_briefing.phase19_core3_rollout import (
    Phase19Core3RolloutError,
    Phase19DayRequest,
    generate_phase19_day_plan,
)


class Phase19Core3RolloutTests(unittest.TestCase):
    def test_ready_plan_generates_exact_date_core3_only_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            phase15bd = _phase15bd_plan(root, status="READY_FOR_OPERATOR_APPROVAL")

            report = generate_phase19_day_plan(
                Phase19DayRequest(
                    date_kst="2026-07-27",
                    phase15bd_plan_path=phase15bd,
                    calendar_path=Path("configs/market_calendar.example.json"),
                    output_dir=root / "phase19",
                    project_id="marketsignalnote-v2",
                    region="asia-northeast3",
                    artifact_bucket="marketsignalnote-v2-briefing-artifacts",
                )
            )
            report_dir = root / "phase19" / "2026-07-27"
            arm = _read(report_dir, "gcloud_19_arm_day.operator_run.ps1")
            precheck = _read(
                report_dir,
                "gcloud_19_precheck.dry_run.ps1",
            )
            restore = _read(
                report_dir,
                "gcloud_19_restore_safe.operator_run.ps1",
            )

        self.assertEqual(report["status"], "READY_TO_ARM")
        self.assertFalse(report["gcp_mutation_performed"])
        self.assertFalse(report["telegram_api_execution"])
        self.assertIn("[switch]$ConfirmCore3Day", arm)
        self.assertIn("40 10 27 7 *", arm)
        self.assertIn("30 12 27 7 *", arm)
        self.assertIn("20 16 27 7 *", arm)
        self.assertIn("TELEGRAM_MODE=live", arm)
        self.assertIn("LLM_RUN_CALL_BUDGET=10", arm)
        self.assertIn("--confirm-live-send", arm)
        self.assertIn("--args", arm)
        self.assertIn("TELEGRAM_MODE=dry_run", restore)
        self.assertIn("LLM_RUN_CALL_BUDGET=2", restore)
        self.assertIn("--args", restore)
        self.assertNotIn("--confirm-live-send", restore)
        for job_name in (
            "market-briefing-morning-briefing",
            "market-briefing-morning-intraday-briefing",
            "market-briefing-afternoon-briefing",
            "market-briefing-afternoon-intraday-briefing",
            "market-briefing-closing-briefing",
            "market-briefing-weekend-news-briefing",
            "market-briefing-weekly-strategy-report",
            "market-briefing-monthly-strategy-report",
            "market-briefing-after-hours-briefing",
        ):
            self.assertIn(job_name, restore)
        self.assertIn("$JobsJson = gcloud run jobs list", precheck)
        self.assertIn("$Jobs = $JobsJson | ConvertFrom-Json", precheck)
        self.assertIn(
            "$Item.PSObject.Properties.Name -contains 'value'",
            precheck,
        )
        self.assertNotIn("$Jobs = @(gcloud", precheck)
        self.assertNotIn("add-iam-policy-binding", arm)
        self.assertNotIn("secrets versions access", arm)
        self.assertNotIn("tasks create", arm)
        self.assertNotIn("market-briefing-morning-briefing", arm)
        self.assertNotIn("market-briefing-after-hours-briefing", arm)

    def test_non_business_day_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            phase15bd = _phase15bd_plan(root, status="READY_FOR_OPERATOR_APPROVAL")

            with self.assertRaises(Phase19Core3RolloutError):
                generate_phase19_day_plan(
                    Phase19DayRequest(
                        date_kst="2026-07-26",
                        phase15bd_plan_path=phase15bd,
                        calendar_path=Path(
                            "configs/market_calendar.example.json"
                        ),
                        output_dir=root / "phase19",
                        project_id="marketsignalnote-v2",
                        region="asia-northeast3",
                        artifact_bucket=(
                            "marketsignalnote-v2-briefing-artifacts"
                        ),
                    )
                )

    def test_unready_phase15bd_plan_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            phase15bd = _phase15bd_plan(root, status="NEEDS_REVIEW")

            with self.assertRaises(Phase19Core3RolloutError):
                generate_phase19_day_plan(
                    Phase19DayRequest(
                        date_kst="2026-07-27",
                        phase15bd_plan_path=phase15bd,
                        calendar_path=Path(
                            "configs/market_calendar.example.json"
                        ),
                        output_dir=root / "phase19",
                        project_id="marketsignalnote-v2",
                        region="asia-northeast3",
                        artifact_bucket=(
                            "marketsignalnote-v2-briefing-artifacts"
                        ),
                    )
                )


def _phase15bd_plan(root: Path, *, status: str) -> Path:
    path = root / "phase15bd.json"
    write_json_file(
        path,
        {
            "schema_version": (
                "phase15bd_controlled_production_rollout_plan.v1"
            ),
            "date_kst": "2026-07-27",
            "summary": {
                "overall_status": status,
                "evidence_ready": status == "READY_FOR_OPERATOR_APPROVAL",
            },
            "target_briefing_types": [
                "morning_intraday_briefing",
                "afternoon_briefing",
                "closing_briefing",
            ],
        },
    )
    return path


def _read(root: Path, filename: str) -> str:
    return (root / filename).read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
