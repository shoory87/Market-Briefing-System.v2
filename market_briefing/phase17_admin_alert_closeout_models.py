from __future__ import annotations

from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field


class EvidenceModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class VerificationEvidence(EvidenceModel):
    schema_version: Literal["phase17_admin_alert_verification.v2"]
    status: str
    public_principal_count: int
    run_invoker_exact_match: bool
    runtime_service_account_matches: bool
    concurrency_matches: bool
    max_instances_matches: bool
    secret_refs_exact_match: bool
    push_subscription_present: bool
    subscription_name_matches: bool
    subscription_topic_matches: bool
    push_endpoint_matches: bool
    push_oidc_service_account_matches: bool
    push_oidc_audience_matches: bool
    subscription_never_expires: bool
    notification_channel_count: int
    channel_topic_matches: bool
    alert_policy_count: int
    enabled_alert_policy_count: int
    notification_channel_bound_count: int
    policy_channel_exact_match_count: int
    topic_publisher_binding_matches: bool
    push_token_creator_binding_matches: bool
    gcs_idempotency_binding_matches: bool
    bot_secret_accessor_binding_matches: bool
    admin_chat_secret_accessor_binding_matches: bool
    raw_resource_payload_persisted: bool
    secret_value_access_performed: bool
    telegram_api_call_performed: bool


class SmokeEvidence(EvidenceModel):
    schema_version: Literal["phase17_admin_alert_smoke_report.v1"]
    status: str
    date_kst: str
    notification_key_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    private_admin_alert_sent: bool
    sent_event_count: int
    duplicate_alert_blocked: bool
    duplicate_event_count: int
    telegram_api_call_count: int
    raw_payload_persisted: bool
    secret_value_access_performed: bool


class Phase17AdminAlertCloseoutReport(TypedDict):
    schema_version: str
    phase: str
    date_kst: str
    status: Literal["PASS", "NEEDS_REVIEW", "FAIL"]
    verification_path: str
    smoke_report_path: str
    public_principal_count: int
    alert_policy_count: int
    enabled_alert_policy_count: int
    notification_channel_bound_count: int
    private_admin_alert_sent: bool
    duplicate_alert_blocked: bool
    telegram_api_call_count: int
    issues: list[str]
    gcp_mutation_performed: bool
    telegram_api_call_performed: bool
