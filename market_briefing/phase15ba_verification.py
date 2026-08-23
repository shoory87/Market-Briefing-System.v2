from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file


PHASE15BA_VERIFICATION_SCHEMA_VERSION = "phase15ba_scheduled_closing_verification.v1"


class Phase15BAVerificationError(MarketBriefingError):
    """Raised when Phase 15BA verification inputs are invalid."""


@dataclass(frozen=True, slots=True)
class Phase15BAVerificationRequest:
    plan_path: Path
    manifest_dir: Path
    output_dir: Path
    strict_after_window: bool


def generate_phase15ba_verification_report(
    request: Phase15BAVerificationRequest,
) -> dict[str, Any]:
    plan = load_json_file(request.plan_path)
    date_kst = str(plan.get("date_kst", ""))
    if not date_kst:
        raise Phase15BAVerificationError("Phase 15BA plan is missing date_kst")
    candidates = _scheduled_candidates(request.manifest_dir, date_kst)
    if len(candidates) != 1:
        issues = ["scheduled_namespace_missing"] if not candidates else ["scheduled_namespace_ambiguous"]
        status = "FAIL" if request.strict_after_window else "NEEDS_REVIEW"
        report = _empty_report(date_kst=date_kst, status=status, issue_codes=issues)
    else:
        report = _evaluate_namespace(plan=plan, scheduled_path=candidates[0])
    report["strict_after_window"] = request.strict_after_window
    _write_report(request.output_dir / date_kst, report)
    return report


def _scheduled_candidates(root: Path, date_kst: str) -> list[Path]:
    start = datetime.fromisoformat(f"{date_kst}T16:19:00").replace(
        tzinfo=ZoneInfo("Asia/Seoul")
    )
    end = datetime.fromisoformat(f"{date_kst}T16:35:00").replace(
        tzinfo=ZoneInfo("Asia/Seoul")
    )
    candidates: list[Path] = []
    for path in root.rglob("scheduled_job_run_manifest.json"):
        data = load_json_file(path)
        if data.get("briefing_type") != "closing_briefing" or data.get("date_kst") != date_kst:
            continue
        started = _parse_utc(str(data.get("started_at_utc", "")))
        if started is not None and start <= started.astimezone(ZoneInfo("Asia/Seoul")) <= end:
            candidates.append(path)
    return candidates


def _parse_utc(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _evaluate_namespace(*, plan: dict[str, Any], scheduled_path: Path) -> dict[str, Any]:
    namespace = scheduled_path.parent
    scheduled = load_json_file(scheduled_path)
    required = {
        "quality": "quality_review.json",
        "analyst": "analyst_review.json",
        "final": "final_briefing.json",
        "trace": "llm_trace.json",
        "telegram": "telegram_send_manifest.json",
        "durable": "durable_output_manifest.json",
    }
    missing = [filename for filename in required.values() if not (namespace / filename).is_file()]
    if missing:
        return _empty_report(
            date_kst=str(plan["date_kst"]),
            status="FAIL",
            issue_codes=["required_artifact_missing"],
        )
    quality = load_json_file(namespace / required["quality"])
    analyst = load_json_file(namespace / required["analyst"])
    final = load_json_file(namespace / required["final"])
    trace = load_json_file(namespace / required["trace"])
    telegram = load_json_file(namespace / required["telegram"])
    durable = load_json_file(namespace / required["durable"])
    issues = _runtime_issues(plan, scheduled)
    issues.extend(_quality_issues(quality, analyst, final))
    issues.extend(_delivery_issues(telegram, durable))
    calls = list(trace.get("calls", []))
    success_count = sum(1 for call in calls if call.get("status") == "success")
    error_count = len(calls) - success_count
    budget = int(plan["target"]["llm_run_call_budget"])
    if len(calls) > budget:
        issues.append("llm_call_budget_exceeded")
    if success_count < 4:
        issues.append("llm_success_path_incomplete")
    summary = {
        "overall_status": "PASS" if not issues else "FAIL",
        "namespace": str(namespace),
        "quality_score": int(quality.get("quality_score", 0)),
        "professional_quality_score": int(
            quality.get("professional_quality", {}).get("score", 0)
        ),
        "analyst_review_score": int(analyst.get("professional_quality_score", 0)),
        "final_parts": len(final.get("parts", [])),
        "max_parts": int(final.get("max_parts", 0)),
        "llm_call_count": len(calls),
        "llm_success_count": success_count,
        "llm_error_count": error_count,
        "llm_error_categories": sorted(
            {
                str(call.get("error_category"))
                for call in calls
                if call.get("error_category")
            }
        ),
        "telegram_api_call_performed": bool(telegram.get("api_call_performed")),
        "telegram_live_send_confirmed": bool(telegram.get("live_send_confirmed")),
        "durable_file_count": int(durable.get("file_count", 0)),
    }
    return {
        "schema_version": PHASE15BA_VERIFICATION_SCHEMA_VERSION,
        "phase": "phase15ba_scheduled_closing_verification",
        "date_kst": plan["date_kst"],
        "summary": summary,
        "issue_codes": sorted(set(issues)),
        "gcp_execution": False,
        "telegram_api_execution": False,
    }


def _runtime_issues(plan: dict[str, Any], scheduled: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    expected_budget = int(plan["target"]["llm_run_call_budget"])
    checks = (
        (scheduled.get("status") == "completed", "scheduled_status_not_completed"),
        (scheduled.get("schedule_due") is True, "scheduled_not_due"),
        (scheduled.get("llm_mode") == "live", "scheduled_llm_mode_mismatch"),
        (scheduled.get("llm_run_call_budget") == expected_budget, "scheduled_budget_mismatch"),
        (scheduled.get("telegram_mode") == "dry_run", "scheduled_telegram_mode_mismatch"),
        (not scheduled.get("errors"), "scheduled_errors_present"),
    )
    issues.extend(code for passed, code in checks if not passed)
    return issues


def _quality_issues(
    quality: dict[str, Any],
    analyst: dict[str, Any],
    final: dict[str, Any],
) -> list[str]:
    professional = quality.get("professional_quality", {})
    issues: list[str] = []
    checks = (
        (int(quality.get("quality_score", 0)) >= 85, "quality_score_below_85"),
        (int(professional.get("score", 0)) >= 88, "professional_score_below_88"),
        (not professional.get("issue_codes"), "professional_issues_present"),
        (not quality.get("block_issues"), "quality_blocks_present"),
        (not quality.get("warn_issues"), "quality_warnings_present"),
        (int(analyst.get("professional_quality_score", 0)) >= 88, "analyst_score_below_88"),
        (analyst.get("passed") is True, "analyst_review_failed"),
        (not analyst.get("issue_codes"), "analyst_issues_present"),
        (0 < len(final.get("parts", [])) <= int(final.get("max_parts", 0)), "final_parts_invalid"),
    )
    issues.extend(code for passed, code in checks if not passed)
    return issues


def _delivery_issues(telegram: dict[str, Any], durable: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    checks = (
        (telegram.get("send_mode") == "dry_run", "telegram_send_mode_not_dry_run"),
        (telegram.get("api_call_performed") is False, "telegram_api_call_performed"),
        (telegram.get("live_send_confirmed") is False, "telegram_live_send_confirmed"),
        (not telegram.get("attempts"), "telegram_attempts_present"),
        (durable.get("status") == "completed", "durable_output_not_completed"),
        (not durable.get("errors"), "durable_output_errors_present"),
    )
    issues.extend(code for passed, code in checks if not passed)
    return issues


def _empty_report(*, date_kst: str, status: str, issue_codes: list[str]) -> dict[str, Any]:
    return {
        "schema_version": PHASE15BA_VERIFICATION_SCHEMA_VERSION,
        "phase": "phase15ba_scheduled_closing_verification",
        "date_kst": date_kst,
        "summary": {
            "overall_status": status,
            "quality_score": 0,
            "professional_quality_score": 0,
            "analyst_review_score": 0,
            "llm_call_count": 0,
            "llm_error_count": 0,
            "telegram_api_call_performed": False,
        },
        "issue_codes": issue_codes,
        "gcp_execution": False,
        "telegram_api_execution": False,
    }


def _write_report(report_dir: Path, report: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15ba_scheduled_closing_verification_report.json", report)
    summary = report["summary"]
    (report_dir / "phase15ba_scheduled_closing_verification_report.md").write_text(
        "\n".join(
            [
                "# Phase 15BA Scheduled Closing Verification",
                "",
                f"- Status: `{summary['overall_status']}`",
                f"- Quality: `{summary['quality_score']}`",
                f"- Professional: `{summary['professional_quality_score']}`",
                f"- Analyst review: `{summary['analyst_review_score']}`",
                f"- Telegram API call: `{summary['telegram_api_call_performed']}`",
                f"- Issues: `{', '.join(report['issue_codes']) or 'none'}`",
                "",
            ]
        ),
        encoding="utf-8",
    )
