from __future__ import annotations

from .final_completion_v3_models import (
    ChannelReleaseAcceptance,
    ChannelReleaseDeployment,
    InstagramSmokeReport,
    Phase19SecurityReport,
    Phase19WindowReport,
    PublicationSmokeReport,
    SubscriberFreshnessCloseout,
    SubscriberWebPilotGate,
    SubscriberWebSummary,
    YouTubeSmokeReport,
)


def phase19_complete(
    window: Phase19WindowReport,
    security: Phase19SecurityReport,
) -> bool:
    return (
        window.schema_version == "phase15h_first_window_verification.v1"
        and window.strict_after_window
        and not window.telegram_api_execution
        and window.summary.overall_status == "PASS"
        and window.summary.job_count == 3
        and window.summary.pass_count == 3
        and window.summary.telegram_api_call_performed_count == 0
        and window.summary.missing_scheduled_manifest_count == 0
        and window.summary.missing_durable_manifest_count == 0
        and security.schema_version == "phase15i_pre_live_security_gate.v1"
        and not security.telegram_api_execution
        and security.summary.overall_status == "PASS"
        and security.summary.check_count == 5
        and security.summary.secret_finding_count == 0
        and security.summary.broad_live_ready
    )


def publication_complete(evidence: PublicationSmokeReport) -> bool:
    return (
        evidence.schema_version == "publication_phase_a_container_smoke.v1"
        and evidence.status == "PASS"
        and evidence.external_publication_count == 0
        and evidence.gcp_mutation_count == 0
        and evidence.telegram_api_call_count == 0
        and evidence.pdf_signature_valid
    )


def instagram_complete(evidence: InstagramSmokeReport) -> bool:
    return (
        evidence.schema_version == "instagram_phase_b_container_smoke.v1"
        and evidence.status == "PASS"
        and evidence.external_publication_count == 0
        and evidence.gcp_mutation_count == 0
        and evidence.instagram_api_call_count == 0
        and evidence.telegram_api_call_count == 0
    )


def youtube_complete(evidence: YouTubeSmokeReport) -> bool:
    return (
        evidence.schema_version == "youtube_phase_c_container_smoke.v1"
        and evidence.status == "PASS"
        and evidence.observed_external_target_count == 0
        and evidence.gcp_mutation_count == 0
        and evidence.instagram_api_call_count == 0
        and evidence.telegram_api_call_count == 0
        and evidence.youtube_api_call_count == 0
    )


def subscriber_web_complete(
    summary: SubscriberWebSummary,
    pilot: SubscriberWebPilotGate,
) -> bool:
    smoke = summary.in_process_web_core_smoke
    return (
        summary.schema_version == "subscriber_web_goal_stage_refresh.v4"
        and summary.focused_unittest.status == "PASS"
        and summary.full_unittest.status == "PASS"
        and smoke.status == "PASS"
        and smoke.gcp_mutation_count == 0
        and smoke.external_publication_count == 0
        and smoke.telegram_api_call_count == 0
        and smoke.email_api_call_count == 0
        and smoke.payment_api_call_count == 0
        and pilot.schema_version == "subscriber_web_stage6_pilot_rollout_gate.v1"
        and pilot.status == "RUNAPP_PILOT_PASS_CUSTOM_EDGE_PENDING"
        and pilot.pilot_execution_status
        == "RUNAPP_PUBLIC_WEB_AND_APP_HOST_BROWSER_PASS_CUSTOM_EDGE_NOT_EXECUTED"
        and pilot.telegram_send_count == 0
        and pilot.cloud_or_public_rollout
        == "RUNAPP_PILOT_PASS_CUSTOM_EDGE_NOT_EXECUTED"
    )


def subscriber_freshness_complete(
    evidence: SubscriberFreshnessCloseout,
) -> bool:
    post = evidence.postcondition_evidence
    side_effects = evidence.side_effect_boundaries
    return (
        evidence.schema_version == "subscriber_freshness_pilot_closeout.v1"
        and evidence.status == "CLOSED_VERIFIED"
        and post.legacy_scheduler_count == 9
        and post.pilot_scheduler_count == 0
        and post.pilot_core_invoker_binding_count == 0
        and post.pilot_environment_setting_count == 0
        and post.pilot_storage_binding_count == 0
        and post.pilot_prefix_object_count == 0
        and post.pilot_service_account_describe_exit_code == 1
        and post.core_ready
        and not side_effects.legacy_scheduler_mutation
        and not side_effects.admin_alert_pubsub_mutation
        and not side_effects.telegram_or_external_delivery
        and not side_effects.secret_value_read_or_output
        and not side_effects.custom_domain_or_edge_mutation
    )


def channel_deployment_complete(
    evidence: ChannelReleaseDeployment,
    *,
    date_kst: str | None = None,
) -> bool:
    run = evidence.cloud_run
    storage = evidence.storage_iam
    browser = evidence.iap_browser_qa
    side_effects = evidence.side_effect_boundaries
    return (
        evidence.schema_version == "channel_release_queue_deployment.v1"
        and (date_kst is None or evidence.date_kst == date_kst)
        and evidence.cloud_build.status == "SUCCESS"
        and bool(run.revision)
        and run.traffic_percent == 100
        and run.ready
        and run.image_digest_matches
        and run.iap_only_invoker
        and not run.actions_enabled
        and storage.role == "roles/storage.objectCreator"
        and storage.release_prefix_condition_exact
        and storage.audit_recovery_prefix_condition_exact
        and storage.bucket_wide_object_viewer_preserved
        and storage.new_project_role_grants == 0
        and browser.accessor_count == 1
        and browser.authenticated_dashboard_rendered
        and browser.library_release_status_visible
        and browser.manual_review_panel_visible
        and not browser.review_request_submitted
        and not side_effects.telegram_or_external_channel_publish
        and not side_effects.subscriber_scheduler_or_pubsub_mutation
        and not side_effects.secret_value_read_or_output
    )


def channel_acceptance_complete(
    evidence: ChannelReleaseAcceptance,
    *,
    date_kst: str | None = None,
) -> bool:
    browser = evidence.browser_flow
    records = evidence.gcs_records
    side_effects = evidence.side_effect_boundaries
    return (
        evidence.schema_version
        == "channel_release_queue_production_acceptance.v1"
        and (date_kst is None or evidence.date_kst == date_kst)
        and evidence.publication.asset_checksums_unchanged
        and browser.iap_authenticated
        and browser.release_states
        == ["NEEDS_REVIEW", "APPROVED", "REVIEW_RESET"]
        and browser.final_state == "REVIEW_RESET"
        and not browser.external_publish_action_submitted
        and records.release_record_count == 3
        and records.release_checksum_count == 1
        and records.audit_record_count == 3
        and records.audit_status == "accepted"
        and records.audit_recovery_record_count == 0
        and not side_effects.telegram_or_external_channel_publish
        and side_effects.scheduler_count_before == 9
        and side_effects.scheduler_count_after == 9
        and side_effects.goal_related_pubsub_topic_count == 0
        and not side_effects.secret_value_read_or_output
    )


def channel_evidence_identities_match(
    deployment: ChannelReleaseDeployment,
    acceptance: ChannelReleaseAcceptance,
) -> bool:
    return (
        deployment.project == acceptance.project
        and deployment.region == acceptance.region
        and deployment.cloud_run.revision == acceptance.cloud_run.revision
        and deployment.cloud_run.traffic_percent
        == acceptance.cloud_run.traffic_percent
        and deployment.cloud_run.iap_only_invoker
        == acceptance.cloud_run.iap_only_invoker
    )
