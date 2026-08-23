from __future__ import annotations

from pathlib import Path
from typing import Any

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file


PHASE15AA_REPORT_SCHEMA_VERSION = "phase15aa_live_approval_checklist.v1"
PHASE15AA_DEFAULT_OUTPUT_DIR = Path("outputs") / "phase15aa_live_approval_checklist"
PHASE15AA_STAGE = "phase15aa_broad_live_approval_checklist"
PHASE15AA_DEFAULT_PHASE15H_REPORTS = (
    Path("outputs/phase15u_afternoon_e2e_retry/2026-06-18/phase15h_first_window_verification_report.json"),
    Path("outputs/phase15v_closing_e2e_retry/2026-06-18/phase15h_first_window_verification_report.json"),
    Path("outputs/phase15z_afternoon_intraday_rerun_pass/2026-06-18/phase15h_first_window_verification_report.json"),
)
PHASE15AA_DEFAULT_PHASE15I_REPORTS = (
    Path("outputs/phase15u_afternoon_e2e_retry/2026-06-18/phase15i_pre_live_security_gate_report.json"),
    Path("outputs/phase15v_closing_e2e_retry/2026-06-18/phase15i_pre_live_security_gate_report.json"),
    Path("outputs/phase15z_afternoon_intraday_rerun_pass/2026-06-18/phase15i_pre_live_security_gate_report.json"),
)
PHASE15AA_DEFAULT_SAMPLE_RUN_DIR = Path("outputs/phase15y_no_network_verification_final/2026-06-18")

REQUIRED_SINGLE_SMOKE_BRIEFINGS = (
    "afternoon_briefing",
    "closing_briefing",
    "afternoon_intraday_briefing",
)
OPERATING_BRIEFING_TYPES = (
    "morning_briefing",
    "morning_intraday_briefing",
    "afternoon_briefing",
    "afternoon_intraday_briefing",
    "closing_briefing",
    "weekend_news_briefing",
    "weekly_strategy_report",
    "monthly_strategy_report",
    "after_hours_briefing",
)


class Phase15AALiveApprovalChecklistError(MarketBriefingError):
    """Raised when Phase 15AA approval checklist cannot be prepared."""


def generate_phase15aa_live_approval_checklist(
    *,
    phase15h_report_paths: list[Path],
    phase15i_report_paths: list[Path],
    sample_run_dir: Path,
    output_dir: Path,
    date_kst: str | None = None,
) -> dict[str, Any]:
    phase15h_reports = [_load_report(path) for path in phase15h_report_paths]
    phase15i_reports = [_load_report(path) for path in phase15i_report_paths]
    resolved_date = date_kst or _date_from_reports(phase15h_reports + phase15i_reports) or "unknown-date"

    checks = [
        _phase15h_evidence_check(phase15h_report_paths, phase15h_reports),
        _phase15i_security_check(phase15i_report_paths, phase15i_reports),
        _sample_no_network_check(sample_run_dir),
        _single_smoke_coverage_check(phase15h_reports),
        _live_transition_boundary_check(),
    ]
    evidence_ready = all(check["status"] == "PASS" for check in checks[:-1])
    overall_status = "NEEDS_OPERATOR_APPROVAL" if evidence_ready else "NEEDS_REVIEW"
    summary = {
        "overall_status": overall_status,
        "evidence_ready": evidence_ready,
        "operator_approval_required": True,
        "live_transition_allowed_by_this_report": False,
        "check_count": len(checks),
        "pass_count": sum(1 for check in checks if check["status"] == "PASS"),
        "needs_review_count": sum(1 for check in checks if check["status"] == "NEEDS_REVIEW"),
        "fail_count": sum(1 for check in checks if check["status"] == "FAIL"),
        "telegram_api_execution": False,
        "gcp_execution": False,
    }
    report_dir = output_dir / resolved_date
    report = {
        "schema_version": PHASE15AA_REPORT_SCHEMA_VERSION,
        "phase": PHASE15AA_STAGE,
        "date_kst": resolved_date,
        "network_execution": False,
        "gcp_execution": False,
        "telegram_api_execution": False,
        "summary": summary,
        "inputs": {
            "phase15h_reports": [str(path) for path in phase15h_report_paths],
            "phase15i_reports": [str(path) for path in phase15i_report_paths],
            "sample_run_dir": str(sample_run_dir),
        },
        "checks": checks,
        "required_operator_decision": {
            "broad_scheduled_telegram_live": "closed_until_explicit_approval",
            "requires_deliberate_redeploy": True,
            "this_report_does_not_enable_live": True,
            "telegram_mode_required_before_approval": "dry_run",
            "next_step_if_approved": (
                "Generate and review a separate live deployment plan that changes "
                "TELEGRAM_MODE to live only after operator approval."
            ),
        },
        "artifacts": {
            "report_json": str(report_dir / "phase15aa_live_approval_checklist.json"),
            "report_md": str(report_dir / "phase15aa_live_approval_checklist.md"),
            "precheck_script": str(report_dir / "gcloud_14_broad_live_precheck.dry_run.ps1"),
        },
    }
    _write_artifacts(report_dir=report_dir, report=report)
    return report


def _load_report(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "schema_version": "missing_report",
            "date_kst": "",
            "_local_path": str(path),
            "_missing": True,
        }
    report = load_json_file(path)
    if not isinstance(report, dict):
        return {
            "schema_version": "invalid_report",
            "date_kst": "",
            "_local_path": str(path),
            "_invalid": True,
        }
    report["_local_path"] = str(path)
    return report


def _date_from_reports(reports: list[dict[str, Any]]) -> str:
    for report in reports:
        date_kst = str(report.get("date_kst", "")).strip()
        if date_kst:
            return date_kst
    return ""


def _phase15h_evidence_check(paths: list[Path], reports: list[dict[str, Any]]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    passed_reports = 0
    telegram_api_calls = 0
    provider_blocks = 0
    for path, report in zip(paths, reports):
        summary = report.get("summary", {}) if isinstance(report.get("summary"), dict) else {}
        if report.get("_missing"):
            issues.append({"category": "missing_phase15h_report", "message": str(path)})
            continue
        if summary.get("overall_status") != "PASS":
            issues.append(
                {
                    "category": "phase15h_not_pass",
                    "message": f"{path} overall_status={summary.get('overall_status')}",
                }
            )
        else:
            passed_reports += 1
        telegram_api_calls += int(summary.get("telegram_api_call_performed_count", 0) or 0)
        provider_blocks += int(summary.get("provider_limit_blocked_count", 0) or 0)
    if telegram_api_calls:
        issues.append({"category": "telegram_api_call_performed", "message": str(telegram_api_calls)})
    if provider_blocks:
        issues.append({"category": "provider_limit_blocked", "message": str(provider_blocks)})
    return {
        "name": "phase15h_strict_pass_evidence",
        "status": "PASS" if not issues and reports else "NEEDS_REVIEW",
        "report_count": len(reports),
        "passed_report_count": passed_reports,
        "telegram_api_call_performed_count": telegram_api_calls,
        "provider_limit_blocked_count": provider_blocks,
        "issues": issues,
    }


def _phase15i_security_check(paths: list[Path], reports: list[dict[str, Any]]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    passed_reports = 0
    secret_findings = 0
    broad_live_ready_count = 0
    for path, report in zip(paths, reports):
        summary = report.get("summary", {}) if isinstance(report.get("summary"), dict) else {}
        if report.get("_missing"):
            issues.append({"category": "missing_phase15i_report", "message": str(path)})
            continue
        if summary.get("overall_status") != "PASS":
            issues.append(
                {
                    "category": "phase15i_not_pass",
                    "message": f"{path} overall_status={summary.get('overall_status')}",
                }
            )
        else:
            passed_reports += 1
        secret_findings += int(summary.get("secret_finding_count", 0) or 0)
        if summary.get("broad_live_ready") is True:
            broad_live_ready_count += 1
    if secret_findings:
        issues.append({"category": "secret_findings_present", "message": str(secret_findings)})
    if reports and broad_live_ready_count != len(reports):
        issues.append(
            {
                "category": "not_all_reports_broad_live_ready",
                "message": f"{broad_live_ready_count}/{len(reports)}",
            }
        )
    return {
        "name": "phase15i_security_gate_evidence",
        "status": "PASS" if not issues and reports else "NEEDS_REVIEW",
        "report_count": len(reports),
        "passed_report_count": passed_reports,
        "secret_finding_count": secret_findings,
        "broad_live_ready_count": broad_live_ready_count,
        "issues": issues,
    }


def _sample_no_network_check(sample_run_dir: Path) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    found_types: list[str] = []
    api_call_count = 0
    completed_count = 0
    skipped_count = 0
    for briefing_type in OPERATING_BRIEFING_TYPES:
        run_dir = sample_run_dir / briefing_type
        scheduled_path = run_dir / "scheduled_job_run_manifest.json"
        telegram_path = run_dir / "telegram_send_manifest.json"
        if not scheduled_path.exists():
            issues.append({"category": "missing_sample_scheduled_manifest", "message": briefing_type})
            continue
        if not telegram_path.exists():
            issues.append({"category": "missing_sample_telegram_manifest", "message": briefing_type})
            continue
        scheduled = load_json_file(scheduled_path)
        telegram = load_json_file(telegram_path)
        found_types.append(briefing_type)
        status = str(scheduled.get("status", ""))
        if status == "completed":
            completed_count += 1
        elif status == "skipped":
            skipped_count += 1
        else:
            issues.append({"category": "sample_job_not_completed", "message": f"{briefing_type}:{status}"})
        if bool(telegram.get("api_call_performed")):
            api_call_count += 1
        if briefing_type == "after_hours_briefing":
            if str(telegram.get("dispatch_decision", "")) != "do_not_send":
                issues.append(
                    {
                        "category": "after_hours_not_do_not_send",
                        "message": str(telegram.get("dispatch_decision", "")),
                    }
                )
        elif str(telegram.get("dispatch_decision", "")) != "ready_to_send":
            issues.append(
                {
                    "category": "regular_not_ready_to_send",
                    "message": f"{briefing_type}:{telegram.get('dispatch_decision')}",
                }
            )
    if api_call_count:
        issues.append({"category": "sample_telegram_api_call", "message": str(api_call_count)})
    return {
        "name": "phase15y_sample_no_network_all_types",
        "status": "PASS" if not issues and len(found_types) == len(OPERATING_BRIEFING_TYPES) else "NEEDS_REVIEW",
        "sample_run_dir": str(sample_run_dir),
        "briefing_count": len(found_types),
        "completed_count": completed_count,
        "skipped_count": skipped_count,
        "telegram_api_call_performed_count": api_call_count,
        "issues": issues,
    }


def _single_smoke_coverage_check(phase15h_reports: list[dict[str, Any]]) -> dict[str, Any]:
    seen: set[str] = set()
    for report in phase15h_reports:
        results = report.get("job_results", [])
        if not isinstance(results, list):
            continue
        for result in results:
            if isinstance(result, dict) and result.get("status") == "PASS":
                briefing_type = str(result.get("briefing_type", ""))
                if briefing_type:
                    seen.add(briefing_type)
    missing = [briefing for briefing in REQUIRED_SINGLE_SMOKE_BRIEFINGS if briefing not in seen]
    return {
        "name": "single_briefing_cloud_run_smoke_coverage",
        "status": "PASS" if not missing else "NEEDS_REVIEW",
        "required_briefing_types": list(REQUIRED_SINGLE_SMOKE_BRIEFINGS),
        "covered_briefing_types": sorted(seen),
        "missing_briefing_types": missing,
        "issues": [
            {"category": "missing_required_single_smoke", "message": briefing}
            for briefing in missing
        ],
    }


def _live_transition_boundary_check() -> dict[str, Any]:
    return {
        "name": "live_transition_boundary",
        "status": "PASS",
        "broad_scheduled_telegram_live": "closed_until_explicit_operator_approval",
        "this_report_enables_live": False,
        "telegram_mode_change_required": "separate_approved_redeploy",
        "issues": [],
    }


def _write_artifacts(*, report_dir: Path, report: dict[str, Any]) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15aa_live_approval_checklist.json", report)
    (report_dir / "phase15aa_live_approval_checklist.md").write_text(
        _render_markdown(report),
        encoding="utf-8",
    )
    (report_dir / "gcloud_14_broad_live_precheck.dry_run.ps1").write_text(
        _render_precheck_script(),
        encoding="utf-8",
    )


def _render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# Phase 15AA Broad Live Approval Checklist",
        "",
        f"- date_kst: `{report['date_kst']}`",
        f"- overall_status: **{summary['overall_status']}**",
        f"- evidence_ready: `{summary['evidence_ready']}`",
        f"- operator_approval_required: `{summary['operator_approval_required']}`",
        f"- live_transition_allowed_by_this_report: `{summary['live_transition_allowed_by_this_report']}`",
        f"- telegram_api_execution: `{summary['telegram_api_execution']}`",
        "",
        "## Checks",
        "",
        "| Check | Status | Notes |",
        "|---|---|---|",
    ]
    for check in report["checks"]:
        notes = _check_notes(check).replace("|", "/")
        lines.append(f"| {check['name']} | {check['status']} | {notes} |")
    lines.extend(
        [
            "",
            "## Operator Boundary",
            "",
            "This report does not enable broad Telegram live delivery.",
            "Broad scheduled live still requires explicit operator approval and a separate deliberate redeploy.",
            "",
            "## Required Next Decision",
            "",
            "- Approve a separate broad-live deployment plan, or",
            "- Keep all jobs in Telegram dry_run and run another scheduled dry-run batch.",
            "",
        ]
    )
    return "\n".join(lines)


def _check_notes(check: dict[str, Any]) -> str:
    if check["name"] == "phase15h_strict_pass_evidence":
        return (
            f"reports={check['report_count']}, pass={check['passed_report_count']}, "
            f"telegram_api_calls={check['telegram_api_call_performed_count']}, "
            f"provider_blocks={check['provider_limit_blocked_count']}"
        )
    if check["name"] == "phase15i_security_gate_evidence":
        return (
            f"reports={check['report_count']}, pass={check['passed_report_count']}, "
            f"secret_findings={check['secret_finding_count']}, "
            f"broad_live_ready={check['broad_live_ready_count']}"
        )
    if check["name"] == "phase15y_sample_no_network_all_types":
        return (
            f"briefings={check['briefing_count']}, completed={check['completed_count']}, "
            f"skipped={check['skipped_count']}, telegram_api_calls={check['telegram_api_call_performed_count']}"
        )
    if check["name"] == "single_briefing_cloud_run_smoke_coverage":
        return "covered=" + ",".join(check.get("covered_briefing_types", []))
    return str(check.get("broad_scheduled_telegram_live", ""))


def _render_precheck_script() -> str:
    jobs = [
        "market-briefing-morning-briefing",
        "market-briefing-morning-intraday-briefing",
        "market-briefing-afternoon-briefing",
        "market-briefing-afternoon-intraday-briefing",
        "market-briefing-closing-briefing",
        "market-briefing-weekend-news-briefing",
        "market-briefing-weekly-strategy-report",
        "market-briefing-monthly-strategy-report",
        "market-briefing-after-hours-briefing",
    ]
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "# Phase 15AA read-only precheck. This script does not change Cloud Run or Telegram state.",
        "$Project = $env:GCP_PROJECT_ID",
        "if (-not $Project) { $Project = 'marketsignalnote-v2' }",
        "$Region = $env:GCP_REGION",
        "if (-not $Region) { $Region = 'asia-northeast3' }",
        "",
    ]
    for job in jobs:
        lines.extend(
            [
                f'Write-Output "=== {job} ==="',
                (
                    f"gcloud run jobs describe {job} --region $Region --project $Project "
                    "--format=\"json(spec.template.spec.template.spec.containers[0].env,"
                    "status.latestCreatedExecution)\""
                ),
                "",
            ]
        )
    return "\n".join(lines)
