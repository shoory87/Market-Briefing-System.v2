from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.dashboard_operations_closeout import (
    DashboardOperationsCloseoutError,
    DashboardOperationsCloseoutRequest,
    generate_dashboard_operations_closeout,
)
from market_briefing.jsonio import load_json_file, write_json_file
from tests.test_dashboard_operations_evidence import (
    _create_reports,
    _write_source_evidence,
)


class DashboardOperationsCloseoutTests(unittest.TestCase):
    def test_legacy_boolean_only_evidence_is_rejected(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = _write_source_evidence(root)
            qa = root / "legacy-qa.json"
            smoke = root / "legacy-smoke.json"
            write_json_file(
                qa,
                {
                    "schema_version": (
                        "dashboard_operations_authenticated_qa_report.v1"
                    ),
                    "status": "PASS",
                    "operations_enabled": True,
                    "pc_qa_pass": True,
                    "mobile_qa_pass": True,
                    "two_step_confirmation_pass": True,
                    "console_error_count": 0,
                    "horizontal_overflow_count": 0,
                    "secret_exposure_count": 0,
                    "telegram_api_call_count": 0,
                },
            )
            write_json_file(
                smoke,
                {
                    "schema_version": (
                        "dashboard_operations_production_smoke_report.v1"
                    ),
                    "status": "PASS",
                    "sample_operation_pass": True,
                    "two_step_confirmation_pass": True,
                    "duplicate_confirmation_rejected": True,
                    "audit_log_pass": True,
                    "duplicate_send_guard_pass": True,
                    "safety_restore_pass": True,
                    "telegram_api_call_count": 0,
                    "non_core_live_count": 0,
                    "secret_exposure_count": 0,
                    "raw_payload_persisted": False,
                },
            )

            with self.assertRaises(DashboardOperationsCloseoutError):
                generate_dashboard_operations_closeout(
                    DashboardOperationsCloseoutRequest(
                        runtime_verification_path=(
                            source.runtime_verification
                        ),
                        authenticated_qa_path=qa,
                        production_smoke_path=smoke,
                        date_kst="2026-07-25",
                        output_dir=root / "output",
                    )
                )

    def test_non_core_live_runtime_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = _write_source_evidence(root)
            qa, smoke = _create_reports(root, source)
            runtime = load_json_file(source.runtime_verification)
            runtime["non_core_live_count"] = 1
            write_json_file(source.runtime_verification, runtime)

            report = generate_dashboard_operations_closeout(
                DashboardOperationsCloseoutRequest(
                    runtime_verification_path=source.runtime_verification,
                    authenticated_qa_path=qa,
                    production_smoke_path=smoke,
                    date_kst="2026-07-25",
                    output_dir=root / "output",
                )
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("non_core_live_detected", report["issues"])

    def test_smoke_telegram_call_prevents_pass(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = _write_source_evidence(root)
            qa, smoke = _create_reports(root, source)
            smoke_payload = load_json_file(smoke)
            smoke_payload["telegram_api_call_count"] = 1
            write_json_file(smoke, smoke_payload)

            report = generate_dashboard_operations_closeout(
                DashboardOperationsCloseoutRequest(
                    runtime_verification_path=source.runtime_verification,
                    authenticated_qa_path=qa,
                    production_smoke_path=smoke,
                    date_kst="2026-07-25",
                    output_dir=root / "output",
                )
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("unexpected_telegram_api_call", report["issues"])


if __name__ == "__main__":
    unittest.main()
