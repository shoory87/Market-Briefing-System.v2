from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Final

from .market_calendar import MarketCalendar
from .phase15bb_closeout_scripts import PHASE15BB_CLOSEOUT_JOBS
from .phase15bd_closeout_models import (
    DailyTargetResult,
    DailyVerificationReport,
    RuntimeStateSnapshot,
)
from .phase15bd_controlled_rollout import PHASE15BD_TARGET_BRIEFINGS


SNAPSHOT_SCHEMA_VERSION: Final = "phase15bd_runtime_state_snapshot.v1"
ALL_BRIEFING_TYPES: Final = tuple(item[0] for item in PHASE15BB_CLOSEOUT_JOBS)


@dataclass(frozen=True, slots=True)
class CloseoutValidationEvidence:
    reports: tuple[DailyVerificationReport, ...]
    snapshot: RuntimeStateSnapshot


@dataclass(frozen=True, slots=True)
class CloseoutValidationScope:
    final_date: date
    calendar: MarketCalendar
    project_id: str
    region: str


def collect_closeout_issue_codes(
    evidence: CloseoutValidationEvidence,
    scope: CloseoutValidationScope,
) -> list[str]:
    issues: list[str] = []
    _check_daily_reports(
        evidence.reports,
        scope,
        issues,
    )
    _check_runtime_snapshot(
        evidence.snapshot,
        scope,
        issues,
    )
    return list(dict.fromkeys(issues))


def _check_daily_reports(
    reports: tuple[DailyVerificationReport, ...],
    scope: CloseoutValidationScope,
    issues: list[str],
) -> None:
    if len(reports) != 3:
        issues.append("daily_report_count_mismatch")
    dates = tuple(_parse_date(report.date_kst) for report in reports)
    if len(set(dates)) != len(dates):
        issues.append("daily_dates_not_unique")
    if tuple(sorted(dates)) != dates:
        issues.append("daily_dates_not_chronological")
    if dates and dates[-1] != scope.final_date:
        issues.append("final_business_day_mismatch")
    if any(not scope.calendar.is_business_day(day) for day in dates):
        issues.append("daily_date_not_business_day")
    if any(
        scope.calendar.next_business_day(current) != following
        for current, following in zip(dates, dates[1:], strict=False)
    ):
        issues.append("business_days_not_consecutive")
    for report in reports:
        _check_daily_report(report, issues)


def _check_daily_report(
    report: DailyVerificationReport,
    issues: list[str],
) -> None:
    summary = report.summary
    target_types = tuple(target.briefing_type for target in report.target_results)
    required = (
        report.schema_version == "phase15ae_limited_live_rollout_verification.v1",
        report.strict_after_rollout,
        not report.network_execution,
        not report.gcp_execution,
        not report.telegram_api_execution,
        summary.overall_status == "PASS",
        summary.target_count == 3,
        summary.target_pass_count == 3,
        summary.telegram_api_call_performed_count == 3,
        summary.live_send_confirmed_count == 3,
        summary.non_target_live_send_count == 0,
        summary.broad_live_telegram_closed,
        not summary.verification_calls_telegram_api,
        len(target_types) == 3,
        set(target_types) == set(PHASE15BD_TARGET_BRIEFINGS),
    )
    if not all(required):
        issues.append("daily_verification_not_pass")
    if any(not _target_passes(target) for target in report.target_results):
        issues.append("daily_target_not_pass")


def _target_passes(target: DailyTargetResult) -> bool:
    return all(
        (
            target.status == "PASS",
            target.scheduled_status == "completed",
            target.durable_output_status == "completed",
            target.telegram_send_mode == "live",
            target.telegram_dispatch_status == "sent",
            target.telegram_api_call_performed,
            target.live_send_confirmed,
        )
    )


def _check_runtime_snapshot(
    snapshot: RuntimeStateSnapshot,
    scope: CloseoutValidationScope,
    issues: list[str],
) -> None:
    if snapshot.schema_version != SNAPSHOT_SCHEMA_VERSION:
        issues.append("runtime_snapshot_schema_mismatch")
    if snapshot.date_kst != scope.final_date.isoformat():
        issues.append("runtime_snapshot_date_mismatch")
    if snapshot.project_id != scope.project_id or snapshot.region != scope.region:
        issues.append("runtime_snapshot_scope_mismatch")
    if snapshot.temporary_run_developer_binding_count != 0:
        issues.append("temporary_iam_binding_present")
    if snapshot.gcp_mutation_performed or snapshot.telegram_api_execution:
        issues.append("runtime_snapshot_unsafe_execution")
    job_types = tuple(job.briefing_type for job in snapshot.jobs)
    if len(job_types) != 9 or set(job_types) != set(ALL_BRIEFING_TYPES):
        issues.append("runtime_job_coverage_mismatch")
    if any(
        (
            job.llm_mode != "sample"
            or job.llm_run_call_budget != 2
            or job.llm_max_retries != 0
            or job.telegram_mode != "dry_run"
            or job.collector_mode != "live"
            or not job.due_only
        )
        for job in snapshot.jobs
    ):
        issues.append("runtime_job_not_safe")
    scheduler_types = tuple(item.briefing_type for item in snapshot.schedulers)
    if len(scheduler_types) != 9 or set(scheduler_types) != set(ALL_BRIEFING_TYPES):
        issues.append("scheduler_coverage_mismatch")
    if any(item.state != "ENABLED" for item in snapshot.schedulers):
        issues.append("scheduler_not_enabled")


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)
