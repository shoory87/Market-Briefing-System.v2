from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Final, Protocol
from zoneinfo import ZoneInfo

from .dashboard_models import DashboardRun, DashboardStatus
from .dashboard_operation_errors import DashboardOperationExecutionError
from .dashboard_operation_models import (
    DashboardOperationKind,
    DashboardOperationPlan,
)
from .dashboard_repository import DashboardSnapshot


_KST: Final = ZoneInfo("Asia/Seoul")
_LIVE_WINDOW_AFTER_SEND: Final = timedelta(minutes=30)


@dataclass(frozen=True, slots=True)
class LiveBriefingSchedule:
    cutoff: time
    send: time


_SCHEDULES: Final[Mapping[str, LiveBriefingSchedule]] = {
    "morning_intraday_briefing": LiveBriefingSchedule(
        cutoff=time(10, 30),
        send=time(10, 40),
    ),
    "afternoon_briefing": LiveBriefingSchedule(
        cutoff=time(12, 20),
        send=time(12, 30),
    ),
    "closing_briefing": LiveBriefingSchedule(
        cutoff=time(16, 10),
        send=time(16, 20),
    ),
}


class _DashboardRepository(Protocol):
    def load_date(self, date_kst: date) -> DashboardSnapshot: ...


class _MarketCalendar(Protocol):
    def is_business_day(self, value: date) -> bool: ...


class DashboardLiveEligibilityGate:
    def __init__(
        self,
        *,
        repository: _DashboardRepository,
        market_calendar: _MarketCalendar,
    ) -> None:
        self._repository = repository
        self._market_calendar = market_calendar

    def ensure_eligible(
        self,
        plan: DashboardOperationPlan,
        *,
        now: datetime,
    ) -> None:
        if not plan.telegram_api_possible:
            return
        if now.tzinfo is None:
            raise DashboardOperationExecutionError("live_time_invalid")
        now_kst = now.astimezone(_KST)
        current_date = now_kst.date()
        if not self._market_calendar.is_business_day(current_date):
            raise DashboardOperationExecutionError(
                "live_not_business_day"
            )
        snapshot = self._repository.load_date(current_date)
        live_targets = tuple(
            target.briefing_type
            for target in plan.targets
            if target.telegram_mode == "live"
        )
        if not live_targets:
            raise DashboardOperationExecutionError(
                "live_target_contract_invalid"
            )
        runs = _latest_runs(snapshot)
        for briefing_type in live_targets:
            schedule = _schedule(briefing_type)
            run = runs.get(briefing_type)
            if run is None or not _run_is_ready(run, current_date, schedule):
                raise DashboardOperationExecutionError(
                    "live_evidence_not_ready"
                )
            if plan.kind is DashboardOperationKind.RUN_LIVE_DUE:
                _ensure_due_window(now_kst, schedule)


def _latest_runs(snapshot: DashboardSnapshot) -> dict[str, DashboardRun]:
    latest: dict[str, DashboardRun] = {}
    for run in snapshot.runs:
        current = latest.get(run.briefing_type)
        if current is None or _updated_timestamp(run) > _updated_timestamp(
            current
        ):
            latest[run.briefing_type] = run
    return latest


def _run_is_ready(
    run: DashboardRun,
    current_date: date,
    schedule: LiveBriefingSchedule,
) -> bool:
    if (
        run.date_kst != current_date
        or run.status is not DashboardStatus.NORMAL
        or run.pipeline_status != "completed"
        or (run.quality_score or 0) < 85
        or (run.professional_score or 0) < 88
        or (run.analyst_score or 0) < 88
        or run.delivery_decision not in {"send", "ready_to_send"}
        or run.telegram_dispatch_status != "ready_to_send"
        or run.telegram_api_call_performed
        or run.live_send_confirmed
        or run.durable_status != "completed"
        or run.issue_codes
    ):
        return False
    try:
        as_of = datetime.strptime(run.as_of_kst, "%Y-%m-%d %H:%M")
    except ValueError:
        return False
    return as_of.date() == current_date and as_of.time() >= schedule.cutoff


def _ensure_due_window(
    now_kst: datetime,
    schedule: LiveBriefingSchedule,
) -> None:
    cutoff = datetime.combine(now_kst.date(), schedule.cutoff, tzinfo=_KST)
    latest = (
        datetime.combine(now_kst.date(), schedule.send, tzinfo=_KST)
        + _LIVE_WINDOW_AFTER_SEND
    )
    if now_kst < cutoff:
        raise DashboardOperationExecutionError("live_before_cutoff")
    if now_kst > latest:
        raise DashboardOperationExecutionError("live_window_expired")


def _schedule(briefing_type: str) -> LiveBriefingSchedule:
    schedule = _SCHEDULES.get(briefing_type)
    if schedule is None:
        raise DashboardOperationExecutionError("live_schedule_missing")
    return schedule


def _updated_timestamp(run: DashboardRun) -> float:
    return run.updated_at.timestamp() if run.updated_at is not None else 0.0
