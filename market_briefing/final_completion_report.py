from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Final, Literal, TypeVar

from pydantic import BaseModel, ValidationError

from .errors import MarketBriefingError
from .final_completion_checks import (
    dashboard_deployment_complete,
    dashboard_operations_complete,
    final_regression_complete,
    phase17_admin_alert_complete,
    phase17_complete,
)
from .final_completion_models import (
    CompletionEvidencePaths,
    CompletionEvidencePayload,
    DashboardDeploymentCloseout,
    DashboardOperationsCloseout,
    FinalCompletionReportPayload,
    FinalRegressionCloseout,
    Phase15BBCloseout,
    Phase15BCCampaign,
    Phase15BDPlan,
    Phase17AdminAlertCloseout,
    Phase17Closeout,
    Phase17Plan,
    StatusEvidence,
)
from .final_completion_rendering import approval_candidates, render_markdown
from .final_completion_v3_scope import classify_v3_scope
from .jsonio import write_json_file


SCHEMA_VERSION: Final = "final_completion_report.v3"
DEFAULT_OUTPUT_DIR: Final = Path("outputs") / "final_completion_report"
ModelT = TypeVar("ModelT", bound=BaseModel)


class FinalCompletionReportError(MarketBriefingError):
    """Raised when completion evidence is missing, malformed, or contradictory."""


def generate_final_completion_report(
    *,
    evidence: CompletionEvidencePaths,
    date_kst: str,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> FinalCompletionReportPayload:
    _validate_date(date_kst)
    phase15bb = _read_evidence(evidence.phase15bb_closeout, Phase15BBCloseout)
    phase15bc = _read_evidence(evidence.phase15bc_campaign, Phase15BCCampaign)
    phase15bd_plan = _read_evidence(evidence.phase15bd_plan, Phase15BDPlan)
    dashboard_build = _read_evidence(evidence.dashboard_build, StatusEvidence)
    dashboard_readiness = _read_evidence(
        evidence.dashboard_readiness,
        StatusEvidence,
    )
    phase17_plan = _read_evidence(
        evidence.phase17_observability_plan,
        Phase17Plan,
    )
    _require_foundational_evidence(
        phase15bb=phase15bb,
        phase15bc=phase15bc,
        phase15bd_plan=phase15bd_plan,
        dashboard_build=dashboard_build,
        dashboard_readiness=dashboard_readiness,
        phase17_plan=phase17_plan,
    )

    completed_gates = [
        "phase15bb_cloud_native_closeout",
        "phase15bc_nine_briefing_campaign",
        "phase16_dashboard_cloud_build",
    ]
    pending_gates: list[str] = []
    _classify_final_gate(
        path=evidence.dashboard_deployment_report,
        gate="phase16_dashboard_cloud_run_deployment",
        model_type=DashboardDeploymentCloseout,
        is_complete=dashboard_deployment_complete,
        completed=completed_gates,
        pending=pending_gates,
    )
    current_completed, current_pending = classify_v3_scope(evidence)
    completed_gates.extend(current_completed)
    pending_gates.extend(current_pending)
    _classify_final_gate(
        path=evidence.phase17_closeout_report,
        gate="phase17_operational_closeout",
        model_type=Phase17Closeout,
        is_complete=phase17_complete,
        completed=completed_gates,
        pending=pending_gates,
    )
    _classify_final_gate(
        path=evidence.phase17_admin_alert_closeout_report,
        gate="phase17a_private_admin_alert_closeout",
        model_type=Phase17AdminAlertCloseout,
        is_complete=phase17_admin_alert_complete,
        completed=completed_gates,
        pending=pending_gates,
    )
    _classify_final_gate(
        path=evidence.dashboard_operations_closeout_report,
        gate="phase18_dashboard_operations_closeout",
        model_type=DashboardOperationsCloseout,
        is_complete=dashboard_operations_complete,
        completed=completed_gates,
        pending=pending_gates,
    )
    _classify_final_gate(
        path=evidence.final_regression_report,
        gate="final_regression_validation",
        model_type=FinalRegressionCloseout,
        is_complete=final_regression_complete,
        completed=completed_gates,
        pending=pending_gates,
    )
    status: Literal["IN_PROGRESS", "PASS"] = (
        "PASS" if not pending_gates else "IN_PROGRESS"
    )
    report: FinalCompletionReportPayload = {
        "schema_version": SCHEMA_VERSION,
        "phase": "final_completion_audit",
        "date_kst": date_kst,
        "status": status,
        "completed_gate_count": len(completed_gates),
        "pending_gate_count": len(pending_gates),
        "completed_gates": completed_gates,
        "pending_gates": pending_gates,
        "operator_approval_required": bool(pending_gates),
        "external_mutation_performed": False,
        "evidence": _evidence_payload(evidence),
        "next_approval_candidates": approval_candidates(pending_gates),
    }
    report_dir = (output_dir / date_kst).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "final_completion_report.json", report)
    (report_dir / "final_completion_report.md").write_text(
        render_markdown(report),
        encoding="utf-8",
    )
    return report


def _read_evidence(
    path: Path,
    model_type: type[ModelT],
) -> ModelT:
    try:
        payload = path.read_text(encoding="utf-8")
        return model_type.model_validate_json(payload)
    except OSError as exc:
        raise FinalCompletionReportError(
            f"Completion evidence is not readable: {path}"
        ) from exc
    except ValidationError as exc:
        raise FinalCompletionReportError(
            f"Completion evidence is malformed: {path}"
        ) from exc


def _validate_date(date_kst: str) -> None:
    try:
        date.fromisoformat(date_kst)
    except ValueError as exc:
        raise FinalCompletionReportError("date_kst must be YYYY-MM-DD.") from exc


def _require_foundational_evidence(
    *,
    phase15bb: Phase15BBCloseout,
    phase15bc: Phase15BCCampaign,
    phase15bd_plan: Phase15BDPlan,
    dashboard_build: StatusEvidence,
    dashboard_readiness: StatusEvidence,
    phase17_plan: Phase17Plan,
) -> None:
    requirements = (
        phase15bb.status == "PASS",
        phase15bb.safe_job_count == 9,
        not phase15bb.telegram_api_execution,
        phase15bc.briefing_count == 9,
        phase15bc.summary.overall_status == "PASS",
        phase15bc.summary.coverage_complete,
        phase15bc.summary.telegram_api_call_performed_count == 0,
        phase15bd_plan.summary.overall_status == "READY_FOR_OPERATOR_APPROVAL",
        dashboard_build.status == "PASS",
        dashboard_readiness.status == "READY_FOR_OPERATOR_APPROVAL",
        phase17_plan.status == "READY_FOR_APPROVAL",
        not phase17_plan.gcp_mutation_performed,
    )
    if not all(requirements):
        raise FinalCompletionReportError(
            "Foundational completion evidence is incomplete or contradictory."
        )


def _classify_final_gate(
    *,
    path: Path | None,
    gate: str,
    model_type: type[ModelT],
    is_complete: Callable[[ModelT], bool],
    completed: list[str],
    pending: list[str],
) -> None:
    if path is None:
        pending.append(gate)
        return
    evidence = _read_evidence(path, model_type)
    if is_complete(evidence):
        completed.append(gate)
        return
    pending.append(gate)


def _evidence_payload(evidence: CompletionEvidencePaths) -> CompletionEvidencePayload:
    return {
        "phase15bb_closeout": str(evidence.phase15bb_closeout.resolve()),
        "phase15bc_campaign": str(evidence.phase15bc_campaign.resolve()),
        "phase15bd_plan": str(evidence.phase15bd_plan.resolve()),
        "dashboard_build": str(evidence.dashboard_build.resolve()),
        "dashboard_readiness": str(evidence.dashboard_readiness.resolve()),
        "phase17_observability_plan": str(
            evidence.phase17_observability_plan.resolve()
        ),
        "phase15bd_rollout_report": _resolved_optional(
            evidence.phase15bd_rollout_report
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


def main(argv: list[str] | None = None) -> int:
    from .final_completion_cli import main as cli_main

    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
