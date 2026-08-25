from __future__ import annotations

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from market_briefing.final_regression_closeout import run_final_regression_closeout
from market_briefing.final_regression_models import (
    FinalRegressionCloseoutRequest,
    RegressionCheck,
    RegressionCommandResult,
)
from market_briefing.jsonio import load_json_file
from tests.final_regression_closeout_test_support import (
    RegressionRunner,
    passing_results,
    write_docs,
)


class FinalRegressionCloseoutTests(unittest.TestCase):
    def test_complete_local_regression_and_docs_generate_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            runner = RegressionRunner(passing_results())

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=runner,
            )
            saved = load_json_file(
                root / "outputs" / "2026-07-25" / "final_regression_report.json"
            )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(saved, report)
        self.assertEqual(report["unittest_count"], 1246)
        self.assertTrue(report["telegram_partial_recovery_passed"])
        self.assertEqual(report["telegram_partial_recovery_test_count"], 140)
        self.assertTrue(report["telegram_partial_recovery_sentinel_armed"])
        self.assertTrue(report["telegram_partial_recovery_sentinel_exercised"])
        self.assertEqual(report["collector_scope"], "operational_credentials")
        self.assertTrue(report["collector_scope_passed"])
        self.assertTrue(report["collector_operational_credentials_verified"])
        self.assertEqual(report["eval_case_count"], 70)
        self.assertEqual(report["collector_ready_count"], 21)
        self.assertTrue(report["documentation_sync_passed"])
        self.assertEqual(report["issues"], [])
        self.assertEqual(
            runner.calls,
            [
                RegressionCheck.UNITTEST,
                RegressionCheck.TELEGRAM_PARTIAL_RECOVERY,
                RegressionCheck.SAMPLE_VALIDATION,
                RegressionCheck.EVAL_REPORT,
                RegressionCheck.COLLECTOR_READINESS,
            ],
        )

    def test_missing_or_skipped_recovery_gate_prevents_pass(self) -> None:
        for output in (
            "Ran 0 tests in 0.0s\nOK\nNO_LIVE_CALL_SENTINEL armed=true exercised=true",
            "Ran 136 tests in 1.0s\nOK (skipped=1)\nNO_LIVE_CALL_SENTINEL armed=true exercised=true",
            "Ran 136 tests in 1.0s\nOK",
        ):
            with self.subTest(output=output), TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                write_docs(root)
                results = passing_results()
                results[RegressionCheck.TELEGRAM_PARTIAL_RECOVERY] = (
                    RegressionCommandResult(0, "", output)
                )
                report = run_final_regression_closeout(
                    FinalRegressionCloseoutRequest(
                        project_root=root,
                        date_kst="2026-07-25",
                        output_dir=root / "outputs",
                    ),
                    runner=RegressionRunner(results),
                )
            self.assertEqual(report["status"], "FAIL")
            self.assertIn("telegram_partial_recovery_failed", report["issues"])

    def test_unittest_count_1245_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            results = passing_results()
            results[RegressionCheck.UNITTEST] = RegressionCommandResult(
                return_code=0,
                stdout="",
                stderr="Ran 1245 tests in 20.0s\nOK",
            )
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(results),
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("unittest_failed", report["issues"])

    def test_unittest_count_1246_allows_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["unittest_count"], 1246)

    def test_secret_free_collector_scope_does_not_claim_operational_credentials(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            with patch.dict(
                os.environ,
                {"FINAL_REGRESSION_COLLECTOR_SCOPE": "secret_free_contract"},
            ):
                report = run_final_regression_closeout(
                    FinalRegressionCloseoutRequest(
                        project_root=root,
                        date_kst="2026-07-25",
                        output_dir=root / "outputs",
                    ),
                    runner=RegressionRunner(passing_results()),
                )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["collector_scope"], "secret_free_contract")
        self.assertTrue(report["collector_scope_passed"])
        self.assertFalse(report["collector_operational_credentials_verified"])

    def test_failed_unittest_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            results = passing_results()
            results[RegressionCheck.UNITTEST] = RegressionCommandResult(
                return_code=1,
                stdout="",
                stderr="Ran 1246 tests\nFAILED (failures=1)",
            )
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(results),
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("unittest_failed", report["issues"])


if __name__ == "__main__":
    _ = unittest.main()
