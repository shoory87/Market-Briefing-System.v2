from __future__ import annotations

from .final_completion_models import EvidenceModel


class StatusNode(EvidenceModel):
    status: str


class Phase19WindowSummary(EvidenceModel):
    overall_status: str
    job_count: int
    pass_count: int
    telegram_api_call_performed_count: int
    missing_scheduled_manifest_count: int
    missing_durable_manifest_count: int


class Phase19WindowReport(EvidenceModel):
    schema_version: str
    strict_after_window: bool
    telegram_api_execution: bool
    summary: Phase19WindowSummary


class Phase19SecuritySummary(EvidenceModel):
    overall_status: str
    check_count: int
    secret_finding_count: int
    broad_live_ready: bool


class Phase19SecurityReport(EvidenceModel):
    schema_version: str
    telegram_api_execution: bool
    summary: Phase19SecuritySummary


class PublicationSmokeReport(EvidenceModel):
    schema_version: str
    status: str
    external_publication_count: int
    gcp_mutation_count: int
    telegram_api_call_count: int
    pdf_signature_valid: bool


class InstagramSmokeReport(EvidenceModel):
    schema_version: str
    status: str
    external_publication_count: int
    gcp_mutation_count: int
    instagram_api_call_count: int
    telegram_api_call_count: int


class YouTubeSmokeReport(EvidenceModel):
    schema_version: str
    status: str
    observed_external_target_count: int
    gcp_mutation_count: int
    instagram_api_call_count: int
    telegram_api_call_count: int
    youtube_api_call_count: int


class SubscriberSmokeStatus(StatusNode):
    gcp_mutation_count: int
    external_publication_count: int
    telegram_api_call_count: int
    email_api_call_count: int
    payment_api_call_count: int


class SubscriberWebSummary(EvidenceModel):
    schema_version: str
    focused_unittest: StatusNode
    full_unittest: StatusNode
    in_process_web_core_smoke: SubscriberSmokeStatus


class SubscriberWebPilotGate(EvidenceModel):
    schema_version: str
    status: str
    pilot_execution_status: str
    telegram_send_count: int
    cloud_or_public_rollout: str


class FreshnessPostconditions(EvidenceModel):
    legacy_scheduler_count: int
    pilot_scheduler_count: int
    pilot_core_invoker_binding_count: int
    pilot_environment_setting_count: int
    pilot_storage_binding_count: int
    pilot_prefix_object_count: int
    pilot_service_account_describe_exit_code: int
    core_ready: bool


class FreshnessSideEffects(EvidenceModel):
    legacy_scheduler_mutation: bool
    admin_alert_pubsub_mutation: bool
    telegram_or_external_delivery: bool
    secret_value_read_or_output: bool
    custom_domain_or_edge_mutation: bool


class SubscriberFreshnessCloseout(EvidenceModel):
    schema_version: str
    status: str
    postcondition_evidence: FreshnessPostconditions
    side_effect_boundaries: FreshnessSideEffects


class ChannelCloudBuild(EvidenceModel):
    status: str


class ChannelCloudRun(EvidenceModel):
    revision: str
    traffic_percent: int
    ready: bool
    image_digest_matches: bool
    iap_only_invoker: bool
    actions_enabled: bool


class ChannelDeploymentSideEffects(EvidenceModel):
    telegram_or_external_channel_publish: bool
    subscriber_scheduler_or_pubsub_mutation: bool
    secret_value_read_or_output: bool


class ChannelStorageIam(EvidenceModel):
    role: str
    release_prefix_condition_exact: bool
    audit_recovery_prefix_condition_exact: bool
    bucket_wide_object_viewer_preserved: bool
    new_project_role_grants: int


class ChannelIapBrowserQa(EvidenceModel):
    accessor_count: int
    authenticated_dashboard_rendered: bool
    library_release_status_visible: bool
    manual_review_panel_visible: bool
    review_request_submitted: bool


class ChannelReleaseDeployment(EvidenceModel):
    schema_version: str
    date_kst: str
    project: str
    region: str
    cloud_build: ChannelCloudBuild
    cloud_run: ChannelCloudRun
    storage_iam: ChannelStorageIam
    iap_browser_qa: ChannelIapBrowserQa
    side_effect_boundaries: ChannelDeploymentSideEffects


class ChannelAcceptanceCloudRun(EvidenceModel):
    revision: str = ""
    traffic_percent: int = 0
    iap_only_invoker: bool = False


class ChannelPublication(EvidenceModel):
    asset_checksums_unchanged: bool


class ChannelBrowserFlow(EvidenceModel):
    iap_authenticated: bool
    release_states: list[str]
    final_state: str
    external_publish_action_submitted: bool


class ChannelGcsRecords(EvidenceModel):
    release_record_count: int
    release_checksum_count: int
    audit_record_count: int
    audit_status: str
    audit_recovery_record_count: int


class ChannelAcceptanceSideEffects(EvidenceModel):
    telegram_or_external_channel_publish: bool
    scheduler_count_before: int
    scheduler_count_after: int
    goal_related_pubsub_topic_count: int
    secret_value_read_or_output: bool


class ChannelReleaseAcceptance(EvidenceModel):
    schema_version: str
    date_kst: str
    project: str
    region: str
    cloud_run: ChannelAcceptanceCloudRun = ChannelAcceptanceCloudRun()
    publication: ChannelPublication
    browser_flow: ChannelBrowserFlow
    gcs_records: ChannelGcsRecords
    side_effect_boundaries: ChannelAcceptanceSideEffects
