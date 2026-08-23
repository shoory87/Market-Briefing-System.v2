from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from .dashboard_dry_run import BRIEFING_TYPES
from .dashboard_operation_audit import DashboardOperationAuditEvent
from .dashboard_operation_models import (
    CORE_LIVE_BRIEFINGS,
    DashboardOperationKind,
)
from .dashboard_operations_closeout_models import (
    ArtifactReference,
    ProductionSmokeEvidence,
)
from .dashboard_operations_evidence_validation import artifact_matches
from .jsonio import load_json_file


class _EvidenceModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class _SampleOperationEvidence(_EvidenceModel):
    schema_version: Literal["dashboard_operations_sample_smoke_report.v1"]
    status: Literal["PASS"]
    operation_kind: Literal["run_sample"]
    briefing_type: str
    telegram_api_call_performed: Literal[False]
    non_core_live_count: Literal[0]


class _DuplicateError(_EvidenceModel):
    category: str


class _DuplicateSendManifest(_EvidenceModel):
    schema_version: Literal["telegram_send_manifest.v1"]
    dispatch_status: Literal["blocked"]
    api_call_performed: Literal[False]
    error_summary: tuple[_DuplicateError, ...]


class _ConfirmationReuseContract(_EvidenceModel):
    schema_version: Literal["dashboard_confirmation_reuse_contract.v1"]
    status: Literal["PASS"]
    first_confirmation_status: Literal[303]
    reused_confirmation_status: Literal[409]
    executor_call_count: Literal[1]
    audit_statuses: tuple[str, ...]
    cloud_api_call_count: Literal[0]
    telegram_api_call_count: Literal[0]
    secret_output: Literal[False]
    raw_payload_persisted: Literal[False]


class _RuntimeState(_EvidenceModel):
    briefing_type: str
    llm_mode: Literal["sample", "live"]
    llm_run_call_budget: int
    llm_max_retries: int
    telegram_mode: Literal["dry_run", "live"]
    scheduler_state: Literal["ENABLED", "PAUSED"]


class _RuntimeSnapshot(_EvidenceModel):
    schema_version: Literal["dashboard_operations_runtime_snapshot.v1"]
    states: tuple[_RuntimeState, ...]


@dataclass(frozen=True, slots=True)
class SmokeValidation:
    sample_operation_pass: bool
    two_step_confirmation_pass: bool
    duplicate_confirmation_rejected: bool
    audit_log_pass: bool
    duplicate_send_guard_pass: bool
    safety_restore_pass: bool
    non_core_live_count: int
    issues: tuple[str, ...]


def validate_production_smoke(
    evidence: ProductionSmokeEvidence,
) -> SmokeValidation:
    references = [
        evidence.sample_report,
        *evidence.pause_audit_events,
        *evidence.resume_audit_events,
        evidence.duplicate_confirmation_capture,
        evidence.duplicate_send_manifest,
        evidence.runtime_before,
        evidence.runtime_after,
    ]
    if evidence.duplicate_confirmation_contract is not None:
        references.append(evidence.duplicate_confirmation_contract)
    artifacts_valid = all(artifact_matches(item) for item in references)
    sample_pass = artifacts_valid and _sample_report_passes(
        evidence.sample_report,
        evidence.briefing_type,
    )
    pause_pass = artifacts_valid and _audit_sequence_passes(
        evidence.pause_audit_events,
        DashboardOperationKind.PAUSE_SCHEDULER,
        evidence.briefing_type,
    )
    resume_pass = artifacts_valid and _audit_sequence_passes(
        evidence.resume_audit_events,
        DashboardOperationKind.RESUME_SCHEDULER,
        evidence.briefing_type,
    )
    duplicate_confirmation_pass = (
        artifacts_valid
        and evidence.duplicate_confirmation_status_code == 409
        and evidence.duplicate_confirmation_capture.surface
        == "confirmation_reuse_error"
        and evidence.schema_version
        == "dashboard_operations_production_smoke_report.v3"
        and _duplicate_confirmation_contract_passes(
            evidence.duplicate_confirmation_contract
        )
    )
    duplicate_send_pass = artifacts_valid and _duplicate_manifest_passes(
        evidence.duplicate_send_manifest
    )
    restore_pass, non_core_live_count = (
        _runtime_restore_result(
            evidence.runtime_before,
            evidence.runtime_after,
        )
        if artifacts_valid
        else (False, 0)
    )
    checks = (
        ("smoke_artifact_hash_mismatch", artifacts_valid),
        ("production_smoke_not_passed", evidence.status == "PASS"),
        ("sample_operation_not_verified", sample_pass),
        ("pause_audit_not_verified", pause_pass),
        ("resume_audit_not_verified", resume_pass),
        (
            "duplicate_confirmation_not_rejected",
            duplicate_confirmation_pass,
        ),
        ("duplicate_send_guard_not_verified", duplicate_send_pass),
        ("safety_restore_not_verified", restore_pass),
        ("unexpected_telegram_api_call", evidence.telegram_api_call_count == 0),
        ("non_core_live_detected", non_core_live_count == 0),
        ("smoke_secret_exposure_detected", evidence.secret_exposure_count == 0),
        ("smoke_raw_payload_persisted", not evidence.raw_payload_persisted),
    )
    issues = tuple(name for name, passed in checks if not passed)
    return SmokeValidation(
        sample_operation_pass=sample_pass,
        two_step_confirmation_pass=pause_pass and resume_pass,
        duplicate_confirmation_rejected=duplicate_confirmation_pass,
        audit_log_pass=pause_pass and resume_pass,
        duplicate_send_guard_pass=duplicate_send_pass,
        safety_restore_pass=restore_pass,
        non_core_live_count=non_core_live_count,
        issues=issues,
    )


def _sample_report_passes(
    reference: ArtifactReference,
    briefing_type: str,
) -> bool:
    try:
        report = _SampleOperationEvidence.model_validate(
            load_json_file(reference.path)
        )
    except ValidationError:
        return False
    return report.briefing_type == briefing_type


def _audit_sequence_passes(
    references: tuple[ArtifactReference, ...],
    operation_kind: DashboardOperationKind,
    briefing_type: str,
) -> bool:
    try:
        events = tuple(
            DashboardOperationAuditEvent.model_validate(
                load_json_file(reference.path)
            )
            for reference in references
        )
    except ValidationError:
        return False
    if len(events) != 3:
        return False
    first = events[0]
    return (
        tuple(event.sequence for event in events) == (1, 2, 3)
        and tuple(event.status for event in events)
        == ("requested", "confirmed", "accepted")
        and all(event.request_id == first.request_id for event in events)
        and all(event.actor_id == first.actor_id for event in events)
        and all(event.operation_kind == operation_kind for event in events)
        and all(
            event.target_briefings == (briefing_type,)
            for event in events
        )
        and events[-1].operation_name is not None
    )


def _duplicate_manifest_passes(reference: ArtifactReference) -> bool:
    try:
        manifest = _DuplicateSendManifest.model_validate(
            load_json_file(reference.path)
        )
    except ValidationError:
        return False
    return any(
        item.category == "duplicate_send"
        for item in manifest.error_summary
    )


def _duplicate_confirmation_contract_passes(
    reference: ArtifactReference | None,
) -> bool:
    if reference is None or not artifact_matches(reference):
        return False
    try:
        contract = _ConfirmationReuseContract.model_validate(
            load_json_file(reference.path)
        )
    except ValidationError:
        return False
    return contract.audit_statuses == (
        "requested",
        "confirmed",
        "accepted",
    )


def _runtime_restore_result(
    before_reference: ArtifactReference,
    after_reference: ArtifactReference,
) -> tuple[bool, int]:
    try:
        before = _RuntimeSnapshot.model_validate(
            load_json_file(before_reference.path)
        )
        after = _RuntimeSnapshot.model_validate(
            load_json_file(after_reference.path)
        )
    except ValidationError:
        return False, 0
    after_by_type = {state.briefing_type: state for state in after.states}
    coverage_pass = (
        len(after_by_type) == len(BRIEFING_TYPES)
        and set(after_by_type) == set(BRIEFING_TYPES)
    )
    non_core_live_count = sum(
        state.telegram_mode == "live"
        for briefing_type, state in after_by_type.items()
        if briefing_type not in CORE_LIVE_BRIEFINGS
    )
    return (
        coverage_pass
        and before.states == after.states
        and all(state.scheduler_state == "ENABLED" for state in after.states),
        non_core_live_count,
    )
