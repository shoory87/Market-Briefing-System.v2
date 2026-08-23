from __future__ import annotations

from pathlib import Path

from .final_completion_models import (
    CompletionEvidencePaths,
    CompletionEvidencePayload,
)


def evidence_payload(
    evidence: CompletionEvidencePaths,
) -> CompletionEvidencePayload:
    return {
        "phase15bb_closeout": str(evidence.phase15bb_closeout.resolve()),
        "phase15bc_campaign": str(evidence.phase15bc_campaign.resolve()),
        "phase15bd_plan": str(evidence.phase15bd_plan.resolve()),
        "dashboard_build": str(evidence.dashboard_build.resolve()),
        "dashboard_readiness": str(evidence.dashboard_readiness.resolve()),
        "phase17_observability_plan": str(
            evidence.phase17_observability_plan.resolve()
        ),
        "dashboard_deployment_report": _resolved_optional(
            evidence.dashboard_deployment_report
        ),
        "phase17_closeout_report": _resolved_optional(
            evidence.phase17_closeout_report
        ),
        "phase17_admin_alert_closeout_report": _resolved_optional(
            evidence.phase17_admin_alert_closeout_report
        ),
        "dashboard_operations_closeout_report": _resolved_optional(
            evidence.dashboard_operations_closeout_report
        ),
        "final_regression_report": _resolved_optional(
            evidence.final_regression_report
        ),
        "phase19_window_report": _resolved_optional(
            evidence.phase19_window_report
        ),
        "phase19_security_report": _resolved_optional(
            evidence.phase19_security_report
        ),
        "publication_smoke_report": _resolved_optional(
            evidence.publication_smoke_report
        ),
        "instagram_smoke_report": _resolved_optional(
            evidence.instagram_smoke_report
        ),
        "youtube_smoke_report": _resolved_optional(
            evidence.youtube_smoke_report
        ),
        "subscriber_web_summary": _resolved_optional(
            evidence.subscriber_web_summary
        ),
        "subscriber_web_pilot_gate": _resolved_optional(
            evidence.subscriber_web_pilot_gate
        ),
        "subscriber_freshness_closeout": _resolved_optional(
            evidence.subscriber_freshness_closeout
        ),
        "channel_release_deployment": _resolved_optional(
            evidence.channel_release_deployment
        ),
        "channel_release_acceptance": _resolved_optional(
            evidence.channel_release_acceptance
        ),
    }


def _resolved_optional(path: Path | None) -> str | None:
    return str(path.resolve()) if path is not None else None
