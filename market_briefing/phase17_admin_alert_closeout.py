from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Final, Literal

from pydantic import ValidationError

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .phase17_admin_alert_closeout_models import (
    Phase17AdminAlertCloseoutReport,
    SmokeEvidence,
    VerificationEvidence,
)
from .phase17_admin_alert_closeout_rendering import (
    render_phase17_admin_alert_closeout,
)


DEFAULT_OUTPUT_DIR: Final = (
    Path("outputs") / "phase17_admin_alert_closeout"
)
SCHEMA_VERSION: Final = "phase17_admin_alert_closeout_report.v1"


class Phase17AdminAlertCloseoutError(MarketBriefingError):
    """Raised when Phase 17A closeout evidence is invalid."""


def generate_phase17_admin_alert_closeout(
    *,
    verification_path: Path,
    smoke_report_path: Path,
    date_kst: str,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> Phase17AdminAlertCloseoutReport:
    _validate_date(date_kst)
    verification = _parse_verification(verification_path)
    smoke = _parse_smoke(smoke_report_path)
    issues = [
        *_verification_issues(verification),
        *_smoke_issues(smoke, date_kst),
    ]
    report: Phase17AdminAlertCloseoutReport = {
        "schema_version": SCHEMA_VERSION,
        "phase": "phase17_admin_telegram_alert_closeout",
        "date_kst": date_kst,
        "status": _status(issues),
        "verification_path": str(verification_path.resolve()),
        "smoke_report_path": str(smoke_report_path.resolve()),
        "public_principal_count": verification.public_principal_count,
        "alert_policy_count": verification.alert_policy_count,
        "enabled_alert_policy_count": verification.enabled_alert_policy_count,
        "notification_channel_bound_count": (
            verification.notification_channel_bound_count
        ),
        "private_admin_alert_sent": smoke.private_admin_alert_sent,
        "duplicate_alert_blocked": smoke.duplicate_alert_blocked,
        "telegram_api_call_count": smoke.telegram_api_call_count,
        "issues": issues,
        "gcp_mutation_performed": False,
        "telegram_api_call_performed": False,
    }
    report_dir = (output_dir / date_kst).resolve()
    write_json_file(
        report_dir / "phase17_admin_alert_closeout_report.json",
        report,
    )
    (report_dir / "phase17_admin_alert_closeout_report.md").write_text(
        render_phase17_admin_alert_closeout(report),
        encoding="utf-8",
    )
    return report


def _parse_verification(path: Path) -> VerificationEvidence:
    try:
        return VerificationEvidence.model_validate(load_json_file(path))
    except ValidationError as exc:
        raise Phase17AdminAlertCloseoutError(
            "Invalid Phase 17A verification evidence."
        ) from exc


def _parse_smoke(path: Path) -> SmokeEvidence:
    try:
        return SmokeEvidence.model_validate(load_json_file(path))
    except ValidationError as exc:
        raise Phase17AdminAlertCloseoutError(
            "Invalid Phase 17A smoke evidence."
        ) from exc


def _verification_issues(evidence: VerificationEvidence) -> list[str]:
    issues: list[str] = []
    if evidence.status != "PASS":
        issues.append("strict_verification_not_passed")
    if evidence.public_principal_count != 0:
        issues.append("public_relay_access_detected")
    if evidence.alert_policy_count != 5:
        issues.append("alert_policy_coverage_incomplete")
    if evidence.enabled_alert_policy_count != 5:
        issues.append("alert_policy_enablement_incomplete")
    if evidence.notification_channel_bound_count != 5:
        issues.append("notification_channel_binding_incomplete")
    if (
        evidence.notification_channel_count != 1
        or evidence.policy_channel_exact_match_count != 5
    ):
        issues.append("notification_channel_contract_mismatch")
    security_checks = (
        evidence.run_invoker_exact_match,
        evidence.runtime_service_account_matches,
        evidence.concurrency_matches,
        evidence.max_instances_matches,
        evidence.secret_refs_exact_match,
        evidence.push_subscription_present,
        evidence.subscription_name_matches,
        evidence.subscription_topic_matches,
        evidence.push_endpoint_matches,
        evidence.push_oidc_service_account_matches,
        evidence.push_oidc_audience_matches,
        evidence.subscription_never_expires,
        evidence.channel_topic_matches,
        evidence.topic_publisher_binding_matches,
        evidence.push_token_creator_binding_matches,
        evidence.gcs_idempotency_binding_matches,
        evidence.bot_secret_accessor_binding_matches,
        evidence.admin_chat_secret_accessor_binding_matches,
    )
    if not all(security_checks):
        issues.append("relay_security_contract_incomplete")
    if evidence.raw_resource_payload_persisted:
        issues.append("raw_resource_payload_persisted")
    if evidence.secret_value_access_performed:
        issues.append("secret_value_access_detected")
    if evidence.telegram_api_call_performed:
        issues.append("verification_telegram_call_detected")
    return issues


def _smoke_issues(evidence: SmokeEvidence, date_kst: str) -> list[str]:
    issues: list[str] = []
    if evidence.status != "PASS":
        issues.append("private_smoke_not_passed")
    if evidence.date_kst != date_kst:
        issues.append("smoke_date_mismatch")
    if not evidence.private_admin_alert_sent or evidence.sent_event_count != 1:
        issues.append("private_admin_alert_not_sent")
    if (
        not evidence.duplicate_alert_blocked
        or evidence.duplicate_event_count < 1
    ):
        issues.append("duplicate_alert_not_blocked")
    if evidence.telegram_api_call_count != 1:
        issues.append("telegram_api_call_count_invalid")
    if evidence.raw_payload_persisted:
        issues.append("raw_payload_persisted")
    if evidence.secret_value_access_performed:
        issues.append("secret_value_access_detected")
    return issues


def _status(
    issues: list[str],
) -> Literal["PASS", "NEEDS_REVIEW", "FAIL"]:
    fatal = {
        "public_relay_access_detected",
        "raw_resource_payload_persisted",
        "raw_payload_persisted",
        "secret_value_access_detected",
        "verification_telegram_call_detected",
    }
    if fatal.intersection(issues):
        return "FAIL"
    return "NEEDS_REVIEW" if issues else "PASS"


def _validate_date(date_kst: str) -> None:
    try:
        date.fromisoformat(date_kst)
    except ValueError as exc:
        raise Phase17AdminAlertCloseoutError(
            "date_kst must be YYYY-MM-DD."
        ) from exc
