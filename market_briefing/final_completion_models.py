from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Literal, TypedDict

from pydantic import BaseModel, ConfigDict


@dataclass(frozen=True, slots=True)
class CompletionEvidencePaths:
    phase15bb_closeout: Path
    phase15bc_campaign: Path
    phase15bd_plan: Path
    dashboard_build: Path
    dashboard_readiness: Path
    phase17_observability_plan: Path
    dashboard_deployment_report: Path | None = None
    phase17_closeout_report: Path | None = None
    phase17_admin_alert_closeout_report: Path | None = None
    dashboard_operations_closeout_report: Path | None = None
    final_regression_report: Path | None = None
    phase19_window_report: Path | None = None
    phase19_security_report: Path | None = None
    publication_smoke_report: Path | None = None
    instagram_smoke_report: Path | None = None
    youtube_smoke_report: Path | None = None
    subscriber_web_summary: Path | None = None
    subscriber_web_pilot_gate: Path | None = None
    subscriber_freshness_closeout: Path | None = None
    channel_release_deployment: Path | None = None
    channel_release_acceptance: Path | None = None


class CompletionEvidencePayload(TypedDict):
    phase15bb_closeout: str
    phase15bc_campaign: str
    phase15bd_plan: str
    dashboard_build: str
    dashboard_readiness: str
    phase17_observability_plan: str
    dashboard_deployment_report: str | None
    phase17_closeout_report: str | None
    phase17_admin_alert_closeout_report: str | None
    dashboard_operations_closeout_report: str | None
    final_regression_report: str | None
    phase19_window_report: str | None
    phase19_security_report: str | None
    publication_smoke_report: str | None
    instagram_smoke_report: str | None
    youtube_smoke_report: str | None
    subscriber_web_summary: str | None
    subscriber_web_pilot_gate: str | None
    subscriber_freshness_closeout: str | None
    channel_release_deployment: str | None
    channel_release_acceptance: str | None


class CompletionSupersession(TypedDict):
    superseded_gate: str
    superseding_gate: str


class FinalCompletionReportPayload(TypedDict):
    schema_version: str
    phase: str
    date_kst: str
    status: Literal["IN_PROGRESS", "PASS"]
    completed_gate_count: int
    pending_gate_count: int
    completed_gates: list[str]
    pending_gates: list[str]
    operator_approval_required: bool
    external_mutation_performed: bool
    evidence: CompletionEvidencePayload
    supersessions: list[CompletionSupersession]
    next_approval_candidates: list[str]


class EvidenceModel(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="ignore", frozen=True)


class Phase15BBCloseout(EvidenceModel):
    status: str
    safe_job_count: int
    telegram_api_execution: bool


class CampaignSummary(EvidenceModel):
    overall_status: str
    coverage_complete: bool
    telegram_api_call_performed_count: int


class Phase15BCCampaign(EvidenceModel):
    briefing_count: int
    summary: CampaignSummary


class PlanSummary(EvidenceModel):
    overall_status: str


class Phase15BDPlan(EvidenceModel):
    summary: PlanSummary


class StatusEvidence(EvidenceModel):
    status: str


class Phase17Plan(StatusEvidence):
    gcp_mutation_performed: bool


class DashboardDeploymentCloseout(StatusEvidence):
    iap_enabled: bool = False
    public_access: bool = True
    single_admin_iap_access: bool = False
    custom_oauth_configured: bool = False


class Phase17Closeout(StatusEvidence):
    metric_count: int = 0
    alert_policy_count: int = 0
    enabled_alert_policy_count: int = 0
    notification_channel_bound_count: int = 0
    lifecycle_matches_recommendation: bool = False
    issues: tuple[str, ...] = ()


class Phase17AdminAlertCloseout(StatusEvidence):
    public_principal_count: int = -1
    alert_policy_count: int = 0
    enabled_alert_policy_count: int = 0
    notification_channel_bound_count: int = 0
    private_admin_alert_sent: bool = False
    duplicate_alert_blocked: bool = False
    telegram_api_call_count: int = 0


class DashboardOperationsCloseout(StatusEvidence):
    operations_enabled: bool = False
    custom_role_bound: bool = False
    audit_create_only: bool = False
    public_principal_count: int = -1
    iap_only_invoker: bool = False
    cloud_run_job_count: int = 0
    non_core_live_count: int = -1
    two_step_confirmation_pass: bool = False
    audit_log_pass: bool = False
    duplicate_send_guard_pass: bool = False
    authenticated_pc_mobile_qa_pass: bool = False
    sample_operation_pass: bool = False
    safety_restore_pass: bool = False


class FinalRegressionCloseout(StatusEvidence):
    unittest_passed: bool = False
    unittest_count: int = 0
    telegram_partial_recovery_passed: bool = False
    telegram_partial_recovery_test_count: int = 0
    telegram_partial_recovery_sentinel_armed: bool = False
    telegram_partial_recovery_sentinel_exercised: bool = False
    sample_validation_passed: bool = False
    eval_passed: bool = False
    eval_case_count: int = 0
    collector_scope: Literal["operational_credentials", "secret_free_contract"] = (
        "operational_credentials"
    )
    collector_scope_passed: bool = False
    collector_operational_credentials_verified: bool = False
    collector_ready_count: int = 0
    documentation_sync_passed: bool = False
