from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import re
from typing import Any, Final

from .errors import MarketBriefingError
from .jsonio import load_json_file, write_json_file
from .phase15bb_closeout_rendering import (
    render_phase15bb_closeout_plan,
    render_phase15bb_closeout_report,
)
from .phase15bb_closeout_scripts import (
    PHASE15BB_CLOSEOUT_JOBS,
    build_phase15bb_closeout_verification_script,
    build_phase15bb_runtime_snapshot_script,
)


PHASE15BB_CLOSEOUT_PLAN_SCHEMA: Final = "phase15bb_closeout_plan.v1"
PHASE15BB_CLOSEOUT_REPORT_SCHEMA: Final = "phase15bb_closeout_report.v1"
PHASE15BB_STRICT_REPORT_SCHEMA: Final = (
    "phase15ba_scheduled_closing_verification.v1"
)
PHASE15BB_SNAPSHOT_SCHEMA: Final = "phase15bb_runtime_state_snapshot.v1"
IDENTIFIER_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{2,127}$")
DATE_KST_PATTERN: Final = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PROJECT_ROOT: Final = Path(__file__).resolve().parent.parent


class Phase15BBCloseoutError(MarketBriefingError):
    """Raised when Phase 15BB closeout evidence is missing or unsafe."""


def generate_phase15bb_closeout_plan(
    *,
    date_kst: str,
    output_dir: Path,
    project_id: str,
    region: str,
) -> dict[str, Any]:
    _validate_plan_inputs(date_kst=date_kst, project_id=project_id, region=region)
    report_dir = (output_dir / date_kst).resolve()
    snapshot_path = report_dir / "phase15bb_runtime_state_snapshot.json"
    script = build_phase15bb_runtime_snapshot_script(
        date_kst=date_kst,
        project_id=project_id,
        region=region,
        snapshot_path=snapshot_path,
    )
    report: dict[str, Any] = {
        "schema_version": PHASE15BB_CLOSEOUT_PLAN_SCHEMA,
        "phase": "phase15bb_closeout_plan",
        "date_kst": date_kst,
        "status": "READY_FOR_READ_ONLY_SNAPSHOT",
        "project_id": project_id,
        "region": region,
        "job_count": len(PHASE15BB_CLOSEOUT_JOBS),
        "gcp_mutation_performed": False,
        "telegram_api_execution": False,
        "artifacts": {
            "snapshot_script": "gcloud_15bb_closeout_snapshot.dry_run.ps1",
            "verification_wrapper": "phase15bb_closeout_verify.dry_run.ps1",
            "runtime_snapshot": snapshot_path.name,
            "closeout_report": "phase15bb_closeout_report.json",
        },
    }
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15bb_closeout_plan.json", report)
    (report_dir / "gcloud_15bb_closeout_snapshot.dry_run.ps1").write_text(
        script,
        encoding="utf-8",
    )
    (report_dir / "phase15bb_closeout_verify.dry_run.ps1").write_text(
        build_phase15bb_closeout_verification_script(
            report_dir=report_dir,
            project_root=PROJECT_ROOT,
        ),
        encoding="utf-8",
    )
    (report_dir / "phase15bb_closeout_plan.md").write_text(
        render_phase15bb_closeout_plan(report),
        encoding="utf-8",
    )
    return report


def generate_phase15bb_closeout_report(
    *,
    strict_report_path: Path,
    runtime_snapshot_path: Path,
    output_dir: Path,
) -> dict[str, Any]:
    strict = load_json_file(strict_report_path)
    snapshot = load_json_file(runtime_snapshot_path)
    date_kst = str(snapshot.get("date_kst", ""))
    _parse_date(date_kst)
    issues = _closeout_issue_codes(strict=strict, snapshot=snapshot)
    jobs = snapshot.get("jobs", [])
    safe_job_count = (
        sum(1 for item in jobs if isinstance(item, dict) and _job_is_safe(item))
        if isinstance(jobs, list)
        else 0
    )
    report: dict[str, Any] = {
        "schema_version": PHASE15BB_CLOSEOUT_REPORT_SCHEMA,
        "phase": "phase15bb_closeout",
        "date_kst": date_kst,
        "status": "PASS" if not issues else "FAIL",
        "issue_codes": sorted(set(issues)),
        "safe_job_count": safe_job_count,
        "gcp_mutation_performed": False,
        "telegram_api_execution": False,
        "evidence": {
            "strict_report": str(strict_report_path.resolve()),
            "runtime_snapshot": str(runtime_snapshot_path.resolve()),
        },
    }
    report_dir = (output_dir / (date_kst or "unknown-date")).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    write_json_file(report_dir / "phase15bb_closeout_report.json", report)
    (report_dir / "phase15bb_closeout_report.md").write_text(
        render_phase15bb_closeout_report(report),
        encoding="utf-8",
    )
    return report


def assert_phase15bb_closeout_pass(
    report_path: Path,
    *,
    minimum_date_kst: str,
) -> dict[str, Any]:
    minimum_date = _parse_date(minimum_date_kst)
    report = load_json_file(report_path)
    report_date = str(report.get("date_kst", ""))
    try:
        parsed_report_date = _parse_date(report_date)
    except Phase15BBCloseoutError as exc:
        raise Phase15BBCloseoutError("closeout report date is invalid") from exc
    checks = (
        report.get("schema_version") == PHASE15BB_CLOSEOUT_REPORT_SCHEMA,
        report.get("phase") == "phase15bb_closeout",
        report.get("status") == "PASS",
        not report.get("issue_codes"),
        report.get("safe_job_count") == len(PHASE15BB_CLOSEOUT_JOBS),
        report.get("gcp_mutation_performed") is False,
        report.get("telegram_api_execution") is False,
        parsed_report_date >= minimum_date,
    )
    if not all(checks):
        raise Phase15BBCloseoutError("Phase 15BB closeout evidence is not PASS")
    return report


def _closeout_issue_codes(
    *,
    strict: dict[str, Any],
    snapshot: dict[str, Any],
) -> list[str]:
    issues: list[str] = []
    strict_summary = strict.get("summary", {})
    strict_after_window = strict.get("strict_after_window") is True
    strict_pass = (
        strict.get("schema_version") == PHASE15BB_STRICT_REPORT_SCHEMA
        and strict.get("phase") == "phase15ba_scheduled_closing_verification"
        and isinstance(strict_summary, dict)
        and strict_summary.get("overall_status") == "PASS"
        and strict_summary.get("telegram_api_call_performed") is False
        and not strict.get("issue_codes")
        and strict.get("gcp_execution") is False
        and strict.get("telegram_api_execution") is False
    )
    if not strict_pass:
        issues.append("strict_verification_not_pass")
    if not strict_after_window:
        issues.append("strict_after_window_required")
    if snapshot.get("schema_version") != PHASE15BB_SNAPSHOT_SCHEMA:
        issues.append("runtime_snapshot_schema_mismatch")
    if strict.get("date_kst") != snapshot.get("date_kst"):
        issues.append("evidence_date_mismatch")
    if snapshot.get("closing_scheduler_state") != "ENABLED":
        issues.append("closing_scheduler_not_enabled")
    if snapshot.get("temporary_run_developer_binding_present") is not False:
        issues.append("temporary_run_developer_binding_present")
    if snapshot.get("gcp_mutation_performed") is not False:
        issues.append("snapshot_reports_gcp_mutation")
    if snapshot.get("telegram_api_execution") is not False:
        issues.append("snapshot_reports_telegram_api_execution")
    jobs = snapshot.get("jobs", [])
    if not isinstance(jobs, list):
        issues.append("job_runtime_evidence_missing")
        return issues
    actual_types = [
        str(item.get("briefing_type", "")) for item in jobs if isinstance(item, dict)
    ]
    expected_types = [briefing_type for briefing_type, _ in PHASE15BB_CLOSEOUT_JOBS]
    if len(actual_types) != len(expected_types) or set(actual_types) != set(expected_types):
        issues.append("job_runtime_coverage_mismatch")
    if any(not isinstance(item, dict) or not _job_is_safe(item) for item in jobs):
        issues.append("unsafe_job_runtime")
    return issues


def _job_is_safe(item: dict[str, Any]) -> bool:
    return (
        item.get("llm_mode") == "sample"
        and item.get("llm_run_call_budget") == 2
        and item.get("llm_max_retries") == 0
        and item.get("telegram_mode") == "dry_run"
        and item.get("collector_mode") == "live"
        and item.get("due_only") is True
    )


def _validate_plan_inputs(*, date_kst: str, project_id: str, region: str) -> None:
    _parse_date(date_kst)
    if any(
        IDENTIFIER_PATTERN.fullmatch(value) is None
        for value in (project_id, region)
    ):
        raise Phase15BBCloseoutError("unsafe project or region identifier")


def _parse_date(value: str) -> date:
    if DATE_KST_PATTERN.fullmatch(value) is None:
        raise Phase15BBCloseoutError("date must use canonical YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise Phase15BBCloseoutError("date must use YYYY-MM-DD") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan or verify Phase 15BB closeout.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    plan = subparsers.add_parser("plan")
    plan.add_argument("--date-kst", required=True)
    plan.add_argument("--output-dir", type=Path, required=True)
    plan.add_argument("--project-id", required=True)
    plan.add_argument("--region", default="asia-northeast3")
    verify = subparsers.add_parser("verify")
    verify.add_argument("--strict-report", type=Path, required=True)
    verify.add_argument("--runtime-snapshot", type=Path, required=True)
    verify.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "plan":
        report = generate_phase15bb_closeout_plan(
            date_kst=args.date_kst,
            output_dir=args.output_dir,
            project_id=args.project_id,
            region=args.region,
        )
        print(f"phase15bb_closeout_status: {report['status']}")
        print("gcp_mutation_performed: False")
        return 0
    report = generate_phase15bb_closeout_report(
        strict_report_path=args.strict_report,
        runtime_snapshot_path=args.runtime_snapshot,
        output_dir=args.output_dir,
    )
    print(f"phase15bb_closeout_status: {report['status']}")
    print(f"safe_job_count: {report['safe_job_count']}/9")
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
