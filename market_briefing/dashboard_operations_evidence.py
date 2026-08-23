from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal

from .dashboard_operations_closeout_models import (
    ArtifactReference,
    AuthenticatedQaEvidence,
    ProductionSmokeEvidence,
    QaCaptureReference,
)
from .jsonio import write_json_file


QaSurface = Literal[
    "operations",
    "confirmation",
    "confirmation_reuse_error",
]


@dataclass(frozen=True, slots=True)
class QaCaptureInput:
    path: Path
    surface: QaSurface
    viewport_width: int
    viewport_height: int
    horizontal_overflow: int
    visible_controls_below_44px: int


@dataclass(frozen=True, slots=True)
class AuthenticatedQaReportRequest:
    date_kst: str
    dashboard_revision: str
    captures: tuple[QaCaptureInput, ...]
    console_error_count: int
    secret_exposure_count: int
    telegram_api_call_count: int
    output_path: Path


@dataclass(frozen=True, slots=True)
class ProductionSmokeReportRequest:
    date_kst: str
    briefing_type: str
    sample_report_path: Path
    pause_audit_event_paths: tuple[Path, ...]
    resume_audit_event_paths: tuple[Path, ...]
    duplicate_confirmation_capture: Path
    duplicate_confirmation_status_code: int
    duplicate_confirmation_contract_path: Path
    duplicate_send_manifest_path: Path
    runtime_before_path: Path
    runtime_after_path: Path
    telegram_api_call_count: int
    secret_exposure_count: int
    raw_payload_persisted: bool
    output_path: Path


def create_authenticated_qa_report(
    request: AuthenticatedQaReportRequest,
) -> AuthenticatedQaEvidence:
    report = AuthenticatedQaEvidence(
        schema_version="dashboard_operations_authenticated_qa_report.v2",
        status="PASS",
        date_kst=request.date_kst,
        dashboard_revision=request.dashboard_revision,
        operations_enabled=True,
        captures=tuple(_capture_reference(item) for item in request.captures),
        console_error_count=request.console_error_count,
        secret_exposure_count=request.secret_exposure_count,
        telegram_api_call_count=request.telegram_api_call_count,
    )
    write_json_file(
        request.output_path,
        report.model_dump(mode="json"),
    )
    return report


def create_production_smoke_report(
    request: ProductionSmokeReportRequest,
) -> ProductionSmokeEvidence:
    reuse_capture = QaCaptureReference(
        **_artifact_reference(
            request.duplicate_confirmation_capture
        ).model_dump(),
        surface="confirmation_reuse_error",
        viewport_width=375,
        viewport_height=844,
        horizontal_overflow=0,
        visible_controls_below_44px=0,
    )
    report = ProductionSmokeEvidence(
        schema_version="dashboard_operations_production_smoke_report.v3",
        status="PASS",
        date_kst=request.date_kst,
        briefing_type=request.briefing_type,
        sample_report=_artifact_reference(request.sample_report_path),
        pause_audit_events=tuple(
            _artifact_reference(path)
            for path in request.pause_audit_event_paths
        ),
        resume_audit_events=tuple(
            _artifact_reference(path)
            for path in request.resume_audit_event_paths
        ),
        duplicate_confirmation_capture=reuse_capture,
        duplicate_confirmation_status_code=(
            request.duplicate_confirmation_status_code
        ),
        duplicate_confirmation_contract=_artifact_reference(
            request.duplicate_confirmation_contract_path
        ),
        duplicate_send_manifest=_artifact_reference(
            request.duplicate_send_manifest_path
        ),
        runtime_before=_artifact_reference(request.runtime_before_path),
        runtime_after=_artifact_reference(request.runtime_after_path),
        telegram_api_call_count=request.telegram_api_call_count,
        secret_exposure_count=request.secret_exposure_count,
        raw_payload_persisted=request.raw_payload_persisted,
    )
    write_json_file(
        request.output_path,
        report.model_dump(mode="json"),
    )
    return report


def _capture_reference(item: QaCaptureInput) -> QaCaptureReference:
    return QaCaptureReference(
        **_artifact_reference(item.path).model_dump(),
        surface=item.surface,
        viewport_width=item.viewport_width,
        viewport_height=item.viewport_height,
        horizontal_overflow=item.horizontal_overflow,
        visible_controls_below_44px=item.visible_controls_below_44px,
    )


def _artifact_reference(path: Path) -> ArtifactReference:
    resolved = path.resolve()
    return ArtifactReference(
        path=resolved,
        sha256=sha256(resolved.read_bytes()).hexdigest(),
    )
