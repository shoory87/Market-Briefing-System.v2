from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from .dashboard_operations_closeout_models import (
    ArtifactReference,
    AuthenticatedQaEvidence,
)


@dataclass(frozen=True, slots=True)
class QaValidation:
    pc_qa_pass: bool
    mobile_qa_pass: bool
    two_step_confirmation_pass: bool
    issues: tuple[str, ...]


def validate_authenticated_qa(
    evidence: AuthenticatedQaEvidence,
) -> QaValidation:
    issues: list[str] = []
    captures_valid = all(
        artifact_matches(capture)
        for capture in evidence.captures
    )
    if not captures_valid:
        issues.append("qa_artifact_hash_mismatch")
    pc_capture = any(
        capture.surface == "operations"
        and capture.viewport_width >= 1024
        and capture.horizontal_overflow == 0
        and capture.visible_controls_below_44px == 0
        for capture in evidence.captures
    )
    mobile_capture = any(
        capture.surface == "operations"
        and capture.viewport_width <= 430
        and capture.horizontal_overflow == 0
        and capture.visible_controls_below_44px == 0
        for capture in evidence.captures
    )
    confirmation_capture = any(
        capture.surface == "confirmation"
        and capture.horizontal_overflow == 0
        and capture.visible_controls_below_44px == 0
        for capture in evidence.captures
    )
    checks = (
        ("authenticated_qa_not_passed", evidence.status == "PASS"),
        ("qa_operations_not_enabled", evidence.operations_enabled),
        ("pc_qa_failed", pc_capture and captures_valid),
        ("mobile_qa_failed", mobile_capture and captures_valid),
        (
            "two_step_confirmation_not_verified",
            confirmation_capture and captures_valid,
        ),
        ("qa_console_errors_detected", evidence.console_error_count == 0),
        ("qa_secret_exposure_detected", evidence.secret_exposure_count == 0),
        ("unexpected_telegram_api_call", evidence.telegram_api_call_count == 0),
    )
    issues.extend(name for name, passed in checks if not passed)
    return QaValidation(
        pc_qa_pass=pc_capture and captures_valid,
        mobile_qa_pass=mobile_capture and captures_valid,
        two_step_confirmation_pass=confirmation_capture and captures_valid,
        issues=tuple(issues),
    )


def artifact_matches(reference: ArtifactReference) -> bool:
    path = reference.path.resolve()
    return (
        path.is_file()
        and sha256(path.read_bytes()).hexdigest() == reference.sha256
    )
