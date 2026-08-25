from __future__ import annotations

from datetime import UTC, date, datetime
from typing import final

from market_briefing.dashboard_models import DashboardRun, DashboardStatus
from market_briefing.dashboard_repository import DashboardSnapshot


def dashboard_run() -> DashboardRun:
    return DashboardRun(
        namespace="market-briefing-closing-briefing-pk2mx",
        briefing_type="closing_briefing",
        date_kst=date(2026, 7, 21),
        as_of_kst="2026-07-21 16:10",
        status=DashboardStatus.NORMAL,
        pipeline_status="completed",
        quality_score=98,
        professional_score=98,
        analyst_score=98,
        delivery_decision="send",
        telegram_dispatch_status="ready",
        telegram_api_call_performed=False,
        live_send_confirmed=False,
        durable_status="completed",
        issue_codes=(),
        updated_at=datetime(2026, 7, 21, 14, 8, 44, tzinfo=UTC),
    )


@final
class FakeDashboardReader:
    def __init__(self, snapshot: DashboardSnapshot) -> None:
        self._snapshot = snapshot
        self.requested_dates: list[date] = []

    def load_date(self, date_kst: date) -> DashboardSnapshot:
        self.requested_dates.append(date_kst)
        return self._snapshot


@final
class FailingDashboardReader:
    def load_date(self, date_kst: date) -> DashboardSnapshot:
        del date_kst
        raise OSError("credential-like provider detail must stay hidden")
