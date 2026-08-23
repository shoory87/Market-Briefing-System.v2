from __future__ import annotations

from pathlib import Path
from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field


class EvidenceModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class RuntimeVerification(EvidenceModel):
    schema_version: Literal["dashboard_operations_verification.v1"]
    status: str
    gcp_mutation_performed: bool
    telegram_api_execution: bool
    operations_enabled: bool
    max_instance_one: bool
    custom_role_bound: bool
    audit_create_only: bool
    public_principal_count: int
    iap_only_invoker: bool
    cloud_run_job_count: int
    non_core_live_count: int
    raw_resource_payload_persisted: bool
    secret_value_access_performed: bool


class ArtifactReference(EvidenceModel):
    path: Path
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class QaCaptureReference(ArtifactReference):
    surface: Literal[
        "operations",
        "confirmation",
        "confirmation_reuse_error",
    ]
    viewport_width: int = Field(ge=320, le=7680)
    viewport_height: int = Field(ge=480, le=7680)
    horizontal_overflow: int = Field(ge=0)
    visible_controls_below_44px: int = Field(ge=0)


class AuthenticatedQaEvidence(EvidenceModel):
    schema_version: Literal[
        "dashboard_operations_authenticated_qa_report.v2"
    ]
    status: str
    date_kst: str
    dashboard_revision: str = Field(min_length=1, max_length=128)
    operations_enabled: bool
    captures: tuple[QaCaptureReference, ...] = Field(min_length=3)
    console_error_count: int
    secret_exposure_count: int
    telegram_api_call_count: int


class ProductionSmokeEvidence(EvidenceModel):
    schema_version: Literal[
        "dashboard_operations_production_smoke_report.v2",
        "dashboard_operations_production_smoke_report.v3",
    ]
    status: str
    date_kst: str
    briefing_type: str
    sample_report: ArtifactReference
    pause_audit_events: tuple[ArtifactReference, ...] = Field(min_length=3)
    resume_audit_events: tuple[ArtifactReference, ...] = Field(min_length=3)
    duplicate_confirmation_capture: QaCaptureReference
    duplicate_confirmation_status_code: Literal[409]
    duplicate_confirmation_contract: ArtifactReference | None = None
    duplicate_send_manifest: ArtifactReference
    runtime_before: ArtifactReference
    runtime_after: ArtifactReference
    telegram_api_call_count: int
    secret_exposure_count: int
    raw_payload_persisted: bool


class DashboardOperationsCloseoutReport(TypedDict):
    schema_version: str
    phase: str
    date_kst: str
    status: Literal["PASS", "FAIL"]
    operations_enabled: bool
    custom_role_bound: bool
    audit_create_only: bool
    public_principal_count: int
    iap_only_invoker: bool
    cloud_run_job_count: int
    non_core_live_count: int
    two_step_confirmation_pass: bool
    audit_log_pass: bool
    duplicate_send_guard_pass: bool
    authenticated_pc_mobile_qa_pass: bool
    sample_operation_pass: bool
    safety_restore_pass: bool
    issues: list[str]
    gcp_mutation_performed: bool
    telegram_api_call_performed: bool
