from __future__ import annotations

from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file


PHASE15AG_REPORT_SCHEMA_VERSION = "phase15ag_provider_capacity_decision.v1"
PHASE15AG_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15ag_provider_capacity_decision"
PHASE15AG_STAGE = "phase15ag_provider_timeout_capacity_decision"
PHASE15AG_DEFAULT_MORNING_PHASE15H_REPORT = Path(
    "outputs/phase15af_morning_intraday_smoke/2026-06-29/"
    "phase15h_first_window_verification_report.json"
)
PHASE15AG_DEFAULT_MORNING_PHASE15I_REPORT = Path(
    "outputs/phase15af_morning_intraday_smoke/2026-06-29/"
    "phase15i_pre_live_security_gate_report.json"
)
PHASE15AG_DEFAULT_AFTERNOON_PHASE15H_REPORT = Path(
    "outputs/phase15af_afternoon_smoke_success/2026-06-29/"
    "phase15h_first_window_verification_report.json"
)
PHASE15AG_DEFAULT_AFTERNOON_PHASE15I_REPORT = Path(
    "outputs/phase15af_afternoon_smoke_success/2026-06-29/"
    "phase15i_pre_live_security_gate_report.json"
)


class Phase15AGProviderCapacityDecisionError(MarketBriefingError):
    """Raised when Phase 15AG decision planning cannot be prepared."""


def generate_phase15ag_provider_capacity_decision(
    *,
    date_kst: str,
    morning_phase15h_report_path: Path,
    morning_phase15i_report_path: Path,
    afternoon_phase15h_report_path: Path,
    afternoon_phase15i_report_path: Path,
    output_dir: Path,
    target_llm_timeout_seconds: int = 120,
    restore_llm_timeout_seconds: int = 60,
) -> dict[str, Any]:
    resolved_date = date_kst.strip()
    if not resolved_date:
        raise Phase15AGProviderCapacityDecisionError("date_kst is required for Phase 15AG.")
    if target_llm_timeout_seconds < 1 or restore_llm_timeout_seconds < 1:
        raise Phase15AGProviderCapacityDecisionError("LLM timeout seconds must be positive.")

    evidences = [
        _evidence(
            briefing_type="morning_intraday_briefing",
            phase15h_path=morning_phase15h_report_path,
            phase15i_path=morning_phase15i_report_path,
        ),
        _evidence(
            briefing_type="afternoon_briefing",
            phase15h_path=afternoon_phase15h_report_path,
            phase15i_path=afternoon_phase15i_report_path,
        ),
    ]
    evidence_ready = all(item["status"] == "PASS" for item in evidences)
    overall_status = "READY_FOR_LIMITED_LIVE_PLAN" if evidence_ready else "NEEDS_REVIEW"
    next_allowed_step = (
        "generate_guarded_limited_live_rollout_plan"
        if evidence_ready
        else "repair_evidence_before_rollout"
    )
    report_dir = output_dir / resolved_date
    summary = {
        "overall_status": overall_status,
        "evidence_ready": evidence_ready,
        "pass_evidence_count": sum(1 for item in evidences if item["status"] == "PASS"),
        "needs_review_count": sum(1 for item in evidences if item["status"] == "NEEDS_REVIEW"),
        "gcp_execution": False,
        "telegram_api_execution": False,
        "broad_live_telegram_closed": True,
    }
    report = {
        "schema_version": PHASE15AG_REPORT_SCHEMA_VERSION,
        "phase": PHASE15AG_STAGE,
        "date_kst": resolved_date,
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "evidence": evidences,
        "timeout_policy": {
            "target_llm_timeout_seconds": target_llm_timeout_seconds,
            "restore_llm_timeout_seconds": restore_llm_timeout_seconds,
            "recommended_target_env": f"LLM_TIMEOUT_SECONDS={target_llm_timeout_seconds}",
            "restore_env": f"LLM_TIMEOUT_SECONDS={restore_llm_timeout_seconds}",
            "reason": (
                "The Phase 15AF afternoon smoke passed only after raising the execution "
                "LLM timeout to 120 seconds while keeping Telegram in dry_run."
            ),
        },
        "decision": {
            "next_allowed_step": next_allowed_step,
            "generate_limited_live_plan_only": evidence_ready,
            "live_execution_allowed_by_this_report": False,
            "broad_live_allowed_by_this_report": False,
            "operator_approval_required": True,
            "keep_default_jobs_dry_run": True,
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15ag_provider_capacity_decision.json"),
            "report_md": str(report_dir / "phase15ag_provider_capacity_decision.md"),
        },
    }
    _write_artifacts(report_dir=report_dir, report=report)
    return report


def _evidence(
    *,
    briefing_type: str,
    phase15h_path: Path,
    phase15i_path: Path,
) -> dict[str, Any]:
    phase15h = _load_report(phase15h_path)
    phase15i = _load_report(phase15i_path)
    phase15h_summary = _summary(phase15h)
    phase15i_summary = _summary(phase15i)
    issues: list[dict[str, str]] = []
    if phase15h_summary.get("overall_status") != "PASS":
        issues.append(
            {
                "category": "phase15h_not_pass",
                "message": str(phase15h_summary.get("overall_status", "")),
            }
        )
    if int(phase15h_summary.get("telegram_api_call_performed_count", 0) or 0) != 0:
        issues.append({"category": "dry_run_telegram_api_call", "message": briefing_type})
    if int(phase15h_summary.get("provider_limit_blocked_count", 0) or 0) != 0:
        issues.append({"category": "provider_limit_blocked", "message": briefing_type})
    if phase15i_summary.get("overall_status") != "PASS":
        issues.append(
            {
                "category": "phase15i_not_pass",
                "message": str(phase15i_summary.get("overall_status", "")),
            }
        )
    if int(phase15i_summary.get("secret_finding_count", 0) or 0) != 0:
        issues.append({"category": "secret_findings_present", "message": briefing_type})
    return {
        "briefing_type": briefing_type,
        "status": "PASS" if not issues else "NEEDS_REVIEW",
        "phase15h_report": str(phase15h_path),
        "phase15i_report": str(phase15i_path),
        "phase15h_overall_status": str(phase15h_summary.get("overall_status", "")),
        "phase15i_overall_status": str(phase15i_summary.get("overall_status", "")),
        "telegram_api_call_performed_count": int(
            phase15h_summary.get("telegram_api_call_performed_count", 0) or 0
        ),
        "provider_limit_blocked_count": int(
            phase15h_summary.get("provider_limit_blocked_count", 0) or 0
        ),
        "issues": issues,
    }


def _load_report(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"summary": {"overall_status": "MISSING"}, "_missing": True}
    report = load_json_file(path)
    return report if isinstance(report, dict) else {"summary": {"overall_status": "INVALID"}}


def _summary(report: dict[str, Any]) -> dict[str, Any]:
    summary = report.get("summary", {})
    return summary if isinstance(summary, dict) else {}


def _write_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15ag_provider_capacity_decision.json", report)
    (report_dir / "phase15ag_provider_capacity_decision.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )


def _render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    timeout = report["timeout_policy"]
    lines = [
        "# Phase 15AG Provider Capacity Decision",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- evidence_ready: `{summary['evidence_ready']}`",
        f"- broad_live_telegram_closed: `{summary['broad_live_telegram_closed']}`",
        "",
        "## Timeout Policy",
        "",
        f"- target: `LLM_TIMEOUT_SECONDS={timeout['target_llm_timeout_seconds']}`",
        f"- restore: `LLM_TIMEOUT_SECONDS={timeout['restore_llm_timeout_seconds']}`",
        f"- reason: {timeout['reason']}",
        "",
        "## Evidence",
        "",
        "| Briefing | Status | Phase 15H | Phase 15I | Provider blocks | Telegram API calls |",
        "|---|---|---|---|---:|---:|",
    ]
    for item in report["evidence"]:
        lines.append(
            "| {briefing} | {status} | {h_status} | {i_status} | {provider} | {telegram} |".format(
                briefing=item["briefing_type"],
                status=item["status"],
                h_status=item["phase15h_overall_status"],
                i_status=item["phase15i_overall_status"],
                provider=item["provider_limit_blocked_count"],
                telegram=item["telegram_api_call_performed_count"],
            )
        )
    lines.extend(
        [
            "",
            "## Decision",
            "",
            f"- next_allowed_step: `{report['decision']['next_allowed_step']}`",
            "- Broad scheduled Telegram live remains closed.",
            "- This report does not execute GCP or Telegram API calls.",
            "",
        ]
    )
    return "\n".join(lines)
