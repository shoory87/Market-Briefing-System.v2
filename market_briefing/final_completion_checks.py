from __future__ import annotations

from .final_completion_models import (
    DashboardDeploymentCloseout,
    DashboardOperationsCloseout,
    FinalRegressionCloseout,
    Phase15BDCloseout,
    Phase17AdminAlertCloseout,
    Phase17Closeout,
)


def phase15bd_complete(evidence: Phase15BDCloseout) -> bool:
    return (
        evidence.status == "PASS"
        and evidence.business_day_count == 3
        and evidence.target_live_send_count == 9
        and not evidence.issue_codes
        and not evidence.gcp_mutation_performed
        and not evidence.telegram_api_execution
    )


def dashboard_deployment_complete(
    evidence: DashboardDeploymentCloseout,
) -> bool:
    return (
        evidence.status == "PASS"
        and evidence.iap_enabled
        and not evidence.public_access
        and evidence.single_admin_iap_access
        and evidence.custom_oauth_configured
    )


def phase17_complete(evidence: Phase17Closeout) -> bool:
    return (
        evidence.status == "PASS"
        and evidence.metric_count == 5
        and evidence.alert_policy_count == 5
        and evidence.enabled_alert_policy_count == 5
        and evidence.notification_channel_bound_count == 5
        and evidence.lifecycle_matches_recommendation
        and not evidence.issues
    )


def phase17_admin_alert_complete(
    evidence: Phase17AdminAlertCloseout,
) -> bool:
    return (
        evidence.status == "PASS"
        and evidence.public_principal_count == 0
        and evidence.alert_policy_count == 5
        and evidence.enabled_alert_policy_count == 5
        and evidence.notification_channel_bound_count == 5
        and evidence.private_admin_alert_sent
        and evidence.duplicate_alert_blocked
        and evidence.telegram_api_call_count == 1
    )


def dashboard_operations_complete(
    evidence: DashboardOperationsCloseout,
) -> bool:
    return (
        evidence.status == "PASS"
        and evidence.operations_enabled
        and evidence.custom_role_bound
        and evidence.audit_create_only
        and evidence.public_principal_count == 0
        and evidence.iap_only_invoker
        and evidence.cloud_run_job_count == 9
        and evidence.non_core_live_count == 0
        and evidence.two_step_confirmation_pass
        and evidence.audit_log_pass
        and evidence.duplicate_send_guard_pass
        and evidence.authenticated_pc_mobile_qa_pass
        and evidence.sample_operation_pass
        and evidence.safety_restore_pass
    )


def final_regression_complete(evidence: FinalRegressionCloseout) -> bool:
    return (
        evidence.status == "PASS"
        and evidence.unittest_passed
        and evidence.unittest_count > 0
        and evidence.sample_validation_passed
        and evidence.eval_passed
        and evidence.eval_case_count >= 70
        and evidence.collector_readiness_passed
        and evidence.collector_ready_count >= 21
        and evidence.documentation_sync_passed
    )
