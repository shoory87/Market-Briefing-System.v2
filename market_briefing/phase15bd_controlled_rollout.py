from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .phase15bd_checks import (
    Phase15BDEvidence,
    build_phase15bd_checks,
)
from .phase15bd_rendering import render_phase15bd_plan


PHASE15BD_REPORT_SCHEMA_VERSION: Final = (
    "phase15bd_controlled_production_rollout_plan.v1"
)
PHASE15BD_DEFAULT_OUTPUT_DIR: Final = (
    Path("outputs") / "phase15bd_controlled_production_rollout"
)
PHASE15BD_TARGET_BRIEFINGS: Final = (
    "morning_intraday_briefing",
    "afternoon_briefing",
    "closing_briefing",
)
PHASE15BD_MONITORING_BUSINESS_DAYS: Final = 3


class Phase15BDControlledRolloutError(MarketBriefingError):
    """Raised when Phase 15BD planning inputs cannot be parsed safely."""


@dataclass(frozen=True, slots=True)
class Phase15BDPlanRequest:
    date_kst: str
    phase15bb_closeout_report_path: Path
    phase15bc_report_path: Path
    phase15i_report_path: Path
    output_dir: Path


def generate_phase15bd_controlled_rollout_plan(
    request: Phase15BDPlanRequest,
) -> dict[str, Any]:
    rollout_date = _parse_date(request.date_kst, field="date_kst")
    campaign = load_json_file(request.phase15bc_report_path)
    closeout = load_json_file(request.phase15bb_closeout_report_path)
    security = load_json_file(request.phase15i_report_path)
    campaign_date = _payload_date(campaign, field="phase15bc.date_kst")
    closeout_date = _payload_date(closeout, field="phase15bb.date_kst")
    security_date = _payload_date(security, field="phase15i.date_kst")
    checks = build_phase15bd_checks(
        Phase15BDEvidence(
            campaign=campaign,
            closeout=closeout,
            closeout_report_path=request.phase15bb_closeout_report_path,
            security=security,
            campaign_date=campaign_date,
            closeout_date=closeout_date,
            security_date=security_date,
            rollout_date=rollout_date,
        )
    )
    summary = _summary(checks)
    report_dir = request.output_dir / request.date_kst
    report: dict[str, Any] = {
        "schema_version": PHASE15BD_REPORT_SCHEMA_VERSION,
        "phase": "phase15bd_controlled_production_rollout_plan",
        "date_kst": request.date_kst,
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "inputs": {
            "phase15bb_closeout_report": str(request.phase15bb_closeout_report_path),
            "phase15bc_report": str(request.phase15bc_report_path),
            "phase15i_report": str(request.phase15i_report_path),
        },
        "target_briefing_types": list(PHASE15BD_TARGET_BRIEFINGS),
        "checks": checks,
        "monitoring_policy": {
            "business_days": PHASE15BD_MONITORING_BUSINESS_DAYS,
            "one_day_at_a_time": True,
            "daily_strict_verification_required": True,
            "restore_dry_run_after_each_day": True,
            "abort_on_any_fail": True,
            "steady_state_promotion_requires_all_days_pass": True,
        },
        "operator_approval_policy": {
            "operator_approval_required": True,
            "approved_by_this_report": False,
            "this_cli_executes_gcp": False,
            "this_cli_executes_telegram_api": False,
            "broad_live_allowed": False,
            "next_allowed_step": (
                "request_core3_day1_operator_approval"
                if summary["evidence_ready"]
                else "resolve_evidence_gaps"
            ),
        },
        "execution_policy": {
            "daily_execution_tool": "phase15ae-limited-live-rollout-plan",
            "target_scope": "core_3_only",
            "non_target_telegram_mode": "dry_run",
            "after_hours_conditional_policy_unchanged": True,
            "duplicate_blocking_required": True,
            "rollback_after_each_window": True,
        },
        "artifacts": {
            "report_json": str(
                report_dir / "phase15bd_controlled_production_rollout_plan.json"
            ),
            "report_md": str(
                report_dir / "phase15bd_controlled_production_rollout_plan.md"
            ),
        },
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(Path(report["artifacts"]["report_json"]), report)
    Path(report["artifacts"]["report_md"]).write_text(
        render_phase15bd_plan(report),
        encoding="utf-8",
    )
    return report


def _summary(checks: list[dict[str, Any]]) -> dict[str, Any]:
    statuses = [str(check["status"]) for check in checks]
    if "FAIL" in statuses:
        overall_status = "FAIL"
    elif "NEEDS_REVIEW" in statuses:
        overall_status = "NEEDS_REVIEW"
    else:
        overall_status = "READY_FOR_OPERATOR_APPROVAL"
    return {
        "overall_status": overall_status,
        "evidence_ready": overall_status == "READY_FOR_OPERATOR_APPROVAL",
        "status_counts": {
            status: statuses.count(status) for status in ("PASS", "NEEDS_REVIEW", "FAIL")
        },
        "issue_count": sum(len(check["issues"]) for check in checks),
    }


def _payload_date(payload: dict[str, Any], *, field: str) -> date:
    return _parse_date(str(payload.get("date_kst", "")), field=field)


def _parse_date(value: str, *, field: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise Phase15BDControlledRolloutError(
            f"{field} must use canonical YYYY-MM-DD"
        ) from exc
    if parsed.isoformat() != value:
        raise Phase15BDControlledRolloutError(
            f"{field} must use canonical YYYY-MM-DD"
        )
    return parsed
