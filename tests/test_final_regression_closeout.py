from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from market_briefing.final_regression_closeout import (
    FinalRegressionCloseoutRequest,
    RegressionCheck,
    RegressionCommandResult,
    run_final_regression_closeout,
)
from market_briefing.final_completion_current_evidence import (
    current_completion_evidence,
)
from market_briefing.jsonio import load_json_file
from tests.final_completion_v3_test_data import write_v3_evidence


class _Runner:
    def __init__(
        self,
        results: dict[RegressionCheck, RegressionCommandResult],
    ) -> None:
        self._results = results
        self.calls: list[RegressionCheck] = []

    def run(
        self,
        check: RegressionCheck,
        *,
        project_root: Path,
    ) -> RegressionCommandResult:
        del project_root
        self.calls.append(check)
        return self._results[check]


class FinalRegressionCloseoutTests(unittest.TestCase):
    def test_complete_local_regression_and_docs_generate_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            runner = _Runner(_passing_results())

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=runner,
            )
            saved = load_json_file(
                root
                / "outputs"
                / "2026-07-25"
                / "final_regression_report.json"
            )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(saved, report)
        self.assertEqual(report["unittest_count"], 1246)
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
                RegressionCheck.SAMPLE_VALIDATION,
                RegressionCheck.EVAL_REPORT,
                RegressionCheck.COLLECTOR_READINESS,
            ],
        )

    def test_unittest_count_1245_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            results = _passing_results()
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
                runner=_Runner(results),
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("unittest_failed", report["issues"])

    def test_unittest_count_1246_allows_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=_Runner(_passing_results()),
            )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["unittest_count"], 1246)

    def test_secret_free_collector_scope_does_not_claim_operational_credentials(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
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
                    runner=_Runner(_passing_results()),
                )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["collector_scope"], "secret_free_contract")
        self.assertTrue(report["collector_scope_passed"])
        self.assertFalse(report["collector_operational_credentials_verified"])

    def test_failed_unittest_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            results = _passing_results()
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
                runner=_Runner(results),
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("unittest_failed", report["issues"])

    def test_missing_document_contract_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            (root / "docs" / "ROADMAP.md").write_text(
                "stale roadmap",
                encoding="utf-8",
            )

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=_Runner(_passing_results()),
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("documentation_sync_failed", report["issues"])

    def test_legacy_document_markers_do_not_count_as_current_sync(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_legacy_docs(root)

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=_Runner(_passing_results()),
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertFalse(report["documentation_sync_passed"])
        self.assertIn("documentation_sync_failed", report["issues"])

    def test_expected_marker_only_in_historical_section_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            roadmap = root / "docs" / "ROADMAP.md"
            text = roadmap.read_text(encoding="utf-8").replace(
                "Final audit: final_completion_report.v3\n",
                "Final audit: pending\n",
            )
            roadmap.write_text(
                text + "\n## Historical Completion\nfinal_completion_report.v3\n",
                encoding="utf-8",
            )

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=_Runner(_passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])
        self.assertIn("documentation_sync_failed", report["issues"])

    def test_contradictory_revision_in_current_section_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            runbook = root / "docs" / "RUNBOOK.md"
            text = runbook.read_text(encoding="utf-8").replace(
                "Dashboard revision: market-briefing-dashboard-00012-xcp\n",
                "Dashboard revision: market-briefing-dashboard-00012-xcp\n"
                "Dashboard revision: market-briefing-dashboard-00011-old\n",
            )
            runbook.write_text(text, encoding="utf-8")

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=_Runner(_passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])
        self.assertIn("documentation_sync_failed", report["issues"])

    def test_missing_current_section_heading_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            roadmap = root / "docs" / "ROADMAP.md"
            roadmap.write_text(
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
                runner=_Runner(_passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])

    def test_malformed_current_section_heading_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            runbook = root / "docs" / "RUNBOOK.md"
            runbook.write_text(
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
                runner=_Runner(_passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])

    def test_duplicate_current_section_heading_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            status = root / "docs" / "CURRENT_OPERATIONAL_STATUS.md"
            text = status.read_text(encoding="utf-8")
            status.write_text(
                text
                + "\n## Snapshot - 2026-08-23 KST\n"
                + "Duplicate current snapshot.\n",
                encoding="utf-8",
            )

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=_Runner(_passing_results()),
            )

        self.assertFalse(report["documentation_sync_passed"])

    def test_invalid_document_markers_outside_current_section_prevent_pass(
        self,
    ) -> None:
        for marker in ("<<<<<<< ours", "=======", ">>>>>>> theirs", "\ufffd"):
            with self.subTest(marker=marker), TemporaryDirectory() as temp_dir:
                root = Path(temp_dir)
                _write_docs(root)
                roadmap = root / "docs" / "ROADMAP.md"
                roadmap.write_text(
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
                    runner=_Runner(_passing_results()),
                )

            self.assertFalse(report["documentation_sync_passed"])

    def test_missing_v3_artifact_does_not_prevent_regression_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=_Runner(_passing_results()),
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
            _write_docs(
                root,
                revision="market-briefing-dashboard-00013-new",
            )

            report = run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-08-23",
                    output_dir=root / "outputs",
                ),
                runner=_Runner(_passing_results()),
            )

        self.assertTrue(report["documentation_sync_passed"])

    def test_command_output_and_secret_like_text_are_not_persisted(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            results = _passing_results()
            results[RegressionCheck.COLLECTOR_READINESS] = (
                RegressionCommandResult(
                    return_code=0,
                    stdout=(
                        "API_KEY=must-not-persist\n"
                        "ready_count: 21\nmissing_count: 0\n"
                    ),
                    stderr="",
                )
            )

            run_final_regression_closeout(
                FinalRegressionCloseoutRequest(
                    project_root=root,
                    date_kst="2026-07-25",
                    output_dir=root / "outputs",
                ),
                runner=_Runner(results),
            )
            report_text = (
                root
                / "outputs"
                / "2026-07-25"
                / "final_regression_report.json"
            ).read_text(encoding="utf-8")

        self.assertNotIn("must-not-persist", report_text)
        self.assertNotIn("API_KEY", report_text)


def _passing_results() -> dict[RegressionCheck, RegressionCommandResult]:
    return {
        RegressionCheck.UNITTEST: RegressionCommandResult(
            return_code=0,
            stdout="",
            stderr="Ran 1246 tests in 20.0s\nOK",
        ),
        RegressionCheck.SAMPLE_VALIDATION: RegressionCommandResult(
            return_code=0,
            stdout="OK: schemas/evidence-pack.schema.json",
            stderr="",
        ),
        RegressionCheck.EVAL_REPORT: RegressionCommandResult(
            return_code=0,
            stdout="passed: 70/70\nfailed: 0",
            stderr="",
        ),
        RegressionCheck.COLLECTOR_READINESS: RegressionCommandResult(
            return_code=0,
            stdout="ready_count: 21\nmissing_count: 0",
            stderr="",
        ),
    }


def _write_docs(
    root: Path,
    *,
    revision: str = "market-briefing-dashboard-00012-xcp",
) -> None:
    revision_fragment = "-".join(revision.rsplit("-", maxsplit=2)[-2:])
    docs = root / "docs"
    docs.mkdir()
    payloads = {
        "CURRENT_OPERATIONAL_STATUS.md": (
            "# Current Operational Status\n\n"
            "## Snapshot - 2026-08-23 KST\n"
            f"Dashboard revision: {revision}\n"
            "9개 Scheduler\nFinal state: REVIEW_RESET\nstrict `3/3`\n"
            "final_completion_report.v3\n\n"
            "## Historical Snapshot\n2026-07-25\n"
        ),
        "FINAL_COMPLETION_CHECKLIST.md": (
            "# Final Completion Checklist\n\n"
            "## Current Operational Gate - 2026-08-23\n"
            f"Dashboard revision {revision_fragment}\n"
            "Final state: REVIEW_RESET\nfinal_completion_report.v3\n"
            "CURRENT_OPERATIONAL_STATUS.md\n\n"
            "## Historical Gate\n2026-07-25\n"
        ),
        "PROJECT_HANDOFF.md": (
            "# Project Handoff\n\n## Current Status - 2026-08-23\n"
            "CURRENT_OPERATIONAL_STATUS.md\n\n"
            "## Historical Handoff\n2026-07-25\n"
        ),
        "RUNBOOK.md": (
            "# Production Runbook\n\n"
            "## 2. Current Runtime State - 2026-08-23 KST\n"
            f"Dashboard revision: {revision}\n"
            "Scheduler Jobs: 9\nFinal state: REVIEW_RESET\n\n"
            "## Historical Runtime State\n2026-07-25\n"
        ),
        "ROADMAP.md": (
            "# Roadmap\n\n## Current Completion Track - 2026-08-23\n"
            f"Channel release: Dashboard revision {revision_fragment}\n"
            "Final audit: final_completion_report.v3\n"
            "CURRENT_OPERATIONAL_STATUS.md\n\n"
            "## Historical Completion\n2026-07-25\n"
        ),
    }
    for name, content in payloads.items():
        (docs / name).write_text(content, encoding="utf-8")
    (root / "README.md").write_text(
        "# Market Briefing\n\n## 현재 상태\n"
        f"Date: 2026-08-23\nDashboard revision: {revision}\n"
        "Legacy briefing Schedulers: 9개\nFinal state: REVIEW_RESET\n"
        "CURRENT_OPERATIONAL_STATUS.md\n\n"
        "## 빠른 검증\nfinal-regression-closeout\n\n"
        "## Historical Status\n2026-07-25\n",
        encoding="utf-8",
    )
    _write_current_evidence(root, revision=revision)


def _write_current_evidence(root: Path, *, revision: str) -> None:
    fixture_root = root / "fixtures"
    fixture_root.mkdir()
    fixtures = write_v3_evidence(fixture_root)
    current = current_completion_evidence(root, date_kst="2026-08-23")
    targets = {
        "phase19_window_report": current.phase19_window_report,
        "phase19_security_report": current.phase19_security_report,
        "subscriber_freshness_closeout": current.subscriber_freshness_closeout,
        "channel_release_deployment": current.channel_release_deployment,
        "channel_release_acceptance": current.channel_release_acceptance,
    }
    for name, target in targets.items():
        if target is None:
            raise AssertionError(f"Missing current evidence target: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        content = fixtures[name].read_text(encoding="utf-8")
        if name in {
            "channel_release_deployment",
            "channel_release_acceptance",
        }:
            content = content.replace(
                "market-briefing-dashboard-00012-xcp",
                revision,
            )
        target.write_text(content, encoding="utf-8")


def _write_legacy_docs(root: Path) -> None:
    docs = root / "docs"
    docs.mkdir()
    payloads = {
        "FINAL_COMPLETION_CHECKLIST.md": (
            "Final Report V2 Gate\nfinal_completion_report.v2\n"
        ),
        "PROJECT_HANDOFF.md": (
            "Phase 17A\nPhase 18\nPhase 19 Day 1 Armed\n"
        ),
        "PLANS.md": "Phase 17A\nPhase 18\nPhase 19 Core-3 Rollout\n",
        "ROADMAP.md": (
            "Phase 17A\nPhase 18\nPhase 19\nFinal completion closeout\n"
        ),
    }
    for name, content in payloads.items():
        (docs / name).write_text(content, encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
