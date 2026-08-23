from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.cli import main
from market_briefing.json_types import JsonObject


class LiveVerificationCliTests(unittest.TestCase):
    def test_phase15ad_cli_forwards_strict_canary_verification(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = _phase15ad_report(Path(temp_dir))
            with patch(
                "market_briefing.cli_handlers_phase15aa_ad."
                "generate_phase15ad_live_canary_verification_report",
                return_value=report,
            ) as generate:
                code = main(
                    [
                        "phase15ad-live-canary-verification",
                        "--phase15ad-report",
                        "plan.json",
                        "--manifest-dir",
                        "manifests",
                        "--strict-after-canary",
                    ]
                )

        self.assertEqual(code, 0)
        self.assertTrue(generate.call_args.kwargs["strict_after_canary"])
        self.assertEqual(
            generate.call_args.kwargs["phase15ad_report_path"].name,
            "plan.json",
        )

    def test_phase15ae_cli_forwards_strict_rollout_verification(self) -> None:
        with TemporaryDirectory() as temp_dir:
            report = _phase15ae_report(Path(temp_dir))
            with patch(
                "market_briefing.cli_handlers_phase15ae."
                "generate_phase15ae_limited_live_rollout_verification_report",
                return_value=report,
            ) as generate:
                code = main(
                    [
                        "phase15ae-limited-live-rollout-verification",
                        "--phase15ae-report",
                        "plan.json",
                        "--manifest-dir",
                        "manifests",
                        "--strict-after-rollout",
                    ]
                )

        self.assertEqual(code, 0)
        self.assertTrue(generate.call_args.kwargs["strict_after_rollout"])
        self.assertEqual(
            generate.call_args.kwargs["phase15ae_report_path"].name,
            "plan.json",
        )


def _phase15ad_report(output_dir: Path) -> JsonObject:
    return {
        "artifacts": {"report_json": str(output_dir / "phase15ad.json")},
        "summary": {
            "overall_status": "PASS",
            "target_briefing_type": "morning_intraday_briefing",
            "telegram_api_call_performed_count": 1,
            "live_send_confirmed": True,
            "sent_attempt_count": 1,
            "broad_live_telegram_closed": True,
        },
        "telegram_api_execution": False,
    }


def _phase15ae_report(output_dir: Path) -> JsonObject:
    return {
        "artifacts": {"report_json": str(output_dir / "phase15ae.json")},
        "summary": {
            "overall_status": "PASS",
            "target_count": 3,
            "target_pass_count": 3,
            "telegram_api_call_performed_count": 3,
            "live_send_confirmed_count": 3,
            "non_target_live_send_count": 0,
            "broad_live_telegram_closed": True,
        },
        "telegram_api_execution": False,
    }


if __name__ == "__main__":
    unittest.main()
