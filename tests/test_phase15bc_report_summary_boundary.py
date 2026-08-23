from __future__ import annotations

import unittest

from market_briefing.phase15bc_report import build_batch_report
from tests.phase15bc_fakes import provider_report, telegram_report


BRIEFING_TYPES = ("morning_briefing",)


class Phase15BCReportSummaryBoundaryTests(unittest.TestCase):
    def test_provider_summary_failure_forces_child_failure(self) -> None:
        # Given
        provider = provider_report(BRIEFING_TYPES)
        telegram = telegram_report(BRIEFING_TYPES)
        provider["summary"]["overall_status"] = "FAIL"

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "FAIL")

    def test_telegram_summary_review_forces_child_review(self) -> None:
        # Given
        provider = provider_report(BRIEFING_TYPES)
        telegram = telegram_report(BRIEFING_TYPES)
        telegram["summary"]["overall_status"] = "NEEDS_REVIEW"

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "NEEDS_REVIEW")

    def test_missing_child_summary_status_is_a_hard_failure(self) -> None:
        # Given
        provider = provider_report(BRIEFING_TYPES)
        telegram = telegram_report(BRIEFING_TYPES)
        provider["summary"].pop("overall_status")

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "FAIL")

    def test_non_string_child_summary_status_is_a_hard_failure(self) -> None:
        # Given
        provider = provider_report(BRIEFING_TYPES)
        telegram = telegram_report(BRIEFING_TYPES)
        provider["summary"]["overall_status"] = ["CORRUPTED"]

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "FAIL")

    def test_malformed_child_result_forces_valid_rows_to_fail(self) -> None:
        # Given
        provider = provider_report(BRIEFING_TYPES)
        telegram = telegram_report(BRIEFING_TYPES)
        provider["results"].append("corrupted-child-result")

        # When
        report = build_batch_report(
            batch_id="batch-1",
            provider_report=provider,
            telegram_report=telegram,
        )

        # Then
        self.assertEqual(report["results"][0]["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
