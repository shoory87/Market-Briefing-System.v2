from __future__ import annotations

import unittest
from typing import TypedDict

from market_briefing.phase11_live_llm_dry_run import REQUIRED_ARTIFACTS
from market_briefing.phase15bc_report import build_batch_report, render_markdown


class Phase15BCReportTests(unittest.TestCase):
    def test_markdown_exposes_the_input_preflight_status(self) -> None:
        report = {
            "date_kst": "2026-07-20",
            "summary": {
                "overall_status": "IN_PROGRESS",
                "telegram_api_call_performed_count": 0,
            },
            "input_preflight": {"status": "PASS"},
            "completed_batch_ids": [],
            "results": [],
        }

        markdown = render_markdown(report)

        self.assertIn("input_preflight: `PASS`", markdown)

    def test_unknown_child_status_is_a_hard_failure(self) -> None:
        # Given
        provider = _provider_report()
        telegram = _telegram_report()
        provider["results"][0]["status"] = "CORRUPTED"

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "FAIL")

    def test_telegram_policy_mismatch_is_a_hard_failure(self) -> None:
        # Given
        provider = _provider_report()
        telegram = _telegram_report()
        telegram["results"][0]["dispatch_decision"] = "do_not_send"
        telegram["results"][0]["policy_match"] = False

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "FAIL")

    def test_partial_required_artifact_map_is_a_hard_failure(self) -> None:
        # Given
        provider = _provider_report()
        telegram = _telegram_report()
        provider["results"][0]["required_artifacts"].pop("llm_trace.json")

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "FAIL")

    def test_non_dry_run_telegram_child_is_a_hard_failure(self) -> None:
        # Given
        provider = _provider_report()
        telegram = _telegram_report()
        telegram["results"][0]["send_mode"] = "live"

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "FAIL")

    def test_orphan_telegram_api_attempt_is_reported_as_failure(self) -> None:
        # Given
        provider = _provider_report()
        telegram = _telegram_report()
        telegram["summary"]["api_call_performed_count"] = 1
        orphan = _telegram_result()
        orphan["briefing_type"] = "closing_briefing"
        orphan["api_call_performed"] = True
        telegram["results"].append(orphan)

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(len(report["results"]), 2)
        self.assertEqual(report["results"][1]["status"], "FAIL")
        self.assertTrue(report["results"][1]["telegram_api_call_performed"])

    def test_hidden_telegram_summary_api_count_is_a_hard_failure(self) -> None:
        # Given
        provider = _provider_report()
        telegram = _telegram_report()
        telegram["summary"]["api_call_performed_count"] = 1

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "FAIL")


class _ProviderResult(TypedDict):
    briefing_type: str
    status: str
    quality_score: int
    quality_review_professional_score: int
    analyst_review_score: int
    required_artifacts: dict[str, bool]
    final_safety_issue_codes: list[str]


class _ProviderReport(TypedDict):
    results: list[_ProviderResult]


class _TelegramResult(TypedDict):
    briefing_type: str
    status: str
    send_mode: str
    dispatch_decision: str
    dispatch_status: str
    api_call_performed: bool
    secret_value_exposed: bool
    manifest_schema_valid: bool
    policy_match: bool


class _TelegramSummary(TypedDict):
    api_call_performed_count: int


class _TelegramReport(TypedDict):
    summary: _TelegramSummary
    results: list[_TelegramResult]


def _provider_report() -> _ProviderReport:
    return {
        "results": [
            {
                "briefing_type": "morning_briefing",
                "status": "PASS",
                "quality_score": 95,
                "quality_review_professional_score": 92,
                "analyst_review_score": 93,
                "required_artifacts": {name: True for name in REQUIRED_ARTIFACTS},
                "final_safety_issue_codes": [],
            }
        ]
    }


def _telegram_report() -> _TelegramReport:
    return {
        "summary": {"api_call_performed_count": 0},
        "results": [_telegram_result()],
    }


def _telegram_result() -> _TelegramResult:
    return {
        "briefing_type": "morning_briefing",
        "status": "PASS",
        "send_mode": "dry_run",
        "dispatch_decision": "ready_to_send",
        "dispatch_status": "ready",
        "api_call_performed": False,
        "secret_value_exposed": False,
        "manifest_schema_valid": True,
        "policy_match": True,
    }


if __name__ == "__main__":
    unittest.main()
