from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from market_briefing.final_regression_closeout import run_final_regression_closeout
from market_briefing.final_regression_models import (
    FinalRegressionCloseoutRequest,
    RegressionCheck,
    RegressionCommandResult,
)
from tests.final_regression_closeout_test_support import (
    RegressionRunner,
    passing_results,
    write_docs,
)


class FinalRegressionArtifactControlTests(unittest.TestCase):
    def test_missing_v3_artifact_does_not_prevent_regression_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )
            v3_exists = (
                root
                / "outputs/final_completion_report/2026-08-23/"
                / "final_completion_report.json"
            ).exists()

        self.assertTrue(report["documentation_sync_passed"])
        self.assertFalse(v3_exists)

    def test_revision_fragments_are_derived_from_current_evidence(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root, revision="market-briefing-dashboard-00013-new")
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )

        self.assertTrue(report["documentation_sync_passed"])

    def test_command_output_and_secret_like_text_are_not_persisted(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            results = passing_results()
            results[RegressionCheck.COLLECTOR_READINESS] = RegressionCommandResult(
                return_code=0,
                stdout=(
                    "API_KEY=must-not-persist\nready_count: 21\nmissing_count: 0\n"
                ),
                stderr="",
            )
            _ = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(results),
            )
            report_text = (
                root / "outputs" / "2026-07-25" / "final_regression_report.json"
            ).read_text(encoding="utf-8")

        self.assertNotIn("must-not-persist", report_text)
        self.assertNotIn("API_KEY", report_text)


if __name__ == "__main__":
    _ = unittest.main()
