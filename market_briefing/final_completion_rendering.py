from __future__ import annotations

from .final_completion_models import FinalCompletionReportPayload


def approval_candidates(pending_gates: list[str]) -> list[str]:
    candidates: list[str] = []
    if "phase16_dashboard_cloud_run_deployment" in pending_gates:
        candidates.append("Complete the Phase 16 private Dashboard deployment")
    if "phase17_operational_closeout" in pending_gates:
        candidates.append(
            "Complete Phase 17 alert policies and private channel binding"
        )
    if "phase17a_private_admin_alert_closeout" in pending_gates:
        candidates.append("Approve Phase 17A private admin Telegram Secret and IAM")
    if "phase18_dashboard_operations_closeout" in pending_gates:
        candidates.append("Approve Phase 18 minimal operation IAM and enablement")
    if "phase15bd_controlled_production_rollout" in pending_gates:
        candidates.append("Complete the core-3 three-business-day rollout")
    if "final_regression_validation" in pending_gates:
        candidates.append("Run final regression and documentation sync audit")
    if "phase19_core3_operational_closeout" in pending_gates:
        candidates.append("Provide Phase 19 strict 3/3 and security evidence")
    if "phase20_publication_package" in pending_gates:
        candidates.append("Verify the Phase 20 publication package")
    if "phase21_instagram_package" in pending_gates:
        candidates.append("Verify the Phase 21 Instagram review package")
    if "phase22_youtube_package" in pending_gates:
        candidates.append("Verify the Phase 22 YouTube review package")
    if "phase23_subscriber_web_runapp_pilot" in pending_gates:
        candidates.append("Verify the Phase 23 run.app pilot")
    if "subscriber_freshness_pilot_closeout" in pending_gates:
        candidates.append("Close the expired Subscriber Freshness pilot")
    if "channel_release_queue_deployment" in pending_gates:
        candidates.append("Verify the channel-release queue deployment")
    if "channel_release_queue_production_acceptance" in pending_gates:
        candidates.append("Run channel-release production acceptance")
    return candidates


def render_markdown(report: FinalCompletionReportPayload) -> str:
    completed = "\n".join(f"- [x] `{gate}`" for gate in report["completed_gates"])
    pending = "\n".join(f"- [ ] `{gate}`" for gate in report["pending_gates"])
    conclusion = (
        "프로젝트 완료: PASS"
        if report["status"] == "PASS"
        else "프로젝트는 아직 완료로 판정할 수 없습니다."
    )
    return "\n".join(
        [
            "# Final Completion Report",
            "",
            f"- status: `{report['status']}`",
            f"- date KST: `{report['date_kst']}`",
            f"- completed gates: `{report['completed_gate_count']}`",
            f"- pending gates: `{report['pending_gate_count']}`",
            "- external mutation performed by this audit: `false`",
            "",
            "## Completed",
            "",
            completed or "- none",
            "",
            "## Pending",
            "",
            pending or "- none",
            "",
            conclusion,
            "",
        ]
    )
