from __future__ import annotations

from copy import deepcopy
from datetime import date
import unittest

from market_briefing.dashboard_models import DashboardStatus, parse_dashboard_run


def _artifacts() -> dict[str, object]:
    return {
        "scheduled_job_run_manifest.json": {
            "briefing_type": "closing_briefing",
            "date_kst": "2026-07-21",
            "as_of_kst": "2026-07-21 16:10",
            "status": "completed",
            "completed_at_utc": "2026-07-21T14:08:44Z",
        },
        "quality_review.json": {
            "quality_score": 98,
            "professional_quality": {"score": 98, "issue_codes": []},
            "status": "auto_send_possible",
            "delivery_decision": "send",
            "block_issues": [],
            "warn_issues": [],
        },
        "analyst_review.json": {
            "professional_quality_score": 98,
            "issue_codes": [],
            "passed": True,
        },
        "telegram_send_manifest.json": {
            "dispatch_decision": "ready_to_send",
            "dispatch_status": "ready",
            "api_call_performed": False,
            "live_send_confirmed": False,
        },
        "durable_output_manifest.json": {
            "status": "completed",
            "file_count": 36,
        },
    }


class DashboardModelTests(unittest.TestCase):
    def test_parse_run_returns_normal_safe_summary_when_all_gates_pass(self) -> None:
        artifacts = _artifacts()

        run = parse_dashboard_run("market-briefing-closing-briefing-pk2mx", artifacts)

        self.assertEqual(run.status, DashboardStatus.NORMAL)
        self.assertEqual(run.date_kst, date(2026, 7, 21))
        self.assertEqual(run.quality_score, 98)
        self.assertEqual(run.professional_score, 98)
        self.assertEqual(run.analyst_score, 98)
        self.assertFalse(run.telegram_api_call_performed)
        self.assertEqual(run.issue_codes, ())

    def test_parse_run_returns_failed_when_quality_has_block_issue(self) -> None:
        artifacts = deepcopy(_artifacts())
        quality = artifacts["quality_review.json"]
        assert isinstance(quality, dict)
        quality["quality_score"] = 75
        quality["block_issues"] = ["unsupported_liquidity_direction"]
        quality["delivery_decision"] = "repair_then_send"

        run = parse_dashboard_run("failed-run", artifacts)

        self.assertEqual(run.status, DashboardStatus.FAILED)
        self.assertEqual(run.issue_codes, ("unsupported_liquidity_direction",))

    def test_parse_run_extracts_code_from_structured_quality_issue(self) -> None:
        artifacts = _artifacts()
        quality = artifacts["quality_review.json"]
        assert isinstance(quality, dict)
        quality["block_issues"] = [
            {
                "code": "unsupported_liquidity_direction",
                "message": "internal detail must not cross the dashboard boundary",
                "path": "final_briefing.parts",
                "severity": "BLOCK",
            }
        ]

        run = parse_dashboard_run("structured-issue-run", artifacts)

        self.assertEqual(run.status, DashboardStatus.FAILED)
        self.assertEqual(run.issue_codes, ("unsupported_liquidity_direction",))
        self.assertNotIn("internal detail", run.model_dump_json())

    def test_parse_run_returns_review_when_optional_artifact_is_missing(self) -> None:
        artifacts = _artifacts()
        del artifacts["analyst_review.json"]

        run = parse_dashboard_run("partial-run", artifacts)

        self.assertEqual(run.status, DashboardStatus.REVIEW)
        self.assertIn("missing_analyst_review", run.issue_codes)

    def test_parse_run_ignores_secret_like_unknown_fields(self) -> None:
        artifacts = _artifacts()
        scheduled = artifacts["scheduled_job_run_manifest.json"]
        assert isinstance(scheduled, dict)
        scheduled["api_key"] = "must-not-cross-boundary"

        run = parse_dashboard_run("safe-run", artifacts)

        self.assertNotIn("api_key", run.model_dump())
        self.assertNotIn("must-not-cross-boundary", run.model_dump_json())


if __name__ == "__main__":
    unittest.main()
