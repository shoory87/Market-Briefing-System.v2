from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypeAlias
import unittest

from market_briefing.market_calendar import MarketCalendar
from market_briefing.phase15bd_closeout import (
    Phase15BDCloseoutPlanRequest,
    Phase15BDCloseoutVerifyRequest,
    generate_phase15bd_closeout_plan,
    verify_phase15bd_closeout,
)


JsonValue: TypeAlias = (
    str | int | bool | None | list["JsonValue"] | dict[str, "JsonValue"]
)
CORE_3 = (
    "morning_intraday_briefing",
    "afternoon_briefing",
    "closing_briefing",
)
ALL_9 = (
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


class Phase15BDCloseoutTests(unittest.TestCase):
    def test_plan_generates_read_only_snapshot_and_not_run_report(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            report = generate_phase15bd_closeout_plan(
                Phase15BDCloseoutPlanRequest(
                    date_kst="2026-07-29",
                    project_id="marketsignalnote-v2",
                    region="asia-northeast3",
                    output_dir=root,
                )
            )
            report_dir = root / "2026-07-29"
            saved = _read_json(report_dir / "phase15bd_rollout_report.json")
            script = (
                report_dir / "gcloud_15bd_runtime_snapshot.dry_run.ps1"
            ).read_text(encoding="utf-8")

        self.assertEqual(report["status"], "NOT_RUN")
        self.assertEqual(saved["status"], "NOT_RUN")
        self.assertFalse(saved["gcp_mutation_performed"])
        self.assertFalse(saved["telegram_api_execution"])
        self.assertIn("phase15bd_runtime_state_snapshot.v1", script)
        self.assertIn("gcloud run jobs describe", script)
        self.assertIn("gcloud scheduler jobs describe", script)
        self.assertIn("gcloud run jobs get-iam-policy", script)
        self.assertNotIn("gcloud run jobs update", script)
        self.assertNotIn("add-iam-policy-binding", script)
        self.assertNotIn("remove-iam-policy-binding", script)
        self.assertNotIn("gcloud scheduler jobs pause", script)
        self.assertNotIn("gcloud scheduler jobs resume", script)

    def test_verify_passes_only_with_three_safe_business_days_and_restore(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            daily_paths = tuple(
                _write_json(root / f"day-{index}.json", _daily_report(date_kst))
                for index, date_kst in enumerate(
                    ("2026-07-27", "2026-07-28", "2026-07-29"),
                    start=1,
                )
            )
            snapshot_path = _write_json(
                root / "snapshot.json",
                _runtime_snapshot("2026-07-29"),
            )

            report = verify_phase15bd_closeout(
                Phase15BDCloseoutVerifyRequest(
                    date_kst="2026-07-29",
                    daily_report_paths=daily_paths,
                    runtime_snapshot_path=snapshot_path,
                    market_calendar=_calendar(),
                    output_dir=root / "reports",
                )
            )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["business_day_count"], 3)
        self.assertEqual(report["target_live_send_count"], 9)
        self.assertEqual(report["issue_codes"], [])
        self.assertFalse(report["gcp_mutation_performed"])
        self.assertFalse(report["telegram_api_execution"])

    def test_verify_fails_on_duplicate_day_or_unsafe_runtime_state(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            third_day = _daily_report("2026-07-29")
            third_day["network_execution"] = True
            daily_paths = (
                _write_json(root / "day-1.json", _daily_report("2026-07-27")),
                _write_json(root / "day-2.json", _daily_report("2026-07-27")),
                _write_json(root / "day-3.json", third_day),
            )
            snapshot = _runtime_snapshot("2026-07-29")
            jobs = snapshot["jobs"]
            assert isinstance(jobs, list)
            first_job = jobs[0]
            assert isinstance(first_job, dict)
            first_job["telegram_mode"] = "live"
            schedulers = snapshot["schedulers"]
            assert isinstance(schedulers, list)
            first_scheduler = schedulers[0]
            assert isinstance(first_scheduler, dict)
            first_scheduler["state"] = "PAUSED"
            snapshot_path = _write_json(root / "snapshot.json", snapshot)

            report = verify_phase15bd_closeout(
                Phase15BDCloseoutVerifyRequest(
                    date_kst="2026-07-29",
                    daily_report_paths=daily_paths,
                    runtime_snapshot_path=snapshot_path,
                    market_calendar=_calendar(),
                    output_dir=root / "reports",
                )
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("daily_dates_not_unique", report["issue_codes"])
        self.assertIn("daily_verification_not_pass", report["issue_codes"])
        self.assertIn("runtime_job_not_safe", report["issue_codes"])
        self.assertIn("scheduler_not_enabled", report["issue_codes"])


def _daily_report(date_kst: str) -> dict[str, JsonValue]:
    return {
        "schema_version": "phase15ae_limited_live_rollout_verification.v1",
        "date_kst": date_kst,
        "strict_after_rollout": True,
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": {
            "overall_status": "PASS",
            "target_count": 3,
            "target_pass_count": 3,
            "telegram_api_call_performed_count": 3,
            "live_send_confirmed_count": 3,
            "non_target_live_send_count": 0,
            "broad_live_telegram_closed": True,
            "verification_calls_telegram_api": False,
        },
        "target_results": [
            {
                "briefing_type": briefing_type,
                "status": "PASS",
                "scheduled_status": "completed",
                "durable_output_status": "completed",
                "telegram_send_mode": "live",
                "telegram_dispatch_status": "sent",
                "telegram_api_call_performed": True,
                "live_send_confirmed": True,
            }
            for briefing_type in CORE_3
        ],
    }


def _runtime_snapshot(date_kst: str) -> dict[str, JsonValue]:
    return {
        "schema_version": "phase15bd_runtime_state_snapshot.v1",
        "date_kst": date_kst,
        "project_id": "marketsignalnote-v2",
        "region": "asia-northeast3",
        "temporary_run_developer_binding_count": 0,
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
            for briefing_type in ALL_9
        ],
        "schedulers": [
            {"briefing_type": briefing_type, "state": "ENABLED"}
            for briefing_type in ALL_9
        ],
    }


def _calendar() -> MarketCalendar:
    return MarketCalendar(
        {
            "schema_version": "market_calendar.v1",
            "timezone": "Asia/Seoul",
            "market": "KRX",
            "weekend_days": [5, 6],
            "holidays": [],
        }
    )


def _write_json(path: Path, payload: dict[str, JsonValue]) -> Path:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def _read_json(path: Path) -> dict[str, JsonValue]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


if __name__ == "__main__":
    unittest.main()
