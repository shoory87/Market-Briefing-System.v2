from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.jsonio import write_json_file
from tests.test_phase15bb_closeout import (
    _runtime_snapshot,
    _write_runtime_snapshot,
    _write_strict_report,
)


class Phase15BBCloseoutValidationTests(unittest.TestCase):
    def test_verification_fails_for_paused_scheduler_temporary_iam_or_unsafe_job(self) -> None:
        from market_briefing.phase15bb_closeout import (
            generate_phase15bb_closeout_report,
        )

        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            strict_path = root / "strict.json"
            snapshot_path = root / "snapshot.json"
            _write_strict_report(strict_path)
            snapshot = _runtime_snapshot()
            snapshot["closing_scheduler_state"] = "PAUSED"
            snapshot["temporary_run_developer_binding_present"] = True
            snapshot["jobs"][0]["llm_mode"] = "live"
            write_json_file(snapshot_path, snapshot)

            report = generate_phase15bb_closeout_report(
                strict_report_path=strict_path,
                runtime_snapshot_path=snapshot_path,
                output_dir=root / "reports",
            )

            self.assertEqual(report["status"], "FAIL")
            self.assertIn("closing_scheduler_not_enabled", report["issue_codes"])
            self.assertIn("temporary_run_developer_binding_present", report["issue_codes"])
            self.assertIn("unsafe_job_runtime", report["issue_codes"])

    def test_verification_rejects_non_strict_phase15ba_evidence(self) -> None:
        from market_briefing.phase15bb_closeout import (
            generate_phase15bb_closeout_report,
        )

        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            strict_path = root / "strict.json"
            snapshot_path = root / "snapshot.json"
            _write_strict_report(strict_path, strict_after_window=False)
            _write_runtime_snapshot(snapshot_path)

            report = generate_phase15bb_closeout_report(
                strict_report_path=strict_path,
                runtime_snapshot_path=snapshot_path,
                output_dir=root / "reports",
            )

            self.assertEqual(report["status"], "FAIL")
            self.assertIn("strict_after_window_required", report["issue_codes"])

    def test_verification_rejects_unrestored_llm_retry_state(self) -> None:
        from market_briefing.phase15bb_closeout import (
            generate_phase15bb_closeout_report,
        )

        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            strict_path = root / "strict.json"
            snapshot_path = root / "snapshot.json"
            _write_strict_report(strict_path)
            snapshot = _runtime_snapshot()
            snapshot["jobs"][0]["llm_max_retries"] = 1
            write_json_file(snapshot_path, snapshot)

            report = generate_phase15bb_closeout_report(
                strict_report_path=strict_path,
                runtime_snapshot_path=snapshot_path,
                output_dir=root / "reports",
            )

            self.assertEqual(report["status"], "FAIL")
            self.assertIn("unsafe_job_runtime", report["issue_codes"])

    def test_closeout_report_assertion_rejects_stale_or_failed_evidence(self) -> None:
        from market_briefing.phase15bb_closeout import (
            Phase15BBCloseoutError,
            assert_phase15bb_closeout_pass,
        )

        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "closeout.json"
            write_json_file(
                report_path,
                {
                    "schema_version": "phase15bb_closeout_report.v1",
                    "phase": "phase15bb_closeout",
                    "date_kst": "2026-07-20",
                    "status": "FAIL",
                    "issue_codes": ["closing_scheduler_not_enabled"],
                    "safe_job_count": 0,
                    "gcp_mutation_performed": False,
                    "telegram_api_execution": False,
                },
            )

            with self.assertRaises(Phase15BBCloseoutError):
                assert_phase15bb_closeout_pass(
                    report_path,
                    minimum_date_kst="2026-07-21",
                )

    def test_closeout_assertion_rejects_noncanonical_stale_date(self) -> None:
        from market_briefing.phase15bb_closeout import (
            Phase15BBCloseoutError,
            assert_phase15bb_closeout_pass,
        )

        with TemporaryDirectory() as temp_dir:
            report_path = Path(temp_dir) / "closeout.json"
            write_json_file(
                report_path,
                {
                    "schema_version": "phase15bb_closeout_report.v1",
                    "phase": "phase15bb_closeout",
                    "date_kst": "20260719",
                    "status": "PASS",
                    "issue_codes": [],
                    "safe_job_count": 9,
                    "gcp_mutation_performed": False,
                    "telegram_api_execution": False,
                },
            )

            with self.assertRaises(Phase15BBCloseoutError):
                assert_phase15bb_closeout_pass(
                    report_path,
                    minimum_date_kst="2026-07-21",
                )

    def test_report_rejects_snapshot_date_path_traversal(self) -> None:
        from market_briefing.phase15bb_closeout import (
            Phase15BBCloseoutError,
            generate_phase15bb_closeout_report,
        )

        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            strict_path = root / "strict.json"
            snapshot_path = root / "snapshot.json"
            _write_strict_report(strict_path)
            snapshot = _runtime_snapshot()
            snapshot["date_kst"] = "../escape"
            write_json_file(snapshot_path, snapshot)

            with self.assertRaises(Phase15BBCloseoutError):
                generate_phase15bb_closeout_report(
                    strict_report_path=strict_path,
                    runtime_snapshot_path=snapshot_path,
                    output_dir=root / "reports",
                )
            self.assertFalse((root / "escape").exists())


if __name__ == "__main__":
    unittest.main()
