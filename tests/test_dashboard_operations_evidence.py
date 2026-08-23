from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from market_briefing.dashboard_operations_closeout import (
    DashboardOperationsCloseoutRequest,
    generate_dashboard_operations_closeout,
)
from market_briefing.dashboard_operations_evidence import (
    AuthenticatedQaReportRequest,
    ProductionSmokeReportRequest,
    QaCaptureInput,
    create_authenticated_qa_report,
    create_production_smoke_report,
)
from market_briefing.dashboard_confirmation_reuse_probe import (
    create_confirmation_reuse_contract_report,
)
from market_briefing.jsonio import load_json_file, write_json_file


class DashboardOperationsEvidenceTests(unittest.TestCase):
    def test_closeout_passes_with_file_bound_phase18_evidence(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = _write_source_evidence(root)
            qa_path, smoke_path = _create_reports(root, source)

            report = generate_dashboard_operations_closeout(
                DashboardOperationsCloseoutRequest(
                    runtime_verification_path=source.runtime_verification,
                    authenticated_qa_path=qa_path,
                    production_smoke_path=smoke_path,
                    date_kst="2026-07-25",
                    output_dir=root / "closeout",
                )
            )

        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["issues"], [])
        self.assertTrue(report["authenticated_pc_mobile_qa_pass"])
        self.assertTrue(report["two_step_confirmation_pass"])
        self.assertTrue(report["audit_log_pass"])
        self.assertTrue(report["duplicate_send_guard_pass"])
        self.assertTrue(report["safety_restore_pass"])

    def test_closeout_rejects_capture_changed_after_report_generation(
        self,
    ) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = _write_source_evidence(root)
            qa_path, smoke_path = _create_reports(root, source)
            source.mobile_capture.write_bytes(b"tampered")

            report = generate_dashboard_operations_closeout(
                DashboardOperationsCloseoutRequest(
                    runtime_verification_path=source.runtime_verification,
                    authenticated_qa_path=qa_path,
                    production_smoke_path=smoke_path,
                    date_kst="2026-07-25",
                    output_dir=root / "closeout",
                )
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("qa_artifact_hash_mismatch", report["issues"])
        self.assertFalse(report["authenticated_pc_mobile_qa_pass"])

    def test_closeout_rejects_evidence_from_another_date(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = _write_source_evidence(root)
            qa_path, smoke_path = _create_reports(root, source)
            qa_payload = load_json_file(qa_path)
            qa_payload["date_kst"] = "2026-07-24"
            write_json_file(qa_path, qa_payload)

            report = generate_dashboard_operations_closeout(
                DashboardOperationsCloseoutRequest(
                    runtime_verification_path=source.runtime_verification,
                    authenticated_qa_path=qa_path,
                    production_smoke_path=smoke_path,
                    date_kst="2026-07-25",
                    output_dir=root / "closeout",
                )
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn("qa_date_mismatch", report["issues"])

    def test_closeout_rejects_smoke_without_reuse_contract(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = _write_source_evidence(root)
            qa_path, smoke_path = _create_reports(root, source)
            smoke_payload = load_json_file(smoke_path)
            smoke_payload["schema_version"] = (
                "dashboard_operations_production_smoke_report.v2"
            )
            smoke_payload.pop("duplicate_confirmation_contract", None)
            write_json_file(smoke_path, smoke_payload)

            report = generate_dashboard_operations_closeout(
                DashboardOperationsCloseoutRequest(
                    runtime_verification_path=source.runtime_verification,
                    authenticated_qa_path=qa_path,
                    production_smoke_path=smoke_path,
                    date_kst="2026-07-25",
                    output_dir=root / "closeout",
                )
            )

        self.assertEqual(report["status"], "FAIL")
        self.assertIn(
            "duplicate_confirmation_not_rejected",
            report["issues"],
        )


class _SourceEvidence:
    def __init__(
        self,
        *,
        desktop_capture: Path,
        mobile_capture: Path,
        confirmation_capture: Path,
        duplicate_confirmation_capture: Path,
        runtime_verification: Path,
        sample_report: Path,
        pause_audit_events: tuple[Path, ...],
        resume_audit_events: tuple[Path, ...],
        duplicate_manifest: Path,
        duplicate_confirmation_contract: Path,
        runtime_before: Path,
        runtime_after: Path,
    ) -> None:
        self.desktop_capture = desktop_capture
        self.mobile_capture = mobile_capture
        self.confirmation_capture = confirmation_capture
        self.duplicate_confirmation_capture = duplicate_confirmation_capture
        self.runtime_verification = runtime_verification
        self.sample_report = sample_report
        self.pause_audit_events = pause_audit_events
        self.resume_audit_events = resume_audit_events
        self.duplicate_manifest = duplicate_manifest
        self.duplicate_confirmation_contract = duplicate_confirmation_contract
        self.runtime_before = runtime_before
        self.runtime_after = runtime_after


def _create_reports(
    root: Path,
    source: _SourceEvidence,
) -> tuple[Path, Path]:
    qa_path = root / "authenticated_qa.json"
    smoke_path = root / "production_smoke.json"
    create_authenticated_qa_report(
        AuthenticatedQaReportRequest(
            date_kst="2026-07-25",
            dashboard_revision="market-briefing-dashboard-00010-qsj",
            captures=(
                QaCaptureInput(
                    path=source.desktop_capture,
                    surface="operations",
                    viewport_width=1280,
                    viewport_height=900,
                    horizontal_overflow=0,
                    visible_controls_below_44px=0,
                ),
                QaCaptureInput(
                    path=source.mobile_capture,
                    surface="operations",
                    viewport_width=375,
                    viewport_height=844,
                    horizontal_overflow=0,
                    visible_controls_below_44px=0,
                ),
                QaCaptureInput(
                    path=source.confirmation_capture,
                    surface="confirmation",
                    viewport_width=375,
                    viewport_height=844,
                    horizontal_overflow=0,
                    visible_controls_below_44px=0,
                ),
            ),
            console_error_count=0,
            secret_exposure_count=0,
            telegram_api_call_count=0,
            output_path=qa_path,
        )
    )
    create_production_smoke_report(
        ProductionSmokeReportRequest(
            date_kst="2026-07-25",
            briefing_type="morning_briefing",
            sample_report_path=source.sample_report,
            pause_audit_event_paths=source.pause_audit_events,
            resume_audit_event_paths=source.resume_audit_events,
            duplicate_confirmation_capture=(
                source.duplicate_confirmation_capture
            ),
            duplicate_confirmation_status_code=409,
            duplicate_confirmation_contract_path=(
                source.duplicate_confirmation_contract
            ),
            duplicate_send_manifest_path=source.duplicate_manifest,
            runtime_before_path=source.runtime_before,
            runtime_after_path=source.runtime_after,
            telegram_api_call_count=0,
            secret_exposure_count=0,
            raw_payload_persisted=False,
            output_path=smoke_path,
        )
    )
    return qa_path, smoke_path


def _write_source_evidence(root: Path) -> _SourceEvidence:
    desktop = root / "desktop.png"
    mobile = root / "mobile.png"
    confirmation = root / "confirmation.png"
    duplicate_confirmation = root / "duplicate-confirmation.png"
    for path in (desktop, mobile, confirmation, duplicate_confirmation):
        path.write_bytes(b"phase18-capture")

    runtime_verification = root / "runtime-verification.json"
    write_json_file(
        runtime_verification,
        {
            "schema_version": "dashboard_operations_verification.v1",
            "status": "PASS",
            "gcp_mutation_performed": False,
            "telegram_api_execution": False,
            "operations_enabled": True,
            "max_instance_one": True,
            "custom_role_bound": True,
            "audit_create_only": True,
            "public_principal_count": 0,
            "iap_only_invoker": True,
            "cloud_run_job_count": 9,
            "non_core_live_count": 0,
            "raw_resource_payload_persisted": False,
            "secret_value_access_performed": False,
        },
    )
    sample_report = root / "sample-report.json"
    write_json_file(
        sample_report,
        {
            "schema_version": "dashboard_operations_sample_smoke_report.v1",
            "status": "PASS",
            "operation_kind": "run_sample",
            "briefing_type": "morning_briefing",
            "telegram_api_call_performed": False,
            "non_core_live_count": 0,
        },
    )
    pause_events = _write_audit_sequence(
        root,
        request_id="pause-request",
        operation_kind="pause_scheduler",
        operation_name="pause-operation",
    )
    resume_events = _write_audit_sequence(
        root,
        request_id="resume-request",
        operation_kind="resume_scheduler",
        operation_name="resume-operation",
    )
    duplicate_manifest = root / "duplicate-manifest.json"
    write_json_file(
        duplicate_manifest,
        {
            "schema_version": "telegram_send_manifest.v1",
            "briefing_type": "morning_intraday_briefing",
            "send_mode": "live",
            "dispatch_decision": "blocked_by_policy",
            "dispatch_status": "blocked",
            "api_call_performed": False,
            "live_send_confirmed": True,
            "error_summary": [
                {
                    "category": "duplicate_send",
                    "message": "Existing sent manifest.",
                }
            ],
        },
    )
    runtime_before = root / "runtime-before.json"
    runtime_after = root / "runtime-after.json"
    runtime_payload = _runtime_snapshot()
    write_json_file(runtime_before, runtime_payload)
    write_json_file(runtime_after, runtime_payload)
    duplicate_confirmation_contract = (
        root / "confirmation-reuse-contract.json"
    )
    create_confirmation_reuse_contract_report(
        duplicate_confirmation_contract
    )
    return _SourceEvidence(
        desktop_capture=desktop,
        mobile_capture=mobile,
        confirmation_capture=confirmation,
        duplicate_confirmation_capture=duplicate_confirmation,
        runtime_verification=runtime_verification,
        sample_report=sample_report,
        pause_audit_events=pause_events,
        resume_audit_events=resume_events,
        duplicate_manifest=duplicate_manifest,
        duplicate_confirmation_contract=duplicate_confirmation_contract,
        runtime_before=runtime_before,
        runtime_after=runtime_after,
    )


def _write_audit_sequence(
    root: Path,
    *,
    request_id: str,
    operation_kind: str,
    operation_name: str,
) -> tuple[Path, ...]:
    paths: list[Path] = []
    for sequence, status in enumerate(
        ("requested", "confirmed", "accepted"),
        start=1,
    ):
        path = root / f"{request_id}-{sequence:02d}-{status}.json"
        write_json_file(
            path,
            {
                "request_id": request_id,
                "sequence": sequence,
                "created_at": datetime(2026, 7, 25, tzinfo=UTC).isoformat(),
                "actor_id": "accounts.google.com:administrator@example.com",
                "operation_kind": operation_kind,
                "risk": "l2",
                "target_briefings": ["morning_briefing"],
                "status": status,
                "plan_digest": "a" * 64,
                "runtime_fingerprint": "b" * 64,
                "operation_name": (
                    operation_name if status == "accepted" else None
                ),
            },
        )
        paths.append(path)
    return tuple(paths)


def _runtime_snapshot() -> dict[str, str | list[dict[str, str | int]]]:
    core = {
        "morning_intraday_briefing",
        "afternoon_briefing",
        "closing_briefing",
    }
    briefings = (
        "morning_briefing",
        "morning_intraday_briefing",
        "afternoon_briefing",
        "afternoon_intraday_briefing",
        "closing_briefing",
        "weekend_news_briefing",
        "weekly_strategy_report",
        "monthly_strategy_report",
        "after_hours_briefing",
    )
    return {
        "schema_version": "dashboard_operations_runtime_snapshot.v1",
        "states": [
            {
                "briefing_type": briefing,
                "llm_mode": "live" if briefing in core else "sample",
                "llm_run_call_budget": 10 if briefing in core else 2,
                "llm_max_retries": 0,
                "telegram_mode": "live" if briefing in core else "dry_run",
                "scheduler_state": "ENABLED",
            }
            for briefing in briefings
        ],
    }


if __name__ == "__main__":
    unittest.main()
