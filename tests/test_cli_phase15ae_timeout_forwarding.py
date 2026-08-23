from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from market_briefing.cli import main


class Phase15AETimeoutForwardingTests(unittest.TestCase):
    def test_cli_forwards_target_and_restore_timeouts(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "phase15ae_limited_live_rollout_plan.json"
            report = {
                "artifacts": {"report_json": str(report_path)},
                "summary": {
                    "overall_status": "PASS",
                    "evidence_ready": True,
                    "target_job_count": 3,
                    "target_briefing_types": [
                        "morning_intraday_briefing",
                        "afternoon_briefing",
                        "closing_briefing",
                    ],
                    "estimated_max_provider_calls": 24,
                    "operator_approval_required": True,
                    "broad_live_telegram_closed": True,
                },
                "telegram_api_execution": False,
            }
            with (
                patch(
                    "market_briefing.cli_handlers_phase15ae.RuntimeConfig.load",
                    return_value=MagicMock(),
                ),
                patch(
                    "market_briefing.cli_handlers_phase15ae.load_automation_schedule",
                    return_value=MagicMock(),
                ),
                patch(
                    "market_briefing.cli_handlers_phase15ae.load_market_calendar",
                    return_value=MagicMock(),
                ),
                patch(
                    "market_briefing.cli_handlers_phase15ae."
                    "generate_phase15ae_limited_live_rollout_plan",
                    return_value=report,
                ) as generate,
            ):
                code = main(
                    [
                        "phase15ae-limited-live-rollout-plan",
                        "--date-kst",
                        "2026-07-22",
                        "--llm-timeout-seconds",
                        "17",
                        "--restore-llm-timeout-seconds",
                        "23",
                    ]
                )

        self.assertEqual(code, 0)
        self.assertEqual(generate.call_args.kwargs["llm_timeout_seconds"], 17)
        self.assertEqual(
            generate.call_args.kwargs["restore_llm_timeout_seconds"],
            23,
        )


if __name__ == "__main__":
    unittest.main()
