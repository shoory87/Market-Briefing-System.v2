from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from market_briefing.final_regression_closeout import run_final_regression_closeout
from market_briefing.final_regression_models import FinalRegressionCloseoutRequest
from tests.final_regression_closeout_test_support import (
    RegressionRunner,
    passing_results,
    write_docs,
    write_legacy_docs,
)


class FinalRegressionDocumentationSyncTests(unittest.TestCase):
    def test_missing_document_contract_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            _ = (root / "docs" / "ROADMAP.md").write_text(
                "stale roadmap",
                encoding="utf-8",
            )
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("documentation_sync_failed", report["issues"])

    def test_legacy_document_markers_do_not_count_as_current_sync(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_legacy_docs(root)
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertFalse(report["documentation_sync_passed"])
        self.assertIn("documentation_sync_failed", report["issues"])

    def test_expected_marker_only_in_historical_section_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            roadmap = root / "docs" / "ROADMAP.md"
            text = roadmap.read_text(encoding="utf-8").replace(
                "Final audit: final_completion_report.v3\n",
                "Final audit: pending\n",
            )
            _ = roadmap.write_text(
                text + "\n## Historical Completion\nfinal_completion_report.v3\n",
                encoding="utf-8",
            )
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])
        self.assertIn("documentation_sync_failed", report["issues"])

    def test_contradictory_revision_in_current_section_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            runbook = root / "docs" / "RUNBOOK.md"
            replacement = (
                "Dashboard revision: market-briefing-dashboard-00012-xcp\n"
                + "Dashboard revision: market-briefing-dashboard-00011-old\n"
            )
            text = runbook.read_text(encoding="utf-8").replace(
                "Dashboard revision: market-briefing-dashboard-00012-xcp\n",
                replacement,
            )
            _ = runbook.write_text(text, encoding="utf-8")
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])
        self.assertIn("documentation_sync_failed", report["issues"])

    def test_missing_current_section_heading_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            roadmap = root / "docs" / "ROADMAP.md"
            _ = roadmap.write_text(
                roadmap.read_text(encoding="utf-8").replace(
                    "## Current Completion Track - 2026-08-23",
                    "## Archived Completion Track - 2026-08-23",
                ),
                encoding="utf-8",
            )
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])

    def test_malformed_current_section_heading_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            runbook = root / "docs" / "RUNBOOK.md"
            _ = runbook.write_text(
                runbook.read_text(encoding="utf-8").replace(
                    "## 2. Current Runtime State - 2026-08-23 KST",
                    "### 2. Current Runtime State - 2026-08-23 KST",
                ),
                encoding="utf-8",
            )
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])

    def test_duplicate_current_section_heading_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            write_docs(root)
            status = root / "docs" / "CURRENT_OPERATIONAL_STATUS.md"
            text = status.read_text(encoding="utf-8")
            _ = status.write_text(
                text + "\n## Snapshot - 2026-08-23 KST\nDuplicate current snapshot.\n",
                encoding="utf-8",
            )
            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=RegressionRunner(passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])

    def test_invalid_document_markers_outside_current_section_prevent_pass(
        self,
    ) -> None:
        for marker in ("<<<<<<< ours", "=======", ">>>>>>> theirs", "�"):
            with self.subTest(marker=marker), TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                write_docs(root)
                roadmap = root / "docs" / "ROADMAP.md"
                _ = roadmap.write_text(
                    roadmap.read_text(encoding="utf-8")
                    + f"\n## Historical Note\n{marker}\n",
                    encoding="utf-8",
                )
                report = run_final_regression_closeout(
                    FinalRegressionCloseoutRequest(
                        project_root=root,
                        date_kst="2026-08-23",
                        output_dir=root / "outputs",
                    ),
                    runner=RegressionRunner(passing_results()),
                )

            self.assertFalse(report["documentation_sync_passed"])


if __name__ == "__main__":
    _ = unittest.main()
