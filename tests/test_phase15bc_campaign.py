from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import patch

import market_briefing.phase15bc_campaign as campaign
from market_briefing.errors import MarketBriefingError
from market_briefing.phase15bb_closeout import Phase15BBCloseoutError
from market_briefing.phase15bc_retry import (
    failed_briefing_types,
    merge_child_reports,
)
from market_briefing.phase10_sample_dry_run import PHASE10_BRIEFING_TYPES
from tests.phase15bc_fakes import (
    PHASE15BC_BATCH_1,
    provider_report,
    telegram_report,
    write_closeout_report,
    write_inputs,
)


class Phase15BCCampaignTests(unittest.TestCase):
    def test_retry_merge_recalculates_complete_telegram_summary(self) -> None:
        previous = telegram_report(PHASE15BC_BATCH_1)
        latest = telegram_report(("morning_briefing",))

        merged = merge_child_reports(
            previous,
            latest,
            PHASE15BC_BATCH_1,
            telegram=True,
        )

        self.assertEqual(merged["summary"]["success_count"], 3)
        self.assertEqual(merged["summary"]["failure_count"], 0)
        self.assertEqual(
            merged["summary"]["dispatch_decision_counts"],
            {"ready_to_send": 2, "do_not_send": 1},
        )
        self.assertEqual(merged["summary"]["api_call_performed_count"], 0)

    def test_retry_failed_only_includes_needs_review_results(self) -> None:
        configured = (
            "morning_briefing",
            "afternoon_briefing",
            "closing_briefing",
        )
        report = {
            "results": [
                {"briefing_type": "morning_briefing", "status": "PASS"},
                {"briefing_type": "afternoon_briefing", "status": "NEEDS_REVIEW"},
                {"briefing_type": "closing_briefing", "status": "FAIL"},
            ]
        }

        self.assertEqual(
            failed_briefing_types(report, configured),
            ("afternoon_briefing", "closing_briefing"),
        )

    def test_failed_input_preflight_blocks_all_provider_and_telegram_calls(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-07-20"
            write_inputs(input_dir)
            (input_dir / "closing_briefing" / "briefing_input.json").write_text(
                "{invalid",
                encoding="utf-8",
            )
            with (
                patch.object(campaign, "generate_phase11_live_llm_dry_run_report") as provider,
                patch.object(campaign, "generate_phase13_telegram_dry_run_report") as telegram,
            ):
                report = _run_campaign(input_dir, temp / "phase15bc", "all")

        provider.assert_not_called()
        telegram.assert_not_called()
        self.assertEqual(report["input_preflight"]["status"], "FAIL")
        self.assertEqual(report["summary"]["overall_status"], "FAIL")
        self.assertEqual(report["briefing_count"], 0)

    def test_single_batch_runs_provider_and_telegram_then_reports_in_progress(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-06-07"
            output_dir = temp / "phase15bc"
            write_inputs(input_dir)
            closeout_path = temp / "phase15bb_closeout_report.json"
            write_closeout_report(closeout_path)
            provider_calls: list[tuple[str, ...]] = []
            telegram_calls: list[tuple[str, ...]] = []

            def fake_provider(**kwargs: Any) -> dict[str, Any]:
                briefing_types = tuple(kwargs["briefing_types"])
                provider_calls.append(briefing_types)
                return provider_report(briefing_types)

            def fake_telegram(**kwargs: Any) -> dict[str, Any]:
                briefing_types = tuple(kwargs["briefing_types"])
                telegram_calls.append(briefing_types)
                return telegram_report(briefing_types)

            with (
                patch.object(campaign, "generate_phase11_live_llm_dry_run_report", fake_provider),
                patch.object(campaign, "generate_phase13_telegram_dry_run_report", fake_telegram),
            ):
                report = campaign.generate_phase15bc_campaign_report(
                    project_root=Path.cwd(),
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=SimpleNamespace(),
                    routing=SimpleNamespace(),
                    phase10_report_path=None,
                    phase15bb_closeout_report_path=closeout_path,
                    batch="batch-1",
                )

            saved = json.loads(
                (output_dir / "2026-06-07" / "phase15bc_nine_briefing_campaign_report.json")
                .read_text(encoding="utf-8")
            )

        self.assertEqual(provider_calls, [PHASE15BC_BATCH_1])
        self.assertEqual(telegram_calls, [PHASE15BC_BATCH_1])
        self.assertEqual(report["summary"]["overall_status"], "IN_PROGRESS")
        self.assertEqual(report["completed_batch_ids"], ["batch-1"])
        self.assertEqual(report["briefing_count"], 3)
        self.assertEqual(saved["summary"]["telegram_api_call_performed_count"], 0)

    def test_aggregate_loads_three_saved_batches_into_one_nine_type_report(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-06-07"
            output_dir = temp / "phase15bc"
            write_inputs(input_dir)

            def fake_provider(**kwargs: Any) -> dict[str, Any]:
                return provider_report(tuple(kwargs["briefing_types"]))

            def fake_telegram(**kwargs: Any) -> dict[str, Any]:
                return telegram_report(tuple(kwargs["briefing_types"]))

            with (
                patch.object(campaign, "generate_phase11_live_llm_dry_run_report", fake_provider),
                patch.object(campaign, "generate_phase13_telegram_dry_run_report", fake_telegram),
            ):
                for batch_id in ("batch-1", "batch-2", "batch-3"):
                    _run_campaign(input_dir, output_dir, batch_id)

            with self.assertRaises(Phase15BBCloseoutError):
                campaign.generate_phase15bc_campaign_report(
                    project_root=input_dir.parent,
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=None,
                    routing=None,
                    phase10_report_path=None,
                    phase15bb_closeout_report_path=None,
                    batch="aggregate",
                )

            closeout_path = output_dir.parent / "phase15bb_closeout_report.json"
            report = campaign.generate_phase15bc_campaign_report(
                project_root=input_dir.parent,
                input_dir=input_dir,
                output_dir=output_dir,
                runtime=None,
                routing=None,
                phase10_report_path=None,
                phase15bb_closeout_report_path=closeout_path,
                batch="aggregate",
            )

        self.assertEqual(report["summary"]["overall_status"], "PASS")
        self.assertEqual(report["briefing_count"], 9)
        self.assertEqual(set(report["briefing_types"]), set(PHASE10_BRIEFING_TYPES))
        self.assertEqual(report["completed_batch_ids"], ["batch-1", "batch-2", "batch-3"])
        self.assertEqual(report["summary"]["telegram_api_call_performed_count"], 0)
        self.assertEqual(report["summary"]["llm_limit_summary"], {})
        self.assertTrue(report["summary"]["coverage_complete"])
        self.assertEqual(report["summary"]["required_artifacts_complete_count"], 9)
        self.assertEqual(report["summary"]["phase12_required_count"], 0)
        self.assertEqual(report["summary"]["final_safety_failure_count"], 0)
        self.assertEqual(report["summary"]["telegram_schema_failure_count"], 0)
        self.assertEqual(report["phase15bb_closeout"]["status"], "PASS")
        after_hours = next(
            item for item in report["results"] if item["briefing_type"] == "after_hours_briefing"
        )
        self.assertEqual(after_hours["dispatch_decision"], "do_not_send")

    def test_one_batch_error_is_reported_while_later_batches_continue(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-06-07"
            write_inputs(input_dir)
            provider_calls: list[tuple[str, ...]] = []
            telegram_calls: list[tuple[str, ...]] = []

            def flaky_provider(**kwargs: Any) -> dict[str, Any]:
                briefing_types = tuple(kwargs["briefing_types"])
                provider_calls.append(briefing_types)
                if briefing_types[0] == "afternoon_briefing":
                    raise MarketBriefingError("provider batch failed")
                return provider_report(briefing_types)

            def fake_telegram(**kwargs: Any) -> dict[str, Any]:
                briefing_types = tuple(kwargs["briefing_types"])
                telegram_calls.append(briefing_types)
                return telegram_report(briefing_types)

            with (
                patch.object(campaign, "generate_phase11_live_llm_dry_run_report", flaky_provider),
                patch.object(campaign, "generate_phase13_telegram_dry_run_report", fake_telegram),
            ):
                report = _run_campaign(input_dir, temp / "phase15bc", "all")

        self.assertEqual(len(provider_calls), 3)
        self.assertEqual(len(telegram_calls), 2)
        self.assertEqual(report["briefing_count"], 9)
        self.assertEqual(report["summary"]["status_counts"]["FAIL"], 3)
        failed = [item for item in report["results"] if item["status"] == "FAIL"]
        self.assertTrue(all(item["error_type"] == "MarketBriefingError" for item in failed))

    def test_telegram_dry_run_excludes_provider_failed_type_from_same_batch(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-06-07"
            write_inputs(input_dir)
            telegram_calls: list[tuple[str, ...]] = []

            def partly_failed_provider(**kwargs: Any) -> dict[str, Any]:
                briefing_types = tuple(kwargs["briefing_types"])
                report = provider_report(briefing_types)
                report["results"][1]["status"] = "FAIL"
                report["results"][1]["error_type"] = "provider_error"
                return report

            def fake_telegram(**kwargs: Any) -> dict[str, Any]:
                briefing_types = tuple(kwargs["briefing_types"])
                telegram_calls.append(briefing_types)
                return telegram_report(briefing_types)

            with (
                patch.object(campaign, "generate_phase11_live_llm_dry_run_report", partly_failed_provider),
                patch.object(campaign, "generate_phase13_telegram_dry_run_report", fake_telegram),
            ):
                report = _run_campaign(input_dir, temp / "phase15bc", "batch-1")

        self.assertEqual(
            telegram_calls,
            [("morning_briefing", "after_hours_briefing")],
        )
        failed = next(
            item for item in report["results"] if item["briefing_type"] == "morning_intraday_briefing"
        )
        self.assertEqual(failed["status"], "FAIL")

    def test_rerun_clears_stale_batch_artifacts_before_provider_execution(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-06-07"
            output_dir = temp / "phase15bc"
            write_inputs(input_dir)
            batch_dir = output_dir / "2026-06-07" / "batches" / "batch-1"
            stale_provider = batch_dir / "provider" / "stale-final.json"
            stale_telegram = batch_dir / "telegram" / "stale-send-manifest.json"
            stale_provider.parent.mkdir(parents=True)
            stale_telegram.parent.mkdir(parents=True)
            stale_provider.write_text("{}", encoding="utf-8")
            stale_telegram.write_text("{}", encoding="utf-8")

            def fake_provider(**kwargs: Any) -> dict[str, Any]:
                self.assertFalse(stale_provider.exists())
                self.assertFalse(stale_telegram.exists())
                return provider_report(tuple(kwargs["briefing_types"]))

            with (
                patch.object(campaign, "generate_phase11_live_llm_dry_run_report", fake_provider),
                patch.object(
                    campaign,
                    "generate_phase13_telegram_dry_run_report",
                    lambda **kwargs: telegram_report(tuple(kwargs["briefing_types"])),
                ),
            ):
                _run_campaign(input_dir, output_dir, "batch-1")

        self.assertFalse(stale_provider.exists())
        self.assertFalse(stale_telegram.exists())

    def test_retry_failed_only_preserves_pass_artifacts_and_merges_retried_result(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-06-07"
            output_dir = temp / "phase15bc"
            write_inputs(input_dir)
            closeout_path = temp / "phase15bb_closeout_report.json"
            write_closeout_report(closeout_path)
            batch_dir = output_dir / "2026-06-07" / "batches" / "batch-1"
            previous_provider = provider_report(PHASE15BC_BATCH_1)
            previous_provider["results"][0]["status"] = "FAIL"
            previous_provider["results"][0]["success"] = False
            previous_provider["summary"]["overall_status"] = "FAIL"
            previous_provider["summary"]["status_counts"] = {
                "PASS": 2,
                "NEEDS_REVIEW": 0,
                "FAIL": 1,
            }
            previous_telegram = telegram_report(PHASE15BC_BATCH_1[1:])
            batch_dir.mkdir(parents=True)
            (batch_dir / "provider_report.json").write_text(
                json.dumps(previous_provider, ensure_ascii=False),
                encoding="utf-8",
            )
            (batch_dir / "telegram_report.json").write_text(
                json.dumps(previous_telegram, ensure_ascii=False),
                encoding="utf-8",
            )
            failed_marker = (
                batch_dir
                / "provider"
                / "2026-06-07"
                / "morning_briefing"
                / "stale.json"
            )
            pass_marker = (
                batch_dir
                / "provider"
                / "2026-06-07"
                / "morning_intraday_briefing"
                / "keep.json"
            )
            failed_marker.parent.mkdir(parents=True)
            pass_marker.parent.mkdir(parents=True)
            failed_marker.write_text("{}", encoding="utf-8")
            pass_marker.write_text("{}", encoding="utf-8")
            provider_calls: list[tuple[str, ...]] = []
            telegram_calls: list[tuple[str, ...]] = []

            def fake_provider(**kwargs: Any) -> dict[str, Any]:
                briefing_types = tuple(kwargs["briefing_types"])
                provider_calls.append(briefing_types)
                self.assertFalse(failed_marker.exists())
                self.assertTrue(pass_marker.exists())
                return provider_report(briefing_types)

            def fake_telegram(**kwargs: Any) -> dict[str, Any]:
                briefing_types = tuple(kwargs["briefing_types"])
                telegram_calls.append(briefing_types)
                return telegram_report(briefing_types)

            with (
                patch.object(
                    campaign,
                    "generate_phase11_live_llm_dry_run_report",
                    fake_provider,
                ),
                patch.object(
                    campaign,
                    "generate_phase13_telegram_dry_run_report",
                    fake_telegram,
                ),
            ):
                report = campaign.generate_phase15bc_campaign_report(
                    project_root=Path.cwd(),
                    input_dir=input_dir,
                    output_dir=output_dir,
                    runtime=SimpleNamespace(),
                    routing=SimpleNamespace(),
                    phase10_report_path=None,
                    phase15bb_closeout_report_path=closeout_path,
                    batch="batch-1",
                    retry_failed_only=True,
                )

        self.assertEqual(provider_calls, [("morning_briefing",)])
        self.assertEqual(telegram_calls, [("morning_briefing",)])
        self.assertEqual(report["summary"]["status_counts"]["PASS"], 3)
        self.assertEqual(report["summary"]["status_counts"]["FAIL"], 0)

    def test_telegram_batch_error_preserves_successful_provider_results(self) -> None:
        with TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            input_dir = temp / "inputs" / "2026-06-07"
            write_inputs(input_dir)

            def fake_provider(**kwargs: Any) -> dict[str, Any]:
                return provider_report(tuple(kwargs["briefing_types"]))

            def flaky_telegram(**kwargs: Any) -> dict[str, Any]:
                briefing_types = tuple(kwargs["briefing_types"])
                if briefing_types[0] == "afternoon_briefing":
                    raise MarketBriefingError("telegram dry-run batch failed")
                return telegram_report(briefing_types)

            with (
                patch.object(campaign, "generate_phase11_live_llm_dry_run_report", fake_provider),
                patch.object(campaign, "generate_phase13_telegram_dry_run_report", flaky_telegram),
            ):
                report = _run_campaign(input_dir, temp / "phase15bc", "all")

        failed = [item for item in report["results"] if item["status"] == "FAIL"]
        self.assertEqual(len(failed), 3)
        self.assertTrue(all(item["provider_status"] == "PASS" for item in failed))
        self.assertTrue(all(item["telegram_status"] == "FAIL" for item in failed))


def _run_campaign(input_dir: Path, output_dir: Path, batch: str) -> dict[str, Any]:
    closeout_path = output_dir.parent / "phase15bb_closeout_report.json"
    write_closeout_report(closeout_path)
    return campaign.generate_phase15bc_campaign_report(
        project_root=Path.cwd(),
        input_dir=input_dir,
        output_dir=output_dir,
        runtime=SimpleNamespace(),
        routing=SimpleNamespace(),
        phase10_report_path=None,
        phase15bb_closeout_report_path=closeout_path,
        batch=batch,
    )


if __name__ == "__main__":
    unittest.main()
