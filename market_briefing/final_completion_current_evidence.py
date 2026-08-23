from __future__ import annotations

from pathlib import Path

from .final_completion_models import CompletionEvidencePaths


def current_completion_evidence(
    project_root: Path,
    *,
    date_kst: str,
) -> CompletionEvidencePaths:
    root = project_root
    return CompletionEvidencePaths(
        phase15bb_closeout=root
        / "outputs/phase15bb_cloud_task_retry/2026-07-24/phase15bb_closeout_report.json",
        phase15bc_campaign=root
        / "outputs/phase15bc_nine_briefing_campaign/2026-07-20/phase15bc_nine_briefing_campaign_report.json",
        phase15bd_plan=root
        / "outputs/phase15bd_controlled_production_rollout/2026-07-27/phase15bd_controlled_production_rollout_plan.json",
        dashboard_build=root
        / "outputs/dashboard_v1_deployment/2026-07-24/dashboard_build_report.json",
        dashboard_readiness=root
        / "outputs/dashboard_v1_deployment/2026-07-24/dashboard_deploy_readiness_report.json",
        phase17_observability_plan=root
        / "outputs/phase17_observability_plan/2026-07-25/phase17_observability_plan.json",
        phase15bd_rollout_report=root
        / "outputs/phase15bd_controlled_production_rollout/2026-07-29/phase15bd_rollout_report.json",
        dashboard_deployment_report=root
        / "outputs/dashboard_v1_deployment/2026-07-24/dashboard_deployment_report.json",
        phase17_closeout_report=root
        / "outputs/phase17_observability_closeout/2026-07-25/phase17_closeout_report.json",
        phase17_admin_alert_closeout_report=root
        / "outputs/phase17_admin_alert_closeout/2026-07-25/phase17_admin_alert_closeout_report.json",
        dashboard_operations_closeout_report=root
        / "outputs/phase18_dashboard_operations_closeout/2026-07-25/dashboard_operations_closeout_report.json",
        final_regression_report=root
        / "outputs"
        / "final_regression_closeout"
        / date_kst
        / "final_regression_report.json",
        phase19_window_report=root
        / "outputs/phase15ab_limited_scheduled_dry_run_batch/2026-08-10/phase15h_first_window_verification_report.json",
        phase19_security_report=root
        / "outputs/phase15ab_limited_scheduled_dry_run_batch/2026-08-10/phase15i_pre_live_security_gate_report.json",
        publication_smoke_report=root
        / "output/pdf/phase20-dashboard-publication-foundation/container-smoke-report.json",
        instagram_smoke_report=root
        / "output/instagram/phase21-instagram-package/instagram-phase-b-container-smoke.json",
        youtube_smoke_report=root
        / "output/youtube/phase22-youtube-review-package/youtube-phase-c-container-smoke.json",
        subscriber_web_summary=root
        / "output/subscriber-web/verification-summary.json",
        subscriber_web_pilot_gate=root
        / "output/subscriber-web/stage6-pilot-rollout-gate.json",
        subscriber_freshness_closeout=root
        / "output/subscriber-web/subscriber-freshness-pilot-closeout-20260822.json",
        channel_release_deployment=root
        / "output/channel-release-queue/channel-release-queue-deployment-20260823.json",
        channel_release_acceptance=root
        / "output/channel-release-queue/channel-release-queue-production-acceptance-20260823.json",
    )
