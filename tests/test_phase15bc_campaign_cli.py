from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

from market_briefing.cli import main


class Phase15BCCampaignCliTests(unittest.TestCase):
    def test_cli_rejects_unbounded_zero_call_budget(self) -> None:
        with patch(
            "market_briefing.cli_handlers_phase15_campaign.generate_phase15bc_campaign_report",
        ) as generator:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "phase15bc-nine-briefing-campaign",
                        "--llm-run-call-budget",
                        "0",
                    ]
                )

        self.assertEqual(code, 2)
        generator.assert_not_called()

    def test_cli_rejects_negative_inter_briefing_delay(self) -> None:
        with patch(
            "market_briefing.cli_handlers_phase15_campaign.generate_phase15bc_campaign_report",
        ) as generator:
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "phase15bc-nine-briefing-campaign",
                        "--inter-briefing-delay-seconds",
                        "-1",
                    ]
                )

        self.assertEqual(code, 2)
        generator.assert_not_called()

    def test_cli_passes_batch_and_retry_override_to_campaign(self) -> None:
        fake_report = {
            "briefing_count": 3,
            "report_dir": "outputs/phase15bc_nine_briefing_campaign/2026-06-07",
            "completed_batch_ids": ["batch-2"],
            "summary": {
                "overall_status": "IN_PROGRESS",
                "status_counts": {"PASS": 3, "NEEDS_REVIEW": 0, "FAIL": 0},
                "telegram_api_call_performed_count": 0,
            },
        }
        with patch(
            "market_briefing.cli_handlers_phase15_campaign.generate_phase15bc_campaign_report",
            create=True,
            return_value=fake_report,
        ) as generator:
            with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()):
                code = main(
                    [
                        "phase15bc-nine-briefing-campaign",
                        "--batch",
                        "batch-2",
                        "--llm-max-retries",
                        "0",
                        "--inter-briefing-delay-seconds",
                        "7",
                        "--retry-failed-only",
                        "--phase15bb-closeout-report",
                        "closeout.json",
                    ]
                )

        self.assertEqual(code, 0)
        self.assertEqual(generator.call_args.kwargs["batch"], "batch-2")
        self.assertEqual(generator.call_args.kwargs["runtime"].llm_max_retries, 0)
        self.assertEqual(generator.call_args.kwargs["runtime"].llm_run_call_budget, 6)
        self.assertEqual(generator.call_args.kwargs["inter_briefing_delay_seconds"], 7)
        self.assertTrue(generator.call_args.kwargs["retry_failed_only"])
        self.assertEqual(
            generator.call_args.kwargs["phase15bb_closeout_report_path"].name,
            "closeout.json",
        )
        self.assertIn("overall_status: IN_PROGRESS", stdout.getvalue())

    def test_aggregate_cli_does_not_load_env_or_provider_routing(self) -> None:
        # Given
        fake_report = {
            "briefing_count": 9,
            "report_dir": "outputs/phase15bc_nine_briefing_campaign/2026-07-20",
            "completed_batch_ids": ["batch-1", "batch-2", "batch-3"],
            "summary": {
                "overall_status": "PASS",
                "status_counts": {"PASS": 9, "NEEDS_REVIEW": 0, "FAIL": 0},
                "telegram_api_call_performed_count": 0,
            },
        }
        with (
            patch(
                "market_briefing.cli_handlers_phase15_campaign.RuntimeConfig.load"
            ) as load_runtime,
            patch(
                "market_briefing.cli_handlers_phase15_campaign.load_model_routing"
            ) as load_routing,
            patch(
                "market_briefing.cli_handlers_phase15_campaign.generate_phase15bc_campaign_report",
                return_value=fake_report,
            ) as generator,
        ):
            # When
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                code = main(
                    [
                        "phase15bc-nine-briefing-campaign",
                        "--batch",
                        "aggregate",
                    ]
                )

        # Then
        self.assertEqual(code, 0)
        load_runtime.assert_not_called()
        load_routing.assert_not_called()
        self.assertIsNone(generator.call_args.kwargs["runtime"])
        self.assertIsNone(generator.call_args.kwargs["routing"])


if __name__ == "__main__":
    unittest.main()
