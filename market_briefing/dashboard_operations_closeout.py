from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from .dashboard_operations_closeout_models import (
    AuthenticatedQaEvidence,
    DashboardOperationsCloseoutReport,
    ProductionSmokeEvidence,
    RuntimeVerification,
)
from .dashboard_operations_evidence_validation import (
    validate_authenticated_qa,
)
from .dashboard_operations_smoke_validation import validate_production_smoke
from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file


DEFAULT_OUTPUT_DIR: Final = (
    Path("outputs") / "phase18_dashboard_operations_closeout"
)
SCHEMA_VERSION: Final = "dashboard_operations_closeout_report.v1"


class DashboardOperationsCloseoutError(MarketBriefingError):
    """Raised when Phase 18 closeout evidence is invalid."""


@dataclass(frozen=True, slots=True)
class DashboardOperationsCloseoutRequest:
    runtime_verification_path: Path
    authenticated_qa_path: Path
    production_smoke_path: Path
    date_kst: str
    output_dir: Path = DEFAULT_OUTPUT_DIR


def generate_dashboard_operations_closeout(
    request: DashboardOperationsCloseoutRequest,
) -> DashboardOperationsCloseoutReport:
    _validate_date(request.date_kst)
    runtime = _parse_runtime(request.runtime_verification_path)
    qa = _parse_qa(request.authenticated_qa_path)
    smoke = _parse_smoke(request.production_smoke_path)
    qa_validation = validate_authenticated_qa(qa)
    smoke_validation = validate_production_smoke(smoke)
    issues = [
        *_runtime_issues(runtime),
        *(
            ["qa_date_mismatch"]
            if qa.date_kst != request.date_kst
            else []
        ),
        *(
            ["production_smoke_date_mismatch"]
            if smoke.date_kst != request.date_kst
            else []
        ),
        *qa_validation.issues,
        *smoke_validation.issues,
    ]
    two_step_pass = (
        qa_validation.two_step_confirmation_pass
        and smoke_validation.two_step_confirmation_pass
        and smoke_validation.duplicate_confirmation_rejected
    )
    report: DashboardOperationsCloseoutReport = {
        "schema_version": SCHEMA_VERSION,
        "phase": "phase18_dashboard_operations_closeout",
        "date_kst": request.date_kst,
        "status": "PASS" if not issues else "FAIL",
        "operations_enabled": runtime.operations_enabled,
        "custom_role_bound": runtime.custom_role_bound,
        "audit_create_only": runtime.audit_create_only,
        "public_principal_count": runtime.public_principal_count,
        "iap_only_invoker": runtime.iap_only_invoker,
        "cloud_run_job_count": runtime.cloud_run_job_count,
        "non_core_live_count": max(
            runtime.non_core_live_count,
            smoke_validation.non_core_live_count,
        ),
        "two_step_confirmation_pass": two_step_pass,
        "audit_log_pass": smoke_validation.audit_log_pass,
        "duplicate_send_guard_pass": (
            smoke_validation.duplicate_send_guard_pass
        ),
        "authenticated_pc_mobile_qa_pass": (
            qa_validation.pc_qa_pass and qa_validation.mobile_qa_pass
        ),
        "sample_operation_pass": smoke_validation.sample_operation_pass,
        "safety_restore_pass": smoke_validation.safety_restore_pass,
        "issues": issues,
        "gcp_mutation_performed": False,
        "telegram_api_call_performed": False,
    }
    report_dir = (request.output_dir / request.date_kst).resolve()
    write_json_file(
        report_dir / "dashboard_operations_closeout_report.json",
        report,
    )
    (report_dir / "dashboard_operations_closeout_report.md").write_text(
        _markdown(report),
        encoding="utf-8",
    )
    return report


def _parse_runtime(path: Path) -> RuntimeVerification:
    try:
        return RuntimeVerification.model_validate(load_json_file(path))
    except ValidationError as exc:
        raise DashboardOperationsCloseoutError(
            "Invalid runtime verification evidence."
        ) from exc


def _parse_qa(path: Path) -> AuthenticatedQaEvidence:
    try:
        return AuthenticatedQaEvidence.model_validate(load_json_file(path))
    except ValidationError as exc:
        raise DashboardOperationsCloseoutError(
            "Invalid authenticated QA evidence."
        ) from exc


def _parse_smoke(path: Path) -> ProductionSmokeEvidence:
    try:
        return ProductionSmokeEvidence.model_validate(load_json_file(path))
    except ValidationError as exc:
        raise DashboardOperationsCloseoutError(
            "Invalid production smoke evidence."
        ) from exc


def _runtime_issues(evidence: RuntimeVerification) -> list[str]:
    checks = (
        ("runtime_verification_not_passed", evidence.status == "PASS"),
        ("operations_not_enabled", evidence.operations_enabled),
        ("max_instance_contract_failed", evidence.max_instance_one),
        ("custom_role_not_bound", evidence.custom_role_bound),
        ("audit_not_create_only", evidence.audit_create_only),
        ("public_dashboard_access_detected", evidence.public_principal_count == 0),
        ("iap_only_invoker_failed", evidence.iap_only_invoker),
        ("cloud_run_job_coverage_failed", evidence.cloud_run_job_count == 9),
        ("non_core_live_detected", evidence.non_core_live_count == 0),
        ("unsafe_verifier_mutation", not evidence.gcp_mutation_performed),
        ("verifier_telegram_call_detected", not evidence.telegram_api_execution),
        (
            "raw_resource_payload_persisted",
            not evidence.raw_resource_payload_persisted,
        ),
        (
            "secret_value_access_detected",
            not evidence.secret_value_access_performed,
        ),
    )
    return [name for name, passed in checks if not passed]


def _validate_date(date_kst: str) -> None:
    try:
        date.fromisoformat(date_kst)
    except ValueError as exc:
        raise DashboardOperationsCloseoutError(
            "date_kst must be YYYY-MM-DD."
        ) from exc


def _markdown(report: DashboardOperationsCloseoutReport) -> str:
    issues = ", ".join(report["issues"]) if report["issues"] else "none"
    return "\n".join(
        [
            "# Phase 18 Dashboard Operations Closeout",
            "",
            f"- status: `{report['status']}`",
            f"- operations enabled: `{report['operations_enabled']}`",
            f"- Cloud Run Jobs: `{report['cloud_run_job_count']}/9`",
            f"- non-core live count: `{report['non_core_live_count']}`",
            f"- two-step confirmation: `{report['two_step_confirmation_pass']}`",
            f"- audit log: `{report['audit_log_pass']}`",
            f"- duplicate send guard: `{report['duplicate_send_guard_pass']}`",
            f"- PC/mobile QA: `{report['authenticated_pc_mobile_qa_pass']}`",
            f"- issues: `{issues}`",
            "- closeout aggregator GCP mutation: `false`",
            "- closeout aggregator Telegram API call: `false`",
            "",
        ]
    )
