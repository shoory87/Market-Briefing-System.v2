from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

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
        self.assertEqual(report["unittest_count"], 737)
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

    def test_failed_unittest_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_docs(root)
            results = _passing_results()
            results[RegressionCheck.UNITTEST] = RegressionCommandResult(
                return_code=1,
                stdout="",
                stderr="Ran 737 tests\nFAILED (failures=1)",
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
            stderr="Ran 737 tests in 20.0s\nOK",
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


def _write_docs(root: Path) -> None:
    docs = root / "docs"
    docs.mkdir()
    payloads = {
        "CURRENT_OPERATIONAL_STATUS.md": (
            "2026-08-23\nmarket-briefing-dashboard-00012-xcp\n"
            "9개 Scheduler\nREVIEW_RESET\nstrict `3/3`\n"
            "final_completion_report.v3\n"
        ),
        "FINAL_COMPLETION_CHECKLIST.md": (
            "2026-08-23\nrevision 00012-xcp\nREVIEW_RESET\n"
            "final_completion_report.v3\nCURRENT_OPERATIONAL_STATUS.md\n"
        ),
        "PROJECT_HANDOFF.md": (
            "2026-08-23\nCURRENT_OPERATIONAL_STATUS.md\n"
        ),
        "RUNBOOK.md": (
            "2026-08-23\nmarket-briefing-dashboard-00012-xcp\n"
            "Scheduler Jobs: 9\nREVIEW_RESET\n"
        ),
        "ROADMAP.md": (
            "2026-08-23\nfinal_completion_report.v3\n"
            "CURRENT_OPERATIONAL_STATUS.md\n"
        ),
    }
    for name, content in payloads.items():
        (docs / name).write_text(content, encoding="utf-8")
    (root / "README.md").write_text(
        "2026-08-23\nmarket-briefing-dashboard-00012-xcp\n"
        "Legacy briefing Schedulers: 9개\nREVIEW_RESET\n"
        "final-regression-closeout\n"
        "CURRENT_OPERATIONAL_STATUS.md\n",
        encoding="utf-8",
    )
    _write_current_evidence(root)


def _write_current_evidence(root: Path) -> None:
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
        target.write_text(
            fixtures[name].read_text(encoding="utf-8"),
            encoding="utf-8",
        )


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
