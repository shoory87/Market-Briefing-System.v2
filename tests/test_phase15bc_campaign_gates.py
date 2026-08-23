from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any, Callable
import unittest
from unittest.mock import patch

import market_briefing.phase15bc_campaign as campaign
from market_briefing.phase15bb_closeout import Phase15BBCloseoutError
from market_briefing.phase10_sample_dry_run import PHASE10_BRIEFING_TYPES
from tests.phase15bc_fakes import (
    provider_report,
    telegram_report,
    write_closeout_report,
    write_inputs,
)


class Phase15BCCampaignGateTests(unittest.TestCase):
    def test_executable_batch_requires_phase15bb_closeout_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-07-20"
            write_inputs(input_dir)
            with (
                patch.object(campaign, "generate_phase11_live_llm_dry_run_report") as provider,
                patch.object(campaign, "generate_phase13_telegram_dry_run_report") as telegram,
            ):
                with self.assertRaises(Phase15BBCloseoutError):
                    campaign.generate_phase15bc_campaign_report(
                        project_root=Path.cwd(),
                        input_dir=input_dir,
                        output_dir=temp / "phase15bc",
                        runtime=SimpleNamespace(),
                        routing=SimpleNamespace(),
                        phase10_report_path=None,
                        phase15bb_closeout_report_path=None,
                        batch="batch-1",
                    )

        provider.assert_not_called()
        telegram.assert_not_called()

    def test_any_telegram_api_attempt_forces_completed_campaign_to_fail(self) -> None:
        def unsafe_telegram(**kwargs: Any) -> dict[str, Any]:
            report = telegram_report(tuple(kwargs["briefing_types"]))
            report["results"][0]["api_call_performed"] = True
            return report

        report = self._run(_provider, unsafe_telegram)

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertEqual(report["summary"]["telegram_api_call_performed_count"], 3)

    def test_score_below_threshold_requires_review_even_when_child_reports_pass(self) -> None:
        def low_score_provider(**kwargs: Any) -> dict[str, Any]:
            report = provider_report(tuple(kwargs["briefing_types"]))
            report["results"][0]["quality_score"] = 84
            return report

        report = self._run(low_score_provider, _telegram)

        self.assertEqual(report["summary"]["overall_status"], "NEEDS_REVIEW")
        self.assertEqual(report["summary"]["status_counts"]["NEEDS_REVIEW"], 3)

    def test_safety_artifact_and_manifest_hard_gates_force_fail(self) -> None:
        def gated_provider(**kwargs: Any) -> dict[str, Any]:
            briefing_types = tuple(kwargs["briefing_types"])
            report = provider_report(briefing_types)
            first = report["results"][0]
            if briefing_types[0] == "morning_briefing":
                first["final_safety_issue_codes"] = ["final_text_unsupported_numbers"]
                report["results"][1]["analyst_review_score"] = None
            if briefing_types[0] == "afternoon_briefing":
                first["required_artifacts"] = {}
            return report

        def gated_telegram(**kwargs: Any) -> dict[str, Any]:
            briefing_types = tuple(kwargs["briefing_types"])
            report = telegram_report(briefing_types)
            if briefing_types[0] == "afternoon_intraday_briefing":
                report["results"][0]["manifest_schema_valid"] = False
            return report

        report = self._run(gated_provider, gated_telegram)

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertEqual(report["summary"]["status_counts"]["FAIL"], 4)

    def test_missing_briefing_result_forces_coverage_failure(self) -> None:
        def incomplete_provider(**kwargs: Any) -> dict[str, Any]:
            report = provider_report(tuple(kwargs["briefing_types"]))
            if tuple(kwargs["briefing_types"])[0] == "afternoon_briefing":
                report["results"].pop()
            return report

        report = self._run(incomplete_provider, _telegram)

        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertFalse(report["summary"]["coverage_complete"])
        self.assertEqual(report["briefing_count"], 8)
        self.assertEqual(
            set(report["summary"]["missing_briefing_types"]),
            set(PHASE10_BRIEFING_TYPES) - set(report["briefing_types"]),
        )

    def _run(
        self,
        provider: Callable[..., dict[str, Any]],
        telegram: Callable[..., dict[str, Any]],
    ) -> dict[str, Any]:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-06-07"
            write_inputs(input_dir)
            closeout_path = temp / "phase15bb_closeout_report.json"
            write_closeout_report(closeout_path)
            with (
                patch.object(campaign, "generate_phase11_live_llm_dry_run_report", provider),
                patch.object(campaign, "generate_phase13_telegram_dry_run_report", telegram),
            ):
                return campaign.generate_phase15bc_campaign_report(
                    project_root=Path.cwd(),
                    input_dir=input_dir,
                    output_dir=temp / "phase15bc",
                    runtime=SimpleNamespace(),
                    routing=SimpleNamespace(),
                    phase10_report_path=None,
                    phase15bb_closeout_report_path=closeout_path,
                    batch="all",
                )


def _provider(**kwargs: Any) -> dict[str, Any]:
    return provider_report(tuple(kwargs["briefing_types"]))


def _telegram(**kwargs: Any) -> dict[str, Any]:
    return telegram_report(tuple(kwargs["briefing_types"]))


if __name__ == "__main__":
    unittest.main()
